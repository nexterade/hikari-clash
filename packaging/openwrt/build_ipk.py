#!/usr/bin/env python3
"""
Hikari /.CLASH — pembuat paket OpenWrt (.ipk) untuk opkg. Tanpa OpenWrt SDK: cukup Python 3 (jalan di Termux/PC/router).

    python3 packaging/openwrt/build_ipk.py                 # -> hasil/ipk/hikari-clash_<VERSION>-1_all.ipk
    python3 packaging/openwrt/build_ipk.py --out /tmp/ipk --revision 2

Paket berarsitektur `all` (kode Python murni), jadi satu file cocok untuk semua router OpenWrt yang memakai opkg
(24.10 ke bawah). Isi: kode di /usr/lib/hikari-clash/ dan perintah /usr/bin/hikari-clash. Yang TIDAK ikut: tests, docs,
icon, archive, netstat (binary per arsitektur), hc_test.py, hasil/, settings.json, template/template.yaml, __pycache__.
Formatnya meniru ipkg-build OpenWrt: tar.gz berisi ./debian-binary, ./data.tar.gz, ./control.tar.gz.
"""

import argparse
import glob
import gzip
import io
import os
import sys
import tarfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = "hikari-clash"
INSTALL_DIR = "/usr/lib/hikari-clash"
BIN_PATH = "/usr/bin/hikari-clash"
DEPENDS = "python3, python3-yaml"
SOURCE_URL = "https://github.com/nexterade/hikari-clash"

RUNTIME_PY = ("hikari_converter.py", "banner.py", "boxutil.py", "i18n.py", "bugtest.py", "httpcatch.py", "mrs_codec.py",
              "netstat_install.py", "nodeclean.py", "nodetest.py", "routetest.py", "sniffer.py", "sub2yaml.py", "sysinfo.py")
RUNTIME_FILES = ("emoji.json", "subscription.yaml", "VERSION", "CHANGELOG.md", "README.md")
CONFFILES = (INSTALL_DIR + "/emoji.json",)       # kalau diedit pengguna, opkg tidak menimpanya saat upgrade
SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIX = (".pyc", ".bak", ".orig", ".swp")

WRAPPER = """#!/bin/sh
# Hikari /.CLASH: jalankan dari folder paket (hasil/, settings.json, template/template.yaml dibuat di sana)
cd %s || exit 1
exec python3 hikari_converter.py "$@"
""" % INSTALL_DIR

POSTINST = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
echo "hikari-clash terpasang. Jalankan: hikari-clash"
echo "Opsional: opkg install python3-openssl ca-bundle   (fitur HTTPS: info IP, update sumber)"
echo "          opkg install libzstd zstd                 (konversi .mrs)"
exit 0
"""

PRERM = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
find %s -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null
exit 0
""" % INSTALL_DIR


def read_version(root=ROOT):
    with open(os.path.join(root, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def collect_files(root=ROOT):
    """Daftar (path relatif di INSTALL_DIR, path asli) yang masuk paket, terurut."""
    found = {}

    def add(rel, src):
        parts = rel.split("/")
        if any(p in SKIP_DIRS for p in parts) or rel.endswith(SKIP_SUFFIX) or rel == "template/template.yaml":
            return
        found[rel] = src

    for name in RUNTIME_PY + RUNTIME_FILES:
        src = os.path.join(root, name)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"file wajib tidak ada: {name}")
        add(name, src)
    for pattern in ("template/config_v*.yaml", "template/sniffer_only.yaml", "src/*.txt"):
        for src in glob.glob(os.path.join(root, pattern)):
            add(os.path.relpath(src, root).replace(os.sep, "/"), src)
    for dirpath, _, files in os.walk(os.path.join(root, "ruleset")):
        for fn in files:
            src = os.path.join(dirpath, fn)
            add(os.path.relpath(src, root).replace(os.sep, "/"), src)
    if not any(k.startswith("ruleset/") for k in found):
        raise FileNotFoundError("folder ruleset/ kosong atau tidak ada")
    if not any(k.startswith("template/config_v") for k in found):
        raise FileNotFoundError("template/config_v*.yaml tidak ada")
    return sorted(found.items())


def _info(name, mtime, mode, kind=tarfile.REGTYPE, size=0):
    ti = tarfile.TarInfo(name)
    ti.type, ti.mode, ti.size, ti.mtime = kind, mode, size, mtime
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = "root"
    return ti


def _tgz(add_members, mtime):
    """add_members(tar) -> bytes .tar.gz deterministik (mtime gzip = mtime)."""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=mtime, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tar:
            add_members(tar)
    return buf.getvalue()


def _add_bytes(tar, name, data, mode, mtime):
    tar.addfile(_info(name, mtime, mode, size=len(data)), io.BytesIO(data))


def build_data(files, mtime):
    """data.tar.gz: ./usr/lib/hikari-clash/... + ./usr/bin/hikari-clash. Return (bytes, total_size)."""
    entries = [(INSTALL_DIR.lstrip("/") + "/" + rel, src, 0o644) for rel, src in files]
    wrapper = WRAPPER.encode("utf-8")
    total = sum(os.path.getsize(src) for _, src, _ in entries) + len(wrapper)
    dirs = set()
    for arc in [e[0] for e in entries] + [BIN_PATH.lstrip("/")]:
        parts = arc.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))

    def members(tar):
        for d in sorted(dirs):
            tar.addfile(_info("./" + d + "/", mtime, 0o755, kind=tarfile.DIRTYPE))
        for arc, src, mode in entries:
            with open(src, "rb") as f:
                data = f.read()
            _add_bytes(tar, "./" + arc, data, mode, mtime)
        _add_bytes(tar, "./" + BIN_PATH.lstrip("/"), wrapper, 0o755, mtime)

    return _tgz(members, mtime), total


def build_control(version, revision, installed_kb, mtime):
    control = (
        f"Package: {PKG}\n"
        f"Version: {version}-{revision}\n"
        f"Depends: {DEPENDS}\n"
        f"Source: {SOURCE_URL}\n"
        f"SourceName: {PKG}\n"
        "Section: net\n"
        "Maintainer: nexterade\n"
        "Architecture: all\n"
        f"Installed-Size: {installed_kb}\n"
        "Description: HIKARI /.CLASH - converter link vless/vmess/trojan + generator config Mihomo\n"
        " untuk Nikki dan OpenClash (OpenWrt). Jalankan: hikari-clash\n"
    )

    def members(tar):
        _add_bytes(tar, "./control", control.encode("utf-8"), 0o644, mtime)
        _add_bytes(tar, "./postinst", POSTINST.encode("utf-8"), 0o755, mtime)
        _add_bytes(tar, "./prerm", PRERM.encode("utf-8"), 0o755, mtime)
        _add_bytes(tar, "./conffiles", ("\n".join(CONFFILES) + "\n").encode("utf-8"), 0o644, mtime)

    return _tgz(members, mtime), control


def build(out_dir=None, revision=1, root=ROOT, mtime=None):
    """Bangun .ipk. Return path file."""
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", time.time())) if mtime is None else int(mtime)
    version = read_version(root)
    files = collect_files(root)
    data, total = build_data(files, mtime)
    control_tgz, _ = build_control(version, revision, -(-total // 1024), mtime)
    out_dir = out_dir or os.path.join(root, "hasil", "ipk")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{PKG}_{version}-{revision}_all.ipk")

    def members(tar):
        _add_bytes(tar, "./debian-binary", b"2.0\n", 0o644, mtime)
        _add_bytes(tar, "./data.tar.gz", data, 0o644, mtime)
        _add_bytes(tar, "./control.tar.gz", control_tgz, 0o644, mtime)

    with open(path, "wb") as f:
        f.write(_tgz(members, mtime))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bangun paket .ipk hikari-clash untuk OpenWrt (opkg)")
    ap.add_argument("--out", help="folder keluaran (default: hasil/ipk)")
    ap.add_argument("--revision", type=int, default=1, help="nomor revisi paket (default 1)")
    args = ap.parse_args(argv)
    path = build(args.out, args.revision)
    print(f"OK: {path} ({os.path.getsize(path) / 1024 / 1024:.2f} MB)")
    print("Pasang di router:  scp -O <file> root@192.168.1.1:/tmp/ && ssh root@192.168.1.1 'opkg install /tmp/" + os.path.basename(path) + "'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
