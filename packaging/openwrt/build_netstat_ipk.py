#!/usr/bin/env python3
"""
Hikari /.CLASH — paket OpenWrt (.ipk) untuk Hikari NetStat (collector statistik trafik Mihomo).

    python3 packaging/openwrt/build_netstat_ipk.py                    # aarch64_generic -> hasil/ipk/
    python3 packaging/openwrt/build_netstat_ipk.py --arch aarch64_cortex-a53
    python3 packaging/openwrt/build_netstat_ipk.py --arch x86_64 --binary /path/hikari-stats-amd64

Binary bawaan repo (netstat/bin/hikari-stats) adalah Go static linux/arm64, jadi cocok untuk router arsitektur
aarch64_* (cek `opkg print-architecture`). Untuk arsitektur lain, build dulu binary-nya (netstat/build.sh,
ubah GOARCH) lalu berikan lewat --binary. Isi paket: /usr/bin/hikari-stats, init script procd
/etc/init.d/hikari-stats, config /etc/hikari-stats/stats.conf (conffile, izin 600, tidak ditimpa saat upgrade),
dan menu LuCI Services > Hikari NetStat (menu.d + ACL rpcd + view JS yang menanam laporan).
Tidak ada dependensi paket lain (binary static, zona waktu sudah tertanam).
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_ipk as bi                      # noqa: E402  (pakai ulang pembuat tar/gzip deterministik)

ROOT = bi.ROOT
PKG = "hikari-netstat"
DEFAULT_ARCH = "aarch64_generic"
BIN_PATH = "/usr/bin/hikari-stats"
INIT_PATH = "/etc/init.d/hikari-stats"
CONF_DIR = "/etc/hikari-stats"
CONF_PATH = CONF_DIR + "/stats.conf"
MENU_PATH = "/usr/share/luci/menu.d/luci-app-hikari-netstat.json"
ACL_PATH = "/usr/share/rpcd/acl.d/luci-app-hikari-netstat.json"
VIEW_PATH = "/www/luci-static/resources/view/hikari-netstat/status.js"

INIT_SCRIPT = r"""#!/bin/sh /etc/rc.common
# Hikari NetStat: collector statistik trafik Mihomo (Nikki/OpenClash). Config: /etc/hikari-stats/stats.conf
USE_PROCD=1
START=99
STOP=10
CONF=/etc/hikari-stats/stats.conf

# Secret controller yang BENAR-BENAR dipakai core. Nikki/OpenClash bisa menimpa `secret` dari config profil
# (mis. lewat Mixin Nikki), jadi dibaca dari config yang berjalan. Kosong bila tidak ada secret.
detect_secret() {
	local f s
	for f in ${HIKARI_SECRET_FILES:-/etc/nikki/run/config.yaml /etc/openclash/config.yaml}; do
		[ -r "$f" ] || continue
		s="$(sed -n 's/^secret:[[:space:]]*//p' "$f" | head -n 1 | tr -d '\r')"
		s="${s%\"}"; s="${s#\"}"; s="${s%\'}"; s="${s#\'}"
		[ -n "$s" ] && { echo "$s"; return 0; }
	done
	return 0
}

# IP LAN router (alamat laporan bisa dibuka dari HP/PC lewat menu LuCI). Fallback 127.0.0.1.
lan_ip() {
	local ip
	ip="$(uci -q get network.lan.ipaddr 2>/dev/null | head -n 1)"
	ip="${ip%%/*}"
	echo "${ip:-127.0.0.1}"
}

start_service() {
	API="http://127.0.0.1:9090"; SECRET=""; LISTEN=""; WIFI=""
	TZ_NAME="Asia/Jakarta"; INTERVAL="3s"; FLUSH="10m"; DATA="/etc/hikari-stats/stats.json"
	[ -f "$CONF" ] && . "$CONF"
	[ -n "$SECRET" ] || SECRET="$(detect_secret)"
	[ -n "$LISTEN" ] || LISTEN="$(lan_ip):9199"
	mkdir -p "$(dirname "$DATA")"
	set -- -api "$API" -data "$DATA" -listen "$LISTEN" -tz "$TZ_NAME" -interval "$INTERVAL" -flush "$FLUSH"
	[ -n "$WIFI" ] && set -- "$@" -wifi "$WIFI"
	procd_open_instance
	procd_set_param command /usr/bin/hikari-stats "$@"
	procd_set_param env HIKARI_SECRET="$SECRET"
	procd_set_param respawn 3600 5 0
	procd_set_param stdout 1
	procd_set_param stderr 1
	procd_close_instance
}

service_triggers() {
	procd_add_reload_trigger hikari-stats
}
"""

CONF_TEXT = """# Hikari NetStat di OpenWrt. Format shell: KEY="nilai". Setelah diubah: /etc/init.d/hikari-stats restart

# Alamat external-controller Mihomo (Nikki/OpenClash default 9090).
API="http://127.0.0.1:9090"

# Secret controller. KOSONG = otomatis dibaca dari config yang sedang berjalan (/etc/nikki/run/config.yaml atau
# /etc/openclash/config.yaml). Isi manual hanya kalau deteksi otomatis tidak cocok. Catatan: Mixin Nikki menimpa secret
# dari config profil, jadi `secret:` di config.yaml hasil generate belum tentu yang dipakai core.
SECRET=""

# Alamat halaman laporan. KOSONG = IP LAN router + port 9199 (mis. 192.168.3.1:9199), bisa dibuka dari HP/PC di LAN
# dan dari menu LuCI Services > Hikari NetStat. Port 9199 (bukan 9099 bawaan NetStat Android/Box) supaya tidak bentrok.
# Halaman TIDAK punya login: siapa pun di LAN bisa membukanya. Mau tertutup? LISTEN="127.0.0.1:9199"
# (akses lewat: ssh -L 9199:127.0.0.1:9199 root@router; menu LuCI tidak bisa menampilkannya).
LISTEN=""

# CIDR sumber yang dihitung WiFi. Di router semua client LAN berIP 192.168.x.x, jadi pemisahan WiFi vs Data
# tidak bermakna; fokus ke total harian/mingguan/bulanan, group, dan jalur keluar.
WIFI=""

TZ_NAME="Asia/Jakarta"
INTERVAL="3s"

# Jeda simpan ke file. Router menyimpan di flash, jadi dibuat jarang (reboot mendadak bisa kehilangan sampai nilai ini).
FLUSH="10m"

# Lokasi data. Taruh di USB/extroot bila flash kecil, mis. DATA="/mnt/sda1/hikari-stats/stats.json"
DATA="/etc/hikari-stats/stats.json"
"""

# Menu LuCI (Services > Hikari NetStat): halaman view yang menanam laporan NetStat.
MENU_JSON = """{
	"admin/services/hikari-netstat": {
		"title": "Hikari NetStat",
		"order": 60,
		"action": {
			"type": "view",
			"path": "hikari-netstat/status"
		},
		"depends": {
			"acl": [ "luci-app-hikari-netstat" ]
		}
	}
}
"""

ACL_JSON = """{
	"luci-app-hikari-netstat": {
		"description": "Grant access to Hikari NetStat",
		"read": {
			"file": {
				"/etc/hikari-stats/stats.conf": [ "read" ]
			}
		}
	}
}
"""

VIEW_JS = r"""'use strict';
'require view';
'require fs';

/* Hikari NetStat: halaman laporan di dalam LuCI (Services > Hikari NetStat). */
return view.extend({
	load: function() {
		return L.resolveDefault(fs.read('/etc/hikari-stats/stats.conf'), '');
	},

	render: function(conf) {
		conf = conf || '';
		var m = /^LISTEN="?[^"\n]*:(\d+)"?\s*$/m.exec(conf);
		var port = m ? m[1] : '9199';
		var loopback = /^LISTEN="?(127\.|localhost|\[::1\])/m.test(conf);
		var url = 'http://' + location.hostname + ':' + port + '/';
		var link = E('a', { href: url, target: '_blank', rel: 'noopener' }, url);
		var nodes = [];

		if (loopback)
			nodes.push(E('div', { 'class': 'alert-message warning' }, [
				_('LISTEN di stats.conf masih loopback (127.0.0.1), jadi tidak bisa dibuka dari browser. Kosongkan nilainya (LISTEN="") lalu jalankan: /etc/init.d/hikari-stats restart')
			]));

		if (location.protocol === 'https:')
			nodes.push(E('div', { 'class': 'alert-message warning' }, [
				_('LuCI dibuka lewat HTTPS, sedangkan NetStat hanya HTTP, jadi browser memblokir tampilan tertanam. Buka di tab baru: '), link
			]));
		else
			nodes.push(E('iframe', {
				src: url,
				style: 'width:100%;height:calc(100vh - 230px);min-height:520px;border:0;border-radius:6px;background:#0b0b14'
			}));

		nodes.push(E('p', { 'class': 'cbi-section-descr' }, [ _('Buka di tab baru: '), link ]));
		return E('div', {}, nodes);
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
"""

POSTINST = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache 2>/dev/null
/etc/init.d/rpcd reload >/dev/null 2>&1
/etc/init.d/hikari-stats enable
/etc/init.d/hikari-stats stop >/dev/null 2>&1
/etc/init.d/hikari-stats start
echo "hikari-netstat jalan. Buka lewat LuCI: Services > Hikari NetStat (muat ulang halaman LuCI), atau http://<IP-router>:9199/"
echo "Secret controller dibaca otomatis dari config Nikki/OpenClash yang berjalan (isi SECRET di /etc/hikari-stats/stats.conf hanya bila perlu)."
exit 0
"""

PRERM = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
/etc/init.d/hikari-stats stop 2>/dev/null
/etc/init.d/hikari-stats disable 2>/dev/null
rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache 2>/dev/null
exit 0
"""


def build_data(binary_path, mtime):
    """data.tar.gz paket NetStat. Return (bytes, total_size)."""
    with open(binary_path, "rb") as f:
        binary = f.read()
    init = INIT_SCRIPT.encode("utf-8")
    conf = CONF_TEXT.encode("utf-8")
    luci = [
        (MENU_PATH, MENU_JSON.encode("utf-8")),
        (ACL_PATH, ACL_JSON.encode("utf-8")),
        (VIEW_PATH, VIEW_JS.encode("utf-8")),
    ]
    total = len(binary) + len(init) + len(conf) + sum(len(d) for _, d in luci)
    dirs = ["usr", "usr/bin", "usr/share", "usr/share/luci", "usr/share/luci/menu.d", "usr/share/rpcd", "usr/share/rpcd/acl.d",
            "etc", "etc/init.d", "etc/hikari-stats", "www", "www/luci-static", "www/luci-static/resources",
            "www/luci-static/resources/view", "www/luci-static/resources/view/hikari-netstat"]

    def members(tar):
        for d in dirs:
            tar.addfile(bi._info("./" + d + "/", mtime, 0o700 if d == "etc/hikari-stats" else 0o755, kind=bi.tarfile.DIRTYPE))
        bi._add_bytes(tar, "./" + BIN_PATH.lstrip("/"), binary, 0o755, mtime)
        bi._add_bytes(tar, "./" + INIT_PATH.lstrip("/"), init, 0o755, mtime)
        bi._add_bytes(tar, "./" + CONF_PATH.lstrip("/"), conf, 0o600, mtime)
        for path, data in luci:
            bi._add_bytes(tar, "./" + path.lstrip("/"), data, 0o644, mtime)

    return bi._tgz(members, mtime), total


def build_control(version, revision, arch, installed_kb, mtime):
    control = (
        f"Package: {PKG}\n"
        f"Version: {version}-{revision}\n"
        f"Source: {bi.SOURCE_URL}\n"
        f"SourceName: {PKG}\n"
        "Section: net\n"
        "Maintainer: nexterade\n"
        f"Architecture: {arch}\n"
        f"Installed-Size: {installed_kb}\n"
        "Description: Hikari NetStat - statistik trafik Mihomo (harian/mingguan/bulanan, group, jalur keluar)\n"
        " untuk Nikki/OpenClash. Binary static Go, jalan sebagai service procd.\n"
    )

    def members(tar):
        bi._add_bytes(tar, "./control", control.encode("utf-8"), 0o644, mtime)
        bi._add_bytes(tar, "./postinst", POSTINST.encode("utf-8"), 0o755, mtime)
        bi._add_bytes(tar, "./prerm", PRERM.encode("utf-8"), 0o755, mtime)
        bi._add_bytes(tar, "./conffiles", (CONF_PATH + "\n").encode("utf-8"), 0o644, mtime)

    return bi._tgz(members, mtime), control


def build(out_dir=None, revision=1, root=ROOT, mtime=None, arch=DEFAULT_ARCH, binary=None):
    """Bangun .ipk NetStat. Return path file."""
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", bi.time.time())) if mtime is None else int(mtime)
    binary = binary or os.path.join(root, "netstat", "bin", "hikari-stats")
    if not os.path.isfile(binary):
        raise FileNotFoundError(f"binary tidak ada: {binary}")
    if not arch.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"nama arsitektur tidak valid: {arch}")
    version = bi.read_version(root)
    data, total = build_data(binary, mtime)
    control_tgz, _ = build_control(version, revision, arch, -(-total // 1024), mtime)
    out_dir = out_dir or os.path.join(root, "hasil", "ipk")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{PKG}_{version}-{revision}_{arch}.ipk")

    def members(tar):
        bi._add_bytes(tar, "./debian-binary", b"2.0\n", 0o644, mtime)
        bi._add_bytes(tar, "./data.tar.gz", data, 0o644, mtime)
        bi._add_bytes(tar, "./control.tar.gz", control_tgz, 0o644, mtime)

    with open(path, "wb") as f:
        f.write(bi._tgz(members, mtime))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bangun paket .ipk Hikari NetStat untuk OpenWrt (opkg)")
    ap.add_argument("--out", help="folder keluaran (default: hasil/ipk)")
    ap.add_argument("--revision", type=int, default=1)
    ap.add_argument("--arch", default=DEFAULT_ARCH, help="arsitektur opkg (default aarch64_generic)")
    ap.add_argument("--binary", help="binary hikari-stats untuk arsitektur itu (default netstat/bin/hikari-stats = arm64)")
    args = ap.parse_args(argv)
    path = build(args.out, args.revision, arch=args.arch, binary=args.binary)
    print(f"OK: {path} ({os.path.getsize(path) / 1024 / 1024:.2f} MB)")
    print("Pasang:  scp -O <file> root@192.168.1.1:/tmp/ && ssh root@192.168.1.1 'opkg install /tmp/" + os.path.basename(path) + "'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
