// hikari-stats: collector statistik trafik Mihomo yang permanen (harian/mingguan/bulanan),
// dipisah WiFi vs Data seluler. Polling /connections, simpan ke JSON, sajikan laporan HTML.
package main

import (
	"context"
	"embed"
	_ "embed"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net/http"
	"net/netip"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"
	_ "time/tzdata"
)

//go:embed ui/index.html
var uiFS embed.FS

const (
	NetWifi     = "wifi"
	NetData     = "data"
	NetInternal = "internal"
	NetIface    = "iface" // penanda dim "iface" (pemakaian per interface router); bukan jaringan klien
)

type Ctr struct {
	Up    int64 `json:"up"`
	Down  int64 `json:"down"`
	Conns int64 `json:"conns"`
}

func (c *Ctr) add(up, down, conns int64) { c.Up += up; c.Down += down; c.Conns += conns }

type Day struct {
	Nets map[string]*Ctr            `json:"nets"`
	Dims map[string]map[string]*Ctr `json:"dims"`          // dim -> "net|name" -> ctr
	Hrs  []int64                    `json:"hrs,omitempty"` // byte per jam (24 slot, semua jaringan); kosong di data lama
	Act  []int32                    `json:"act,omitempty"` // menit aktif per jam (24 slot)
}

// activeMinBytes: satu polling dengan trafik >= nilai ini menandai menit itu "aktif".
// Di bawahnya dianggap keepalive/DNS latar belakang.
const activeMinBytes = 4096

func (d *Day) ensureHours() {
	if len(d.Hrs) != 24 {
		n := make([]int64, 24)
		copy(n, d.Hrs)
		d.Hrs = n
	}
	if len(d.Act) != 24 {
		n := make([]int32, 24)
		copy(n, d.Act)
		d.Act = n
	}
}

func (d *Day) addHour(h int, bytes int64, newMin bool) {
	if h < 0 || h > 23 {
		return
	}
	d.ensureHours()
	d.Hrs[h] += bytes
	if newMin {
		d.Act[h]++
	}
}

func newDay() *Day {
	return &Day{Nets: map[string]*Ctr{}, Dims: map[string]map[string]*Ctr{}}
}

type File struct {
	Version  int             `json:"version"`
	Started  int64           `json:"started"` // unix detik, pertama kali collector jalan
	Days     map[string]*Day `json:"days"`
	Settings Settings        `json:"settings"`
}

type Store struct {
	mu    sync.Mutex
	f     File
	dirty bool
	path  string
	loc   *time.Location
}

func (s *Store) day(t time.Time) *Day {
	k := t.In(s.loc).Format("2006-01-02")
	d := s.f.Days[k]
	if d == nil {
		d = newDay()
		s.f.Days[k] = d
	}
	return d
}

// addIface menambahkan selisih byte per interface (rx, tx) ke hari berjalan. Dipanggil sampler sistem di OpenWrt.
func (s *Store) addIface(now time.Time, deltas map[string][2]uint64) {
	if len(deltas) == 0 {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	day := s.day(now)
	for n, v := range deltas {
		day.dim("iface", NetIface, n).add(int64(v[1]), int64(v[0]), 0) // Up = tx, Down = rx
	}
	s.dirty = true
}

func (d *Day) net(n string) *Ctr {
	c := d.Nets[n]
	if c == nil {
		c = &Ctr{}
		d.Nets[n] = c
	}
	return c
}

func (d *Day) dim(dim, net, name string) *Ctr {
	m := d.Dims[dim]
	if m == nil {
		m = map[string]*Ctr{}
		d.Dims[dim] = m
	}
	k := net + "|" + name
	c := m[k]
	if c == nil {
		c = &Ctr{}
		m[k] = c
	}
	return c
}

func (s *Store) load() {
	s.f = File{Version: 1, Days: map[string]*Day{}}
	b, err := os.ReadFile(s.path)
	if err == nil {
		if err := json.Unmarshal(b, &s.f); err != nil {
			bak := s.path + ".corrupt-" + time.Now().Format("20060102-150405")
			_ = os.Rename(s.path, bak)
			log.Printf("file statistik rusak (%v), dipindah ke %s", err, bak)
			s.f = File{Version: 1, Days: map[string]*Day{}}
		}
	}
	if s.f.Days == nil {
		s.f.Days = map[string]*Day{}
	}
	if s.f.Started == 0 {
		s.f.Started = time.Now().Unix()
		s.dirty = true
	}
}

// compact: simpan paling banyak 40 entri teratas per dim/net per hari (sisanya "(lainnya)").
func compactDay(d *Day) {
	const keep = 40
	for dim, m := range d.Dims {
		if len(m) <= keep*3 {
			continue
		}
		byNet := map[string][]string{}
		for k := range m {
			n := k[:strings.Index(k, "|")]
			byNet[n] = append(byNet[n], k)
		}
		for n, keys := range byNet {
			if len(keys) <= keep {
				continue
			}
			sortKeys(keys, m)
			rest := &Ctr{}
			for _, k := range keys[keep:] {
				rest.add(m[k].Up, m[k].Down, m[k].Conns)
				delete(m, k)
			}
			o := n + "|(lainnya)"
			if m[o] == nil {
				m[o] = &Ctr{}
			}
			m[o].add(rest.Up, rest.Down, rest.Conns)
		}
		d.Dims[dim] = m
	}
}

func sortKeys(keys []string, m map[string]*Ctr) {
	for i := 1; i < len(keys); i++ {
		for j := i; j > 0 && m[keys[j]].Up+m[keys[j]].Down > m[keys[j-1]].Up+m[keys[j-1]].Down; j-- {
			keys[j], keys[j-1] = keys[j-1], keys[j]
		}
	}
}

func (s *Store) flush() {
	s.mu.Lock()
	if !s.dirty {
		s.mu.Unlock()
		return
	}
	for _, d := range s.f.Days {
		compactDay(d)
	}
	b, err := json.Marshal(&s.f)
	s.dirty = false
	s.mu.Unlock()
	if err != nil {
		log.Printf("marshal: %v", err)
		return
	}
	if err := os.MkdirAll(dirOf(s.path), 0o755); err != nil {
		log.Printf("mkdir: %v", err)
	}
	tmp := s.path + ".tmp"
	if err := os.WriteFile(tmp, b, 0o644); err != nil {
		log.Printf("tulis: %v", err)
		s.mu.Lock()
		s.dirty = true
		s.mu.Unlock()
		return
	}
	if err := os.Rename(tmp, s.path); err != nil {
		log.Printf("rename: %v", err)
	}
}

func dirOf(p string) string {
	i := strings.LastIndexByte(p, '/')
	if i <= 0 {
		return "."
	}
	return p[:i]
}

// ---------- klasifikasi ----------

type Classifier struct{ wifi []netip.Prefix }

func (c *Classifier) classify(src string) string {
	if src == "" {
		return NetInternal
	}
	a, err := netip.ParseAddr(src)
	if err != nil {
		return NetInternal
	}
	a = a.Unmap()
	if a.IsLoopback() {
		return NetInternal
	}
	for _, p := range c.wifi {
		if p.Contains(a) {
			return NetWifi
		}
	}
	return NetData
}

// ---------- polling ----------

type connsResp struct {
	DownloadTotal int64 `json:"downloadTotal"`
	UploadTotal   int64 `json:"uploadTotal"`
	Connections   []struct {
		ID       string `json:"id"`
		Start    string `json:"start"`
		Upload   int64  `json:"upload"`
		Download int64  `json:"download"`
		Metadata struct {
			SourceIP string `json:"sourceIP"`
			Process  string `json:"process"`
		} `json:"metadata"`
		Chains []string `json:"chains"`
	} `json:"connections"`
}

type Status struct {
	mu       sync.Mutex
	OK       bool   `json:"ok"`
	LastPoll int64  `json:"lastPoll"`
	LastErr  string `json:"lastErr,omitempty"`
	Since    int64  `json:"since"`
}

type seenConn struct{ up, down int64 }

type Poller struct {
	api, secret string
	cl          *http.Client
	store       *Store
	cls         *Classifier
	st          *Status
	last        map[string]seenConn
	baseline    bool // true = poll berikutnya cuma ngeset baseline
	gUp, gDown  int64
	haveG       bool
	lastFetch   time.Time
	share       map[string]float64 // rasio byte per net (rata-rata bergerak), buat bagi sisa kalau nggak ada koneksi terlihat
	live        Live               // sampel kecepatan beberapa menit terakhir (buat kartu "kecepatan sekarang")
	actMin      int64              // menit (unix/60) terakhir yang sudah dihitung "aktif"
}

// chainSep memisahkan elemen jalur outbound pada nama dim "chain". Nama node bisa memuat hampir semua karakter,
// jadi dipakai karakter pemisah unit (U+001F) yang tidak muncul di nama proxy.
const chainSep = "\x1f"

// chainKey: urutan tampil seperti zashboard (group aturan ➜ ... ➜ node). Mihomo mengirim `chains` terbalik
// (elemen pertama = outbound terakhir/node, elemen terakhir = group yang ditunjuk aturan).
func chainKey(chains []string) string {
	if len(chains) == 0 {
		return ""
	}
	parts := make([]string, len(chains))
	for i, c := range chains {
		parts[len(chains)-1-i] = strings.ReplaceAll(c, chainSep, " ")
	}
	return strings.Join(parts, chainSep)
}

func exitKind(chains []string) string {
	if len(chains) == 0 {
		return "?"
	}
	e := strings.ToLower(chains[0])
	switch {
	case strings.Contains(e, "direct"):
		return "Direct"
	case strings.Contains(e, "reject"):
		return "Reject"
	case strings.Contains(e, "hijack"):
		return "DNS"
	}
	return "Proxy"
}

func (p *Poller) fetch() (*connsResp, error) {
	req, _ := http.NewRequest("GET", p.api+"/connections", nil)
	if p.secret != "" {
		req.Header.Set("Authorization", "Bearer "+p.secret)
	}
	resp, err := p.cl.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("HTTP %d (secret salah?)", resp.StatusCode)
	}
	var r connsResp
	if err := json.NewDecoder(resp.Body).Decode(&r); err != nil {
		return nil, err
	}
	return &r, nil
}

func (p *Poller) poll(now time.Time) {
	r, err := p.fetch()
	p.st.mu.Lock()
	if err != nil {
		p.st.OK = false
		p.st.LastErr = err.Error()
		p.st.mu.Unlock()
		return
	}
	p.st.OK, p.st.LastErr, p.st.LastPoll = true, "", now.Unix()
	p.st.mu.Unlock()
	p.live.setConns(len(r.Connections))

	// core restart: counter global turun, ATAU ada koneksi belum dikenal yang mulainya
	// sebelum polling sebelumnya (mustahil kalau core nggak restart).
	restart := p.haveG && (r.DownloadTotal < p.gDown || r.UploadTotal < p.gUp)
	if p.haveG && !p.baseline && !restart {
		for _, c := range r.Connections {
			if _, known := p.last[c.ID]; known {
				continue
			}
			if t, err := time.Parse(time.RFC3339Nano, c.Start); err == nil && t.Before(p.lastFetch.Add(-2*time.Second)) {
				restart = true
				break
			}
		}
	}
	prevFetch := p.lastFetch
	p.lastFetch = now
	if restart {
		p.baseline = true
		p.last = map[string]seenConn{}
	}
	first := p.baseline
	p.baseline = false

	// kecepatan live = delta counter global / selang waktu (semua trafik lewat Mihomo)
	if !first && p.haveG && !prevFetch.IsZero() {
		if dt := now.Sub(prevFetch).Seconds(); dt > 0 {
			du, dd := r.UploadTotal-p.gUp, r.DownloadTotal-p.gDown
			if du < 0 {
				du = 0
			}
			if dd < 0 {
				dd = 0
			}
			p.live.push(Sample{T: now.Unix(), Up: int64(float64(du) / dt), Down: int64(float64(dd) / dt)})
		}
	}

	p.store.mu.Lock()
	defer p.store.mu.Unlock()
	day := p.store.day(now)

	type agg struct{ up, down int64 }
	attrib := map[string]*agg{}
	cur := make(map[string]seenConn, len(r.Connections))
	var attUp, attDown int64

	for _, c := range r.Connections {
		cur[c.ID] = seenConn{c.Upload, c.Download}
		if first {
			continue
		}
		prev, known := p.last[c.ID]
		du, dd := c.Upload-prev.up, c.Download-prev.down
		if du < 0 {
			du = 0
		}
		if dd < 0 {
			dd = 0
		}
		var newc int64
		if !known {
			newc = 1
		}
		if du == 0 && dd == 0 && newc == 0 {
			continue
		}
		net := p.cls.classify(c.Metadata.SourceIP)
		day.net(net).Conns += newc
		a := attrib[net]
		if a == nil {
			a = &agg{}
			attrib[net] = a
		}
		a.up += du
		a.down += dd
		attUp += du
		attDown += dd
		day.net(net).Up += du
		day.net(net).Down += dd

		proc := c.Metadata.Process
		if proc == "" {
			proc = "(tanpa app)"
		}
		grp := "?"
		if len(c.Chains) > 0 {
			grp = c.Chains[len(c.Chains)-1]
		}
		day.dim("proc", net, proc).add(du, dd, newc)
		day.dim("group", net, grp).add(du, dd, newc)
		day.dim("exit", net, exitKind(c.Chains)).add(du, dd, newc)
		if ck := chainKey(c.Chains); ck != "" {
			day.dim("chain", net, ck).add(du, dd, newc) // jalur outbound lengkap (group ➜ ... ➜ node), dipakai rincian route/exit
		}
		if net != NetInternal && c.Metadata.SourceIP != "" {
			day.dim("client", net, c.Metadata.SourceIP).add(du, dd, newc) // pemakai terbanyak (per IP klien)
		}
	}

	// sisa dari counter global (koneksi yang nutup di antara dua polling) -> dibagi proporsional ke net
	if !first && p.haveG {
		remUp := (r.UploadTotal - p.gUp) - attUp
		remDown := (r.DownloadTotal - p.gDown) - attDown
		if remUp > 0 || remDown > 0 {
			if remUp < 0 {
				remUp = 0
			}
			if remDown < 0 {
				remDown = 0
			}
			if len(attrib) == 0 {
				// nggak ada koneksi terlihat di polling ini: pakai rasio terakhir (HP biasanya cuma di satu jaringan)
				var sum float64
				for _, v := range p.share {
					sum += v
				}
				if sum <= 0 {
					day.net(NetInternal).Up += remUp
					day.net(NetInternal).Down += remDown
				} else {
					left1, left2 := remUp, remDown
					nets := []string{NetWifi, NetData, NetInternal}
					for i, n := range nets {
						ru := int64(float64(remUp) * p.share[n] / sum)
						rd := int64(float64(remDown) * p.share[n] / sum)
						if i == len(nets)-1 {
							ru, rd = left1, left2
						}
						left1 -= ru
						left2 -= rd
						day.net(n).Up += ru
						day.net(n).Down += rd
					}
				}
			} else {
				var left1, left2 = remUp, remDown
				i := 0
				for net, a := range attrib {
					i++
					var ru, rd int64
					if i == len(attrib) {
						ru, rd = left1, left2
					} else {
						if attUp > 0 {
							ru = remUp * a.up / attUp
						}
						if attDown > 0 {
							rd = remDown * a.down / attDown
						}
					}
					left1 -= ru
					left2 -= rd
					day.net(net).Up += ru
					day.net(net).Down += rd
				}
			}
		}
	}
	for n := range p.share {
		p.share[n] *= 0.97
	}
	for n, a := range attrib {
		p.share[n] += float64(a.up + a.down)
	}
	// sebaran per jam + menit aktif (dari delta counter global, sama seperti kecepatan live)
	if !first && p.haveG {
		if dt := (r.UploadTotal - p.gUp) + (r.DownloadTotal - p.gDown); dt > 0 {
			newMin := false
			if dt >= activeMinBytes {
				if m := now.Unix() / 60; m != p.actMin {
					p.actMin, newMin = m, true
				}
			}
			day.addHour(now.In(p.store.loc).Hour(), dt, newMin)
		}
	}
	p.last = cur
	p.gUp, p.gDown, p.haveG = r.UploadTotal, r.DownloadTotal, true
	p.store.dirty = true
}

func main() {
	api := flag.String("api", "http://127.0.0.1:9090", "alamat controller Mihomo")
	secret := flag.String("secret", getenv("HIKARI_SECRET", ""), "secret controller, kosong = tanpa auth (atau env HIKARI_SECRET)")
	interval := flag.Duration("interval", 3*time.Second, "interval polling")
	listen := flag.String("listen", "127.0.0.1:9099", "alamat halaman laporan")
	data := flag.String("data", "stats.json", "file statistik")
	wifi := flag.String("wifi", "", "CIDR sumber yang dianggap WiFi, pisah koma (default 192.168.0.0/16)")
	tz := flag.String("tz", "Asia/Jakarta", "zona waktu laporan")
	plat := flag.String("platform", "auto", "tampilan dasbor: auto | openwrt | box (auto = openwrt bila ada /etc/openwrt_release)")
	flushEvery := flag.Duration("flush", 30*time.Second, "jeda simpan ke file (naikkan di router supaya flash tidak cepat aus, mis. 10m)")
	exportTo := flag.String("export", "", "ekspor database ke file JSON lalu keluar")
	importFrom := flag.String("import", "", "impor database dari file JSON lalu keluar (hentikan collector dulu!)")
	importMode := flag.String("mode", "fill", "mode impor: fill (isi hari kosong) | add (jumlahkan) | replace (ganti semua)")
	flag.Parse()

	loc, err := time.LoadLocation(*tz)
	if err != nil {
		log.Fatalf("tz: %v", err)
	}
	cls := &Classifier{}
	for _, s := range strings.Split(*wifi, ",") {
		if s = strings.TrimSpace(s); s != "" {
			if p, err := netip.ParsePrefix(s); err == nil {
				cls.wifi = append(cls.wifi, p)
			} else {
				log.Fatalf("CIDR salah: %q", s)
			}
		}
	}
	if len(cls.wifi) == 0 {
		cls.wifi = []netip.Prefix{netip.MustParsePrefix("192.168.0.0/16")}
	}

	platform = detectPlatform(*plat)
	st := &Store{path: *data, loc: loc}
	st.load()
	if *exportTo != "" || *importFrom != "" {
		if err := runOffline(st, *exportTo, *importFrom, *importMode); err != nil {
			log.Fatalf("%v", err)
		}
		return
	}
	status := &Status{Since: time.Now().Unix()}
	p := &Poller{api: strings.TrimRight(*api, "/"), secret: *secret, cl: &http.Client{Timeout: 5 * time.Second},
		store: st, cls: cls, st: status, last: map[string]seenConn{}, baseline: true, share: map[string]float64{}}

	srv := &http.Server{Addr: *listen, Handler: newMux(st, cls, status, loc, &p.live)}
	go func() {
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("http: %v", err)
		}
	}()
	log.Printf("hikari-stats jalan: laporan http://%s/ | api %s | data %s | wifi %v", *listen, *api, *data, cls.wifi)

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	if platform == "openwrt" {
		sys.sink = st.addIface // pemakaian harian per interface (usb0, eth0, ...)
	}
	go func() { // sampler sistem (CPU, kecepatan interface) buat kartu dasbor
		sys.sample(time.Now())
		t := time.NewTicker(3 * time.Second)
		defer t.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case now := <-t.C:
				sys.sample(now)
			}
		}
	}()
	tick := time.NewTicker(*interval)
	if *flushEvery < 5*time.Second {
		*flushEvery = 5 * time.Second
	}
	fl := time.NewTicker(*flushEvery)
	defer tick.Stop()
	defer fl.Stop()
	for {
		select {
		case <-ctx.Done():
			st.flush()
			_ = srv.Shutdown(context.Background())
			return
		case t := <-tick.C:
			p.poll(t)
		case <-fl.C:
			st.flush()
		}
	}
}

func getenv(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}
