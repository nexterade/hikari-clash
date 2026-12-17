package main

// system.go: info sistem router untuk dasbor OpenWrt (CPU, memori, storage, interface, klien).
// Semua dibaca dari /proc dan /sys (tanpa ubus/LuCI), jadi jalan di OpenWrt maupun Linux biasa.
// Endpoint: GET /api/system

import (
	"net"
	"net/http"
	"net/netip"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

const (
	PlatOpenWrt = "openwrt"
	PlatBox     = "box"
	sysHistMax  = 100 // ~5 menit pada interval 3 dtk
)

// platform diisi main(): "openwrt" (router) atau "box" (HP/Android).
var platform = PlatBox

func detectPlatform(flagValue string) string {
	switch flagValue {
	case PlatOpenWrt, PlatBox:
		return flagValue
	}
	if _, err := os.Stat("/etc/openwrt_release"); err == nil {
		return PlatOpenWrt
	}
	return PlatBox
}

// ---------- tipe JSON ----------

type SysPoint struct {
	T    int64   `json:"t"`
	CPU  float64 `json:"cpu"`
	Down float64 `json:"down"` // byte/dtk, interface uplink
	Up   float64 `json:"up"`
}

type SysCPU struct {
	Pct   float64   `json:"pct"`
	Cores []float64 `json:"cores"`
	Load  []float64 `json:"load"`
	Temp  float64   `json:"temp"` // °C, 0 = tidak diketahui
}

type SysMem struct {
	Total uint64 `json:"total"`
	Avail uint64 `json:"avail"`
	Free  uint64 `json:"free"`
	Cache uint64 `json:"cache"`
	Used  uint64 `json:"used"`
}

type SysDisk struct {
	Key   string `json:"key"` // root | tmp
	FS    string `json:"fs"`
	Total uint64 `json:"total"`
	Free  uint64 `json:"free"`
}

type SysIface struct {
	Name   string   `json:"name"`
	Kind   string   `json:"kind"` // ethernet | usb | modem | bridge | tunnel | other
	Uplink bool     `json:"uplink"`
	Up     bool     `json:"up"`   // flag administratif
	Link   bool     `json:"link"` // ada link/carrier
	Speed  int      `json:"speed"`
	MAC    string   `json:"mac"`
	Master string   `json:"master,omitempty"`
	IPs    []string `json:"ips"`
	Rx     uint64   `json:"rx"` // total byte sejak boot
	Tx     uint64   `json:"tx"`
	RxRate float64  `json:"rxRate"` // byte/dtk
	TxRate float64  `json:"txRate"`
}

type SysClient struct {
	IP     string `json:"ip"`
	MAC    string `json:"mac"`
	Name   string `json:"name"`
	Iface  string `json:"iface"`
	Port   string `json:"port,omitempty"`
	Source string `json:"source"` // dhcp | arp
	Lease  int64  `json:"lease"`  // detik tersisa, -1 = tanpa batas, 0 = tidak ada
	Online bool   `json:"online"`
}

type SysUplink struct {
	Iface   string   `json:"iface"`
	Gateway string   `json:"gateway"`
	DNS     []string `json:"dns"`
}

type SysInfo struct {
	Now       int64       `json:"now"`
	Platform  string      `json:"platform"`
	Host      string      `json:"host"`
	Model     string      `json:"model"`
	OS        string      `json:"os"`
	Kernel    string      `json:"kernel"`
	Uptime    int64       `json:"uptime"`
	CPU       SysCPU      `json:"cpu"`
	Mem       SysMem      `json:"mem"`
	Disks     []SysDisk   `json:"disks"`
	Ifaces    []SysIface  `json:"ifaces"`
	Uplink    *SysUplink  `json:"uplink"`
	Clients   []SysClient `json:"clients"`
	ConnCount uint64      `json:"connCount"`
	ConnMax   uint64      `json:"connMax"`
	Hist      []SysPoint  `json:"hist"`
}

// ---------- sampler ----------

type cpuTimes struct{ idle, total uint64 }
type ifCtr struct{ rx, tx uint64 }

type Sampler struct {
	mu     sync.Mutex
	at     time.Time
	cpu    map[string]cpuTimes
	cpuPct map[string]float64
	ifc    map[string]ifCtr
	rate   map[string][2]float64
	hist   []SysPoint
	sink   func(now time.Time, deltas map[string][2]uint64) // opsional: selisih byte per interface tiap sampel (hari ini)
}

var sys = &Sampler{cpuPct: map[string]float64{}, rate: map[string][2]float64{}}

// diffIfaces: selisih (rx, tx) tiap interface antara dua pembacaan /proc/net/dev. Interface virtual (skipIface)
// dan counter yang turun (interface dibuat ulang / reset) dilewati supaya tidak muncul lonjakan palsu.
func diffIfaces(prev, cur map[string]ifCtr) map[string][2]uint64 {
	out := map[string][2]uint64{}
	for n, c := range cur {
		p, ok := prev[n]
		if !ok || skipIface(n) || c.rx < p.rx || c.tx < p.tx {
			continue
		}
		if d := [2]uint64{c.rx - p.rx, c.tx - p.tx}; d[0] != 0 || d[1] != 0 {
			out[n] = d
		}
	}
	return out
}

func (sp *Sampler) sample(now time.Time) {
	deltas := sp.update(now)
	if sp.sink != nil && len(deltas) > 0 {
		sp.sink(now, deltas) // di luar kunci sampler: sink mengunci Store
	}
}

// update membaca /proc, memperbarui keadaan sampler, dan mengembalikan selisih byte per interface (kalau sink dipasang).
func (sp *Sampler) update(now time.Time) map[string][2]uint64 {
	cpu := parseCPUStat(readFile("/proc/stat"))
	ifc := parseNetDev(readFile("/proc/net/dev"))
	dev, _ := parseRoute(readFile("/proc/net/route"))
	sp.mu.Lock()
	defer sp.mu.Unlock()
	first := sp.at.IsZero()
	dt := now.Sub(sp.at).Seconds()
	if !first {
		for k, c := range cpu {
			p, ok := sp.cpu[k]
			if !ok || c.total <= p.total || c.idle < p.idle {
				continue
			}
			sp.cpuPct[k] = clamp(100*(1-float64(c.idle-p.idle)/float64(c.total-p.total)), 0, 100)
		}
		if dt > 0 {
			for n, c := range ifc {
				p, ok := sp.ifc[n]
				if !ok || c.rx < p.rx || c.tx < p.tx {
					sp.rate[n] = [2]float64{}
					continue
				}
				sp.rate[n] = [2]float64{float64(c.rx-p.rx) / dt, float64(c.tx-p.tx) / dt}
			}
		}
		pt := SysPoint{T: now.Unix(), CPU: sp.cpuPct["cpu"]}
		if r, ok := sp.rate[dev]; ok {
			pt.Down, pt.Up = r[0], r[1]
		}
		sp.hist = append(sp.hist, pt)
		if len(sp.hist) > sysHistMax {
			sp.hist = append([]SysPoint(nil), sp.hist[len(sp.hist)-sysHistMax:]...)
		}
	}
	var deltas map[string][2]uint64
	if !first && sp.sink != nil {
		deltas = diffIfaces(sp.ifc, ifc)
	}
	sp.cpu, sp.ifc, sp.at = cpu, ifc, now
	return deltas
}

func (sp *Sampler) snapshot() (cpuPct float64, cores []float64, rate map[string][2]float64, hist []SysPoint, tot map[string]ifCtr) {
	sp.mu.Lock()
	defer sp.mu.Unlock()
	cpuPct = sp.cpuPct["cpu"]
	for i := 0; ; i++ {
		v, ok := sp.cpuPct["cpu"+strconv.Itoa(i)]
		if !ok {
			break
		}
		cores = append(cores, v)
	}
	rate = make(map[string][2]float64, len(sp.rate))
	for k, v := range sp.rate {
		rate[k] = v
	}
	tot = make(map[string]ifCtr, len(sp.ifc))
	for k, v := range sp.ifc {
		tot[k] = v
	}
	hist = append([]SysPoint(nil), sp.hist...)
	return
}

func clamp(v, lo, hi float64) float64 {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

// ---------- parser (menerima teks, supaya gampang dites) ----------

func readFile(p string) string {
	b, err := os.ReadFile(p)
	if err != nil {
		return ""
	}
	return string(b)
}

func lines(s string) []string { return strings.Split(strings.ReplaceAll(s, "\r", ""), "\n") }

func parseCPUStat(s string) map[string]cpuTimes {
	out := map[string]cpuTimes{}
	for _, ln := range lines(s) {
		f := strings.Fields(ln)
		if len(f) < 5 || !strings.HasPrefix(f[0], "cpu") {
			continue
		}
		var total, idle uint64
		for i, v := range f[1:] {
			if i >= 8 { // guest tidak dihitung dobel
				break
			}
			n, _ := strconv.ParseUint(v, 10, 64)
			total += n
			if i == 3 || i == 4 { // idle + iowait
				idle += n
			}
		}
		out[f[0]] = cpuTimes{idle: idle, total: total}
	}
	return out
}

func parseNetDev(s string) map[string]ifCtr {
	out := map[string]ifCtr{}
	for _, ln := range lines(s) {
		i := strings.Index(ln, ":")
		if i < 0 {
			continue
		}
		f := strings.Fields(ln[i+1:])
		if len(f) < 9 {
			continue
		}
		rx, _ := strconv.ParseUint(f[0], 10, 64)
		tx, _ := strconv.ParseUint(f[8], 10, 64)
		out[strings.TrimSpace(ln[:i])] = ifCtr{rx: rx, tx: tx}
	}
	return out
}

// parseRoute mengembalikan interface + gateway rute default dengan metric terkecil.
func parseRoute(s string) (dev, gw string) {
	best := -1
	for i, ln := range lines(s) {
		f := strings.Fields(ln)
		if i == 0 || len(f) < 8 || f[1] != "00000000" || f[7] != "00000000" {
			continue
		}
		fl, _ := strconv.ParseUint(f[3], 16, 32)
		if fl&1 == 0 { // RTF_UP
			continue
		}
		m, _ := strconv.Atoi(f[6])
		if best >= 0 && m >= best {
			continue
		}
		best, dev, gw = m, f[0], ""
		if v, err := strconv.ParseUint(f[2], 16, 32); err == nil && v != 0 {
			gw = net.IPv4(byte(v), byte(v>>8), byte(v>>16), byte(v>>24)).String()
		}
	}
	return
}

func parseMeminfo(s string) SysMem {
	kv := map[string]uint64{}
	for _, ln := range lines(s) {
		i := strings.Index(ln, ":")
		if i < 0 {
			continue
		}
		f := strings.Fields(ln[i+1:])
		if len(f) == 0 {
			continue
		}
		n, _ := strconv.ParseUint(f[0], 10, 64)
		kv[ln[:i]] = n * 1024
	}
	m := SysMem{Total: kv["MemTotal"], Free: kv["MemFree"]}
	cache := kv["Cached"] + kv["Buffers"] + kv["SReclaimable"]
	if sh := kv["Shmem"]; cache > sh {
		cache -= sh
	}
	m.Cache = cache
	if a, ok := kv["MemAvailable"]; ok {
		m.Avail = a
	} else {
		m.Avail = m.Free + cache
	}
	if m.Avail > m.Total {
		m.Avail = m.Total
	}
	m.Used = m.Total - m.Avail
	if m.Cache > m.Avail-min(m.Avail, m.Free) { // cache tidak boleh lebih dari (avail - free)
		m.Cache = m.Avail - min(m.Avail, m.Free)
	}
	return m
}

func parseLoad(s string) []float64 {
	f := strings.Fields(s)
	out := []float64{0, 0, 0}
	for i := 0; i < 3 && i < len(f); i++ {
		out[i], _ = strconv.ParseFloat(f[i], 64)
	}
	return out
}

// parseLeases: "expiry mac ip host clientid" (dnsmasq).
func parseLeases(s string, now time.Time) []SysClient {
	var out []SysClient
	for _, ln := range lines(s) {
		f := strings.Fields(ln)
		if len(f) < 4 {
			continue
		}
		exp, _ := strconv.ParseInt(f[0], 10, 64)
		c := SysClient{IP: f[2], MAC: strings.ToLower(f[1]), Source: "dhcp"}
		if f[3] != "*" {
			c.Name = f[3]
		}
		if exp == 0 {
			c.Lease = -1
		} else if c.Lease = exp - now.Unix(); c.Lease < 1 {
			continue // sewa sudah habis
		}
		out = append(out, c)
	}
	return out
}

// parseARP: hanya entri lengkap (flags 0x2) dan bukan MAC nol.
func parseARP(s string) []SysClient {
	var out []SysClient
	for i, ln := range lines(s) {
		f := strings.Fields(ln)
		if i == 0 || len(f) < 6 {
			continue
		}
		fl, _ := strconv.ParseUint(strings.TrimPrefix(f[2], "0x"), 16, 32)
		if fl&2 == 0 || f[3] == "00:00:00:00:00:00" {
			continue
		}
		out = append(out, SysClient{IP: f[0], MAC: strings.ToLower(f[3]), Iface: f[5], Source: "arp", Online: true})
	}
	return out
}

func parseDNS(s string) []string {
	var out []string
	for _, ln := range lines(s) {
		f := strings.Fields(ln)
		if len(f) >= 2 && f[0] == "nameserver" {
			if a, err := netip.ParseAddr(f[1]); err == nil && !a.IsLoopback() {
				out = append(out, a.String())
			}
		}
	}
	return out
}

func unquoteKV(s, key string) string {
	for _, ln := range lines(s) {
		if strings.HasPrefix(ln, key+"=") {
			return strings.Trim(strings.TrimSpace(ln[len(key)+1:]), `'"`)
		}
	}
	return ""
}

// ---------- pembacaan langsung dari sistem ----------

func readClients(uplink string, now time.Time) []SysClient {
	byIP := map[string]*SysClient{}
	var order []string
	add := func(c SysClient) {
		if x, ok := byIP[c.IP]; ok {
			if x.Name == "" {
				x.Name = c.Name
			}
			if c.Iface != "" {
				x.Iface, x.Online = c.Iface, c.Online
			}
			if c.Source == "dhcp" {
				x.Source, x.Lease, x.MAC = "dhcp", c.Lease, c.MAC
			}
			return
		}
		cc := c
		byIP[c.IP] = &cc
		order = append(order, c.IP)
	}
	for _, p := range []string{"/tmp/dhcp.leases", "/var/lib/misc/dnsmasq.leases"} {
		if s := readFile(p); s != "" {
			for _, c := range parseLeases(s, now) {
				add(c)
			}
			break
		}
	}
	for _, c := range parseARP(readFile("/proc/net/arp")) {
		if c.Iface == uplink {
			continue
		}
		add(c)
	}
	out := make([]SysClient, 0, len(order))
	for _, ip := range order {
		c := *byIP[ip]
		if c.Iface != "" {
			if m := bridgePorts(c.Iface); len(m) == 1 {
				c.Port = m[0]
			}
		}
		out = append(out, c)
	}
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].Online != out[j].Online {
			return out[i].Online
		}
		a, e1 := netip.ParseAddr(out[i].IP)
		b, e2 := netip.ParseAddr(out[j].IP)
		if e1 != nil || e2 != nil {
			return out[i].IP < out[j].IP
		}
		return a.Less(b)
	})
	return out
}

func bridgePorts(name string) []string {
	ents, err := os.ReadDir(filepath.Join("/sys/class/net", name, "brif"))
	if err != nil {
		return nil
	}
	var out []string
	for _, e := range ents {
		out = append(out, e.Name())
	}
	return out
}

func sysfs(name, file string) string {
	return strings.TrimSpace(readFile(filepath.Join("/sys/class/net", name, file)))
}

func skipIface(n string) bool {
	if n == "lo" {
		return true
	}
	for _, p := range []string{"ifb", "dummy", "bond", "teql", "sit", "ip6tnl", "ip6gre", "gre", "erspan", "veth", "docker", "nlmon"} {
		if strings.HasPrefix(n, p) {
			return true
		}
	}
	return false
}

func ifaceKind(n string) string {
	switch {
	case strings.HasPrefix(n, "br-") || strings.HasPrefix(n, "br_") || n == "br0":
		return "bridge"
	case strings.HasPrefix(n, "wwan") || strings.HasPrefix(n, "rmnet") || strings.HasPrefix(n, "ppp") || strings.HasPrefix(n, "qmi"):
		return "modem"
	case strings.HasPrefix(n, "usb") || strings.HasPrefix(n, "rndis"):
		return "usb"
	case strings.HasPrefix(n, "tun") || strings.HasPrefix(n, "tap") || strings.HasPrefix(n, "wg") ||
		strings.HasPrefix(n, "meta") || strings.HasPrefix(n, "clash") || strings.HasPrefix(n, "utun"):
		return "tunnel"
	case strings.HasPrefix(n, "eth") || strings.HasPrefix(n, "en") || strings.HasPrefix(n, "lan") || strings.HasPrefix(n, "wan"):
		return "ethernet"
	}
	return "other"
}

func readIfaces(uplink string, rate map[string][2]float64, tot map[string]ifCtr) []SysIface {
	ifs, err := net.Interfaces()
	if err != nil {
		return []SysIface{}
	}
	out := []SysIface{}
	for _, ic := range ifs {
		if skipIface(ic.Name) {
			continue
		}
		si := SysIface{Name: ic.Name, Kind: ifaceKind(ic.Name), Uplink: ic.Name == uplink,
			Up: ic.Flags&net.FlagUp != 0, MAC: strings.ToLower(ic.HardwareAddr.String()), IPs: []string{}}
		switch car := sysfs(ic.Name, "carrier"); car {
		case "1":
			si.Link = true
		case "0":
			si.Link = false
		default:
			op := sysfs(ic.Name, "operstate")
			si.Link = si.Up && (op == "up" || op == "unknown")
		}
		if si.Link {
			if v, err := strconv.Atoi(sysfs(ic.Name, "speed")); err == nil && v > 0 {
				si.Speed = v
			}
		}
		if l, err := os.Readlink(filepath.Join("/sys/class/net", ic.Name, "master")); err == nil {
			si.Master = filepath.Base(l)
		}
		if addrs, err := ic.Addrs(); err == nil {
			for _, a := range addrs {
				ipn, ok := a.(*net.IPNet)
				if !ok {
					continue
				}
				ad, ok := netip.AddrFromSlice(ipn.IP)
				if !ok || ad.Unmap().IsLinkLocalUnicast() || ad.Unmap().IsMulticast() {
					continue
				}
				ones, _ := ipn.Mask.Size()
				si.IPs = append(si.IPs, ad.Unmap().String()+"/"+strconv.Itoa(ones))
			}
		}
		sort.SliceStable(si.IPs, func(i, j int) bool { // IPv4 dulu
			return !strings.Contains(si.IPs[i], ":") && strings.Contains(si.IPs[j], ":")
		})
		if c, ok := tot[ic.Name]; ok {
			si.Rx, si.Tx = c.rx, c.tx
		}
		if r, ok := rate[ic.Name]; ok {
			si.RxRate, si.TxRate = r[0], r[1]
		}
		out = append(out, si)
	}
	// uplink dulu, lalu bridge/LAN, lalu sisanya menurut nama
	rank := func(s SysIface) int {
		switch {
		case s.Uplink:
			return 0
		case s.Kind == "bridge":
			return 1
		case s.Kind == "tunnel":
			return 3
		}
		return 2
	}
	sort.SliceStable(out, func(i, j int) bool {
		if ri, rj := rank(out[i]), rank(out[j]); ri != rj {
			return ri < rj
		}
		return out[i].Name < out[j].Name
	})
	return out
}

func readTemp() float64 {
	var best float64
	zs, _ := filepath.Glob("/sys/class/thermal/thermal_zone*/temp")
	for _, z := range zs {
		v, err := strconv.ParseFloat(strings.TrimSpace(readFile(z)), 64)
		if err != nil {
			continue
		}
		if v > 1000 {
			v /= 1000
		}
		if v > 0 && v < 150 && v > best {
			best = v
		}
	}
	return best
}

func mountFS(path string) string {
	fs := ""
	for _, ln := range lines(readFile("/proc/mounts")) {
		f := strings.Fields(ln)
		if len(f) >= 3 && f[1] == path {
			fs = f[2]
		}
	}
	return fs
}

func readDisks() []SysDisk {
	out := []SysDisk{}
	for _, d := range []struct{ key, path string }{{"root", "/"}, {"tmp", "/tmp"}} {
		var fs syscall.Statfs_t
		if err := syscall.Statfs(d.path, &fs); err != nil || fs.Blocks == 0 {
			continue
		}
		bs := uint64(fs.Bsize)
		out = append(out, SysDisk{Key: d.key, FS: mountFS(d.path), Total: bs * uint64(fs.Blocks), Free: bs * uint64(fs.Bavail)})
	}
	return out
}

func readModel() string {
	for _, p := range []string{"/tmp/sysinfo/model", "/proc/device-tree/model", "/sys/devices/virtual/dmi/id/product_name"} {
		if s := strings.TrimSpace(strings.Trim(readFile(p), "\x00\n ")); s != "" {
			return s
		}
	}
	return ""
}

func readKernel() string {
	var u syscall.Utsname
	if syscall.Uname(&u) != nil {
		return ""
	}
	b := make([]byte, 0, len(u.Release))
	for _, c := range u.Release {
		if c == 0 {
			break
		}
		b = append(b, byte(c))
	}
	return string(b)
}

func readOSName() string {
	if s := readFile("/etc/openwrt_release"); s != "" {
		if d := unquoteKV(s, "DISTRIB_DESCRIPTION"); d != "" {
			return d
		}
	}
	return unquoteKV(readFile("/etc/os-release"), "PRETTY_NAME")
}

func readDNS() []string {
	for _, p := range []string{"/tmp/resolv.conf.d/resolv.conf.auto", "/tmp/resolv.conf.auto", "/etc/resolv.conf"} {
		if d := parseDNS(readFile(p)); len(d) > 0 {
			return d
		}
	}
	return []string{}
}

func readUint(p string) uint64 {
	v, _ := strconv.ParseUint(strings.TrimSpace(readFile(p)), 10, 64)
	return v
}

func buildSystem(now time.Time) SysInfo {
	cpuPct, cores, rate, hist, tot := sys.snapshot()
	dev, gw := parseRoute(readFile("/proc/net/route"))
	host, _ := os.Hostname()
	si := SysInfo{
		Now: now.Unix(), Platform: platform, Host: host, Model: readModel(), OS: readOSName(), Kernel: readKernel(),
		Uptime:    readUptime(),
		CPU:       SysCPU{Pct: cpuPct, Cores: cores, Load: parseLoad(readFile("/proc/loadavg")), Temp: readTemp()},
		Mem:       parseMeminfo(readFile("/proc/meminfo")),
		Disks:     readDisks(),
		Ifaces:    readIfaces(dev, rate, tot),
		Clients:   readClients(dev, now),
		ConnCount: readUint("/proc/sys/net/netfilter/nf_conntrack_count"),
		ConnMax:   readUint("/proc/sys/net/netfilter/nf_conntrack_max"),
		Hist:      hist,
	}
	if cores == nil {
		si.CPU.Cores = []float64{}
	}
	if si.Hist == nil {
		si.Hist = []SysPoint{}
	}
	if dev != "" {
		si.Uplink = &SysUplink{Iface: dev, Gateway: gw, DNS: readDNS()}
	}
	return si
}

func registerSystem(mux *http.ServeMux) {
	mux.HandleFunc("/api/system", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, buildSystem(time.Now()))
	})
}
