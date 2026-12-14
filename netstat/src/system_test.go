package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestParseCPUAndNetDev(t *testing.T) {
	c := parseCPUStat("cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 40 0 20 400 40 0 0 0 0 0\nintr 1\n")
	if c["cpu"].total != 1000 || c["cpu"].idle != 850 || c["cpu0"].total != 500 {
		t.Fatalf("cpu: %+v", c)
	}
	n := parseNetDev("Inter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n  usb0: 1000 5 0 0 0 0 0 0 2000 6 0 0 0 0 0 0\n    lo: 1 1 0 0 0 0 0 0 1 1 0 0 0 0 0 0\n")
	if n["usb0"].rx != 1000 || n["usb0"].tx != 2000 {
		t.Fatalf("netdev: %+v", n)
	}
}

func TestParseRouteDefaultPicksLowestMetric(t *testing.T) {
	// 81 2A A8 C0 = 192.168.42.129 (little endian)
	r := "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\n" +
		"eth1\t00000000\t0101A8C0\t0003\t0\t0\t50\t00000000\t0\t0\t0\n" +
		"usb0\t00000000\t812AA8C0\t0003\t0\t0\t10\t00000000\t0\t0\t0\n" +
		"br-lan\t0003A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n"
	dev, gw := parseRoute(r)
	if dev != "usb0" || gw != "192.168.42.129" {
		t.Fatalf("route: %s %s", dev, gw)
	}
	if d, _ := parseRoute("Iface\n"); d != "" {
		t.Fatal("tanpa rute default harus kosong")
	}
}

func TestParseMeminfo(t *testing.T) {
	m := parseMeminfo("MemTotal: 1000 kB\nMemFree: 600 kB\nMemAvailable: 900 kB\nBuffers: 10 kB\nCached: 300 kB\nShmem: 20 kB\nSReclaimable: 5 kB\n")
	if m.Total != 1000*1024 || m.Used != 100*1024 || m.Avail != 900*1024 {
		t.Fatalf("mem: %+v", m)
	}
	if m.Cache != 295*1024 || m.Cache+m.Free > m.Avail+1 {
		t.Fatalf("cache harus <= avail-free: %+v", m)
	}
	// tanpa MemAvailable (kernel lama)
	if m2 := parseMeminfo("MemTotal: 100 kB\nMemFree: 10 kB\nCached: 20 kB\n"); m2.Avail != 30*1024 {
		t.Fatalf("fallback avail: %+v", m2)
	}
}

func TestParseLeasesARPAndDNS(t *testing.T) {
	now := time.Unix(1000, 0)
	l := parseLeases("2800 0a:5b:65:d7:65:27 192.168.3.4 POCO-C65 01:aa\n500 aa:bb:cc:dd:ee:ff 192.168.3.9 old *\n0 11:22:33:44:55:66 192.168.3.7 * *\n", now)
	if len(l) != 2 || l[0].Name != "POCO-C65" || l[0].Lease != 1800 || l[1].Lease != -1 || l[1].Name != "" {
		t.Fatalf("leases: %+v", l)
	}
	a := parseARP("IP address       HW type     Flags       HW address            Mask     Device\n" +
		"192.168.3.4      0x1         0x2         0A:5B:65:D7:65:27     *        br-lan\n" +
		"192.168.3.50     0x1         0x0         00:00:00:00:00:00     *        br-lan\n")
	if len(a) != 1 || a[0].MAC != "0a:5b:65:d7:65:27" || a[0].Iface != "br-lan" || !a[0].Online {
		t.Fatalf("arp: %+v", a)
	}
	if d := parseDNS("nameserver 127.0.0.1\nnameserver 8.8.8.8\n"); len(d) != 1 || d[0] != "8.8.8.8" {
		t.Fatalf("dns: %v", d)
	}
	if v := unquoteKV("DISTRIB_DESCRIPTION='OpenWrt 24.10.4'\n", "DISTRIB_DESCRIPTION"); v != "OpenWrt 24.10.4" {
		t.Fatalf("kv: %q", v)
	}
}

func TestSamplerRatesAndAPI(t *testing.T) {
	sp := &Sampler{cpuPct: map[string]float64{}, rate: map[string][2]float64{}}
	sp.cpu = map[string]cpuTimes{"cpu": {idle: 800, total: 1000}}
	sp.ifc = map[string]ifCtr{"usb0": {rx: 1000, tx: 100}}
	sp.at = time.Unix(100, 0)
	// simulasi satu sampel manual (tanpa baca /proc)
	cpu := map[string]cpuTimes{"cpu": {idle: 850, total: 1100}}
	if got := clamp(100*(1-float64(cpu["cpu"].idle-sp.cpu["cpu"].idle)/float64(cpu["cpu"].total-sp.cpu["cpu"].total)), 0, 100); got != 50 {
		t.Fatalf("cpu%%: %v", got)
	}
	mux := http.NewServeMux()
	registerSystem(mux)
	ts := httptest.NewServer(mux)
	defer ts.Close()
	r, err := http.Get(ts.URL + "/api/system")
	if err != nil || r.StatusCode != 200 {
		t.Fatalf("api: %v %v", err, r)
	}
	var si SysInfo
	if err := json.NewDecoder(r.Body).Decode(&si); err != nil {
		t.Fatal(err)
	}
	if si.Ifaces == nil || si.Hist == nil || si.Clients == nil || si.CPU.Cores == nil {
		t.Fatalf("slice JSON tidak boleh null: %+v", si)
	}
}

func TestDetectPlatform(t *testing.T) {
	if detectPlatform("openwrt") != PlatOpenWrt || detectPlatform("box") != PlatBox {
		t.Fatal("flag harus menang")
	}
}
