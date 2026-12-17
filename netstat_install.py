"""Pasang & kontrol Hikari NetStat dari menu Misc (Android berroot dan OpenWrt).

Modul ini murni logika (deteksi arsitektur, pencarian paket/binary, penyusunan perintah) supaya mudah dites.
Eksekusi perintah dan persetujuan pengguna ada di hikari_converter.feature_misc_netstat.
"""
import glob
import os
import re
import shlex
import subprocess

q = shlex.quote

RUNNER = None            # tes: fungsi (kind, cmd, timeout) -> (rc, out)

ACTIONS = ("install", "status", "start", "restart", "stop", "uninstall")
ANDROID_DIR = "/data/adb/hikari-stats"
ANDROID_SERVICE = "/data/adb/service.d/hikari-stats.sh"
OPENWRT_INIT = "/etc/init.d/hikari-stats"
OPENWRT_CONF = "/etc/hikari-stats/stats.conf"


# ------------------------------------------------------------------ deteksi
def parse_opkg_arches(text):
    """Dari keluaran `opkg print-architecture`: daftar arsitektur selain all/noarch, prioritas tertinggi dulu."""
    got = {}
    for line in (text or "").splitlines():
        m = re.match(r"\s*arch\s+(\S+)\s+(\d+)", line)
        if m and m.group(1) not in ("all", "noarch"):
            got[m.group(1)] = int(m.group(2))
    return sorted(got, key=lambda k: -got[k])


def goarch_for(machine, opkg_arch=None):
    """(GOARCH, GOARM/GOMIPS atau '') dari uname -m dan nama arsitektur opkg. (None, '') kalau tidak dikenal."""
    m = (machine or "").lower()
    oa = (opkg_arch or "").lower()
    if oa.startswith("mips64el"):
        return "mips64le", ""
    if oa.startswith("mips64"):
        return "mips64", ""
    if oa.startswith("mipsel"):
        return "mipsle", "softfloat"
    if oa.startswith("mips"):
        return "mips", "softfloat"
    if m in ("aarch64", "arm64", "aarch64_be"):
        return "arm64", ""
    if m in ("armv7l", "armv8l", "armv7", "arm"):
        return "arm", "7"
    if m in ("armv6l",):
        return "arm", "6"
    if m in ("x86_64", "amd64"):
        return "amd64", ""
    if m in ("i386", "i486", "i586", "i686"):
        return "386", ""
    return None, ""


def detect(openwrt, android, machine, opkg_arches=None):
    """Dict {kind: 'openwrt'|'android'|None, machine, opkg_arches, opkg_arch (teratas), goarch, goextra}."""
    kind = "openwrt" if openwrt else "android" if android else None
    arches = list(opkg_arches or []) if kind == "openwrt" else []
    top = arches[0] if arches else None
    goarch, extra = goarch_for(machine, top)
    return {"kind": kind, "machine": machine or "?", "opkg_arches": arches, "opkg_arch": top,
            "goarch": goarch, "goextra": extra}


# ------------------------------------------------------------------ binary & paket
def binary_for(repo, goarch):
    """Binary hikari-stats untuk GOARCH. arm64 = netstat/bin/hikari-stats (bawaan repo); lainnya netstat/bin/hikari-stats-<goarch>."""
    if not goarch:
        return None
    base = os.path.join(repo, "netstat", "bin")
    p = os.path.join(base, "hikari-stats" if goarch == "arm64" else f"hikari-stats-{goarch}")
    return p if os.path.isfile(p) else None


def go_build_cmd(repo, goarch, extra=""):
    """Perintah shell untuk membangun binary arsitektur lain dari sumber Go (butuh toolchain Go di perangkat)."""
    env = f"CGO_ENABLED=0 GOOS=linux GOARCH={goarch}"
    if goarch == "arm" and extra:
        env += f" GOARM={extra}"
    if goarch.startswith("mips") and extra:
        env += f" GOMIPS={extra}" if goarch in ("mips", "mipsle") else ""
    out = os.path.join(repo, "netstat", "bin", f"hikari-stats-{goarch}")
    return f"cd {q(os.path.join(repo, 'netstat', 'src'))} && {env} go build -trimpath -ldflags '-s -w' -o {q(out)} ."


def _ver(name):
    m = re.match(r"hikari-netstat_(\d+)\.(\d+)\.(\d+)-(\d+)_", os.path.basename(name))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0, 0)


def find_ipk(search_dirs, opkg_arches, version=None):
    """Cari hikari-netstat_*_<arsitektur>.ipk (arsitektur apa pun dari daftar opkg router).
    Prioritas: versi sama dengan `version` (X.Y.Z), lalu versi tertinggi, lalu terbaru."""
    if isinstance(opkg_arches, str):
        opkg_arches = [opkg_arches]
    found = []
    for d in search_dirs:
        for a in opkg_arches or []:
            found += glob.glob(os.path.join(d, f"hikari-netstat_*_{a}.ipk"))
    found = sorted(set(os.path.abspath(f) for f in found))
    if not found:
        return None

    def key(f):
        v = _ver(f)
        return (version is not None and ".".join(map(str, v[:3])) == version, v, os.path.getmtime(f))
    return max(found, key=key)


def ipk_search_dirs(repo, cwd=None, home=None):
    dirs = [os.path.join(repo, "hasil", "ipk"), "/tmp", home or os.path.expanduser("~"), cwd or os.getcwd(), repo]
    seen, out = set(), []
    for d in dirs:
        if d and d not in seen and os.path.isdir(d):
            seen.add(d); out.append(d)
    return out


def build_ipk_cmd(repo, opkg_arch, binary):
    """Perintah membangun .ipk NetStat (butuh packaging/openwrt/build_netstat_ipk.py, ada di git clone, tidak di paket hikari-clash)."""
    script = os.path.join(repo, "packaging", "openwrt", "build_netstat_ipk.py")
    return f"python3 {q(script)} --arch {q(opkg_arch)} --binary {q(binary)} --out {q(os.path.join(repo, 'hasil', 'ipk'))}"


def has_builder(repo):
    return os.path.isfile(os.path.join(repo, "packaging", "openwrt", "build_netstat_ipk.py"))


# ------------------------------------------------------------------ perintah kontrol
def _guard(path, kind):
    where = "opkg install hikari-netstat" if kind == "openwrt" else "menu ini ➜ Install"
    return f"[ -e {q(path)} ] || {{ echo 'NetStat belum terpasang ({where})'; exit 3; }}"


def control_cmds(kind, action, repo=None, ipk=None, root_path=lambda p: p):
    """Daftar perintah shell untuk `action`. Android dijalankan lewat su (root_path memetakan /sdcard ➜ /data/media/0)."""
    if action not in ACTIONS:
        raise ValueError(f"aksi tidak dikenal: {action}")
    if kind == "openwrt":
        if action == "install":
            if not ipk:
                raise ValueError("path .ipk diperlukan")
            return [f"opkg install {q(ipk)}"]
        g = _guard(OPENWRT_INIT, kind)
        if action == "uninstall":
            return [f"{g}; opkg remove hikari-netstat"]    # stats.conf dan stats.json tetap (conffile / data)
        if action == "status":
            return [f"{g}; {OPENWRT_INIT} status; opkg list-installed hikari-netstat 2>/dev/null; "
                    f"grep -E '^(LISTEN|API|DATA)=' {OPENWRT_CONF} 2>/dev/null; logread -e hikari-stats 2>/dev/null | tail -n 5"]
        return [f"{g}; {OPENWRT_INIT} {action}"]
    if kind == "android":
        ctl = f"{ANDROID_DIR}/stats-ctl.sh"
        if action == "install":
            if not repo:
                raise ValueError("folder repo diperlukan")
            return [f"sh {q(root_path(os.path.join(repo, 'netstat', 'install.sh')))}"]
        g = _guard(ctl, kind)
        if action == "uninstall":    # sama dengan `install.sh uninstall`, tapi tidak butuh folder repo
            return [f"{g}; sh {ctl} stop; rm -f {ANDROID_SERVICE} {ANDROID_DIR}/hikari-stats {ctl} {ANDROID_DIR}/stats.pid; "
                    f"echo 'dicopot. Data & config tetap ada di {ANDROID_DIR}'"]
        return [f"{g}; sh {ctl} {action}"]
    raise ValueError("platform tidak didukung")


def android_ready(repo):
    """Berkas yang dibutuhkan install.sh ada di repo/netstat/?"""
    n = os.path.join(repo, "netstat")
    return all(os.path.isfile(os.path.join(n, f)) for f in ("install.sh", "stats-ctl.sh", "stats.conf.example"))


def run(kind, cmd, timeout=120, root_runner=None):
    """Jalankan `cmd`. Android lewat root_runner (boxutil.run_root = su -c); OpenWrt/lokal lewat sh -c biasa. Return (rc, output). Tidak raise."""
    if RUNNER is not None:
        return RUNNER(kind, cmd, timeout)
    if kind == "android":
        return root_runner(cmd, timeout)
    try:
        r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"timeout {timeout} detik"
    except OSError as e:
        return 126, str(e)
