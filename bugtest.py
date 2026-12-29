#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hikari /.CLASH — Bug Tester (tanpa UI; dipakai menu Convert).

Mengambil node (URI hasil paste / YAML tersimpan) + daftar kandidat SNI / Host / Address (server) / Port /
Path / ALPN / Fingerprint, membuat "varian" node (satu field diganti per varian), lalu menguji tiap varian
apakah masih bisa konek. Varian yang lolos dikeluarkan sebagai node Clash siap pakai.

Mode tes (bisa dipilih lebih dari satu; varian harus lolos SEMUA mode yang dipilih, dijalankan berurutan
dari yang termurah sehingga yang sudah gagal tidak ikut ke mode berikutnya):
  tcp     DNS -> TCP connect -> TLS handshake (dengan SNI varian) -> untuk node WebSocket juga HTTP Upgrade
          (Host + path varian; lolos hanya jika server menjawab 101). Cepat, tanpa core. Tidak membuktikan
          proxy tembus ke internet; node grpc/h2/reality hanya sampai TCP/TLS.
  mihomo  URL-test sungguhan lewat core Mihomo (memakai mesin sub2yaml.mihomo_delays).
  v2ray   URL-test sungguhan lewat core Xray / V2Ray (>=5): satu proses, satu inbound SOCKS per varian,
          lalu HTTP GET lewat SOCKS5.

Field "phantom" (PhantomNG / PhantomTLS): kandidat = domain bug. Tiap varian memakai SNI = bug murni dan
Host = domain server (diambil dari Host, lalu SNI, lalu Address node asli), sedangkan sertifikat tetap harus
cocok dengan domain server. Node yang SNI-nya sudah berbentuk 'phantom:<server>:<bug>[:rand|:auto]' (hasil paste
link PhantomNG) dinormalkan otomatis. Mode TCP/TLS dan V2Ray/Xray memverifikasi sertifikat terhadap domain
server (Xray: verifyPeerCertByName); mode Mihomo tidak bisa (hanya skip-cert-verify).

Modul ini tidak mengimpor hikari_converter (supaya tidak melingkar); penulisan YAML dipasok pemanggil.
"""

import base64
import copy
import ipaddress
import json
import os
import random
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

MODES = ("tcp", "mihomo", "v2ray")
MODE_LABEL = {"tcp": "TCP/TLS", "mihomo": "Mihomo", "v2ray": "V2Ray/Xray"}

FIELDS = ("sni", "host", "server", "port", "path", "alpn", "fp", "phantom")   # urutan tampil & urutan apply gabungan
FIELD_LABEL = {"sni": "SNI", "host": "Host", "server": "Address", "port": "Port",
               "path": "Path", "alpn": "ALPN", "fp": "Fingerprint", "phantom": "Phantom"}
FIELD_TAG = {"sni": "sni", "host": "host", "server": "addr", "port": "port",
             "path": "path", "alpn": "alpn", "fp": "fp", "phantom": "phantom"}
FIELD_FILE = {"sni": "custom-sni.yaml", "host": "custom-host.yaml", "server": "custom-address.yaml",
              "port": "custom-port.yaml", "path": "custom-path.yaml", "alpn": "custom-alpn.yaml",
              "fp": "custom-fp.yaml", "phantom": "custom-phantom.yaml", "combo": "custom-combined.yaml"}
FIELD_LABEL["lazy"] = "Lazy"                    # mode Lazy: kombinasi address+port+host+SNI otomatis (bukan field tunggal)
FIELD_FILE["lazy"] = "custom-lazy.yaml"
RESULT_KINDS = FIELDS + ("lazy", "combo")      # urutan tampil kelompok hasil (tanpa 'base')
FINGERPRINTS = ("chrome", "firefox", "safari", "ios", "android", "edge", "360", "qq", "random", "randomized")

DEFAULT_TEST_URL = "http://www.gstatic.com/generate_204"
UDP_ONLY_TYPES = {"hysteria", "hysteria2", "tuic", "wireguard"}

SAME, NA = "same", "na"          # alasan apply_variant gagal: nilai sama dengan asli / field tidak berlaku untuk node


# =====================================================================
#  Kandidat: parsing input pengguna
# =====================================================================
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOST_RE = re.compile(rf"^(?=.{{1,253}}$)(?:{_LABEL}\.)*{_LABEL}$")


def is_ip(host):
    try:
        ipaddress.ip_address(str(host).strip("[]"))
        return True
    except ValueError:
        return False


def clean_host(token):
    """Rapikan satu token jadi hostname / IP valid, atau None. Menerima 'https://a.b.com/x', 'A.B.COM:443', '[::1]'."""
    t = str(token).strip().strip("'\"")
    t = re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://", "", t)
    t = re.split(r"[/?#]", t, maxsplit=1)[0]
    if "@" in t:
        t = t.rsplit("@", 1)[1]
    if t.startswith("["):
        end = t.find("]")
        t = t[1:end] if end > 0 else t
    elif t.count(":") == 1:
        h, _, p = t.partition(":")
        if p.isdigit():
            t = h
    t = t.strip().rstrip(".").lower()
    if not t:
        return None
    if is_ip(t):
        return t
    if not _HOST_RE.match(t) or ("." not in t and t != "localhost"):    # satu kata tanpa titik = salah ketik, bukan domain
        return None
    return t


_PATH_RE = re.compile(r"^[A-Za-z0-9._~%!$&'()*+,;=:@/-]+$")


def clean_bug(token):
    """Token bug -> 'domain' atau 'domain/path' (path awalan, mis. 'www.line.me/en'), atau None kalau domain tidak valid.
    Scheme, port, query dan fragment dibuang; domain jadi huruf kecil, path dirapikan ('//' jadi '/', tanpa '/' di akhir)."""
    t = re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://", "", str(token).strip().strip("'\""))
    dom = clean_host(t)
    if not dom or is_ip(dom):
        return None
    _, sl, rest = t.partition("/")
    if not sl:
        return dom
    path = re.split(r"[?#]", rest, maxsplit=1)[0]
    path = re.sub(r"/+", "/", "/" + path).rstrip("/")
    if not path:
        return dom
    return dom + path if _PATH_RE.match(path) else None


def split_bug(bug):
    """'www.line.me/en' -> ('www.line.me', '/en'); 'instagram.com' -> ('instagram.com', '')."""
    dom, sl, path = str(bug).partition("/")
    return dom, (sl + path if sl else "")


def read_candidate_lines(lines, max_bytes=1_000_000):
    """Gabungkan baris input jadi satu teks. Baris '@path' dimuat dari file (UTF-8). Return (teks, [pesan_error])."""
    out, problems = [], []
    for ln in lines:
        s = ln.strip()
        if s.startswith("@") and len(s) > 1:
            p = os.path.expanduser(s[1:].strip().strip("'\""))
            if not os.path.isabs(p):
                p = os.path.join(SCRIPT_DIR, p) if not os.path.isfile(p) else p
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    out.append(f.read(max_bytes))
            except OSError as e:
                problems.append(f"{s}: {e.strerror or e}")
        else:
            out.append(ln)
    return "\n".join(out), problems


def parse_candidates(field, text):
    """Teks bebas -> (nilai_valid_unik_berurutan, [token_ditolak]). Komentar '# ...' diabaikan.
    host-like (sni/host/server/phantom): pisah spasi/koma/titik-koma. alpn/path: pisah spasi/baris saja (koma bagian dari nilai)."""
    text = re.sub(r"(?m)#.*$", "", text or "")
    if field in ("path", "alpn"):
        tokens = [t for t in re.split(r"[\s;]+", text) if t]
    else:
        tokens = [t for t in re.split(r"[\s,;]+", text) if t]
    good, bad, seen = [], [], set()
    for tok in tokens:
        val = None
        if field in ("sni", "host", "server"):
            val = clean_host(tok)
        elif field == "phantom":                # harus domain (SNI berisi IP tidak berguna)
            val = clean_host(tok)
            if val and is_ip(val):
                val = None
        elif field == "bug":                    # domain, boleh berpath ('www.line.me/en' -> metode ganti path di mode Lazy)
            val = clean_bug(tok)
        elif field == "ip":                     # IP edge CDN (mode Lazy)
            val = clean_host(tok)
            if val and not is_ip(val):
                val = None
        elif field == "port":
            val = int(tok) if tok.isdigit() and 1 <= int(tok) <= 65535 else None
        elif field == "path":
            val = tok if tok.startswith("/") or re.fullmatch(r"[A-Za-z0-9_.\-]+", tok) else None
        elif field == "alpn":
            parts = [p.strip() for p in tok.split(",") if p.strip()]
            val = parts if parts and all(re.fullmatch(r"[A-Za-z0-9./-]+", p) for p in parts) else None
        elif field == "fp":
            val = tok.lower() if tok.lower() in FINGERPRINTS else None
        key = json.dumps(val)
        if val is None:
            bad.append(tok)
        elif key not in seen:
            seen.add(key)
            good.append(val)
    return good, bad


# =====================================================================
#  Varian node
# =====================================================================
def _net(n):
    return str(n.get("network") or "tcp").lower()


def _is_tls(n):
    return bool(n.get("tls")) or str(n.get("type", "")).lower() == "trojan"


def _sni_key(n):
    return "sni" if str(n.get("type", "")).lower() == "trojan" else "servername"


def _get_sni(n):
    return str(n.get("servername") or n.get("sni") or "")


def _get_host(n):
    net = _net(n)
    if net == "ws":
        h = (n.get("ws-opts") or {}).get("headers") or {}
        return str(h.get("Host") or h.get("host") or "")
    if net == "h2":
        h = (n.get("h2-opts") or {}).get("host")
        return str(h[0] if isinstance(h, list) and h else (h or ""))
    if net == "http":
        h = ((n.get("http-opts") or {}).get("headers") or {}).get("Host")
        return str(h[0] if isinstance(h, list) and h else (h or ""))
    return ""


PATH_NETS = ("ws", "h2", "http")


def _get_path(n):
    net = _net(n)
    if net == "ws":
        return str((n.get("ws-opts") or {}).get("path") or "/")
    if net == "h2":
        return str((n.get("h2-opts") or {}).get("path") or "/")
    if net == "http":
        p = (n.get("http-opts") or {}).get("path")
        return str((p[0] if isinstance(p, list) and p else p) or "/")
    return ""


def _set_path(n, path):
    net = _net(n)
    if net == "ws":
        n.setdefault("ws-opts", {})["path"] = path
    elif net == "h2":
        n.setdefault("h2-opts", {})["path"] = path
    elif net == "http":
        n.setdefault("http-opts", {})["path"] = [path]
    else:
        return False
    return True


def prefix_path(prefix, base_path):
    """Awalan bug + path asli node: '/id' + '/vless' -> '/id/vless'; '/id' + '/' -> '/id'."""
    base = str(base_path or "/")
    if not base.startswith("/"):
        base = "/" + base
    return prefix.rstrip("/") + ("" if base == "/" else base)


def _set_host(n, host):
    net = _net(n)
    if net == "ws":
        hd = n.setdefault("ws-opts", {}).setdefault("headers", {})
        for k in [k for k in hd if str(k).lower() == "host"]:
            del hd[k]
        hd["Host"] = host
    elif net == "h2":
        n.setdefault("h2-opts", {})["host"] = [host]
    elif net == "http":
        n.setdefault("http-opts", {}).setdefault("headers", {})["Host"] = [host]
    else:
        return False
    return True


# ---------------------------------------------------------------------
#  Phantom (PhantomNG): SNI 'phantom:<domain_server>:<domain_bug>[:rand|:auto]'
#  Metadata disimpan di kunci '_phantom' pada node ({"server": domain_server, "mode": "rand"|"auto"|""}).
#  Kunci berawalan '_' selalu dibuang di keluaran (clean_node) sehingga tidak bocor ke YAML Clash.
# ---------------------------------------------------------------------
PHANTOM_PREFIX = "phantom:"
PHANTOM_MODES = ("rand", "auto")
DEFAULT_PHANTOM_MODE = "rand"
PH = "_phantom"


def parse_phantom_sni(sni):
    """'phantom:server.com:bug.com[:rand|:auto]' -> {"server", "bug", "mode"} atau None kalau bukan format Phantom valid."""
    s = str(sni or "").strip()
    if not s.lower().startswith(PHANTOM_PREFIX):
        return None
    parts = s[len(PHANTOM_PREFIX):].split(":")
    mode = ""
    if len(parts) == 3 and parts[2].strip().lower() in PHANTOM_MODES:
        mode = parts.pop().strip().lower()
    if len(parts) != 2:
        return None
    server, bug = clean_host(parts[0]), clean_host(parts[1])
    if not server or not bug or is_ip(server) or is_ip(bug):
        return None
    return {"server": server, "bug": bug, "mode": mode}


def build_phantom_sni(server, bug, mode=DEFAULT_PHANTOM_MODE):
    return f"{PHANTOM_PREFIX}{server}:{bug}" + (f":{mode}" if mode else "")


def clean_node(node, keep_meta=False):
    """Salinan node tanpa kunci internal ('_...'). keep_meta=True mempertahankan metadata Phantom ('_phantom')."""
    return {k: copy.deepcopy(v) for k, v in node.items() if not str(k).startswith("_") or (keep_meta and k == PH)}


def _phantom_server(q):
    """Domain server untuk Phantom: Host (ws/h2/http), lalu SNI, lalu Address — yang pertama berupa domain biasa."""
    for c in (_get_host(q), _get_sni(q), q.get("server")):
        c = str(c or "").strip().lower()
        if c and not is_ip(c) and not parse_phantom_sni(c) and clean_host(c):
            return c
    return ""


def normalize_phantom(node):
    """Node yang SNI-nya berformat 'phantom:<server>:<bug>[:mode]' (mis. hasil paste link PhantomNG) -> node setara:
    SNI = bug murni, Host = domain server (bila kosong / ikut berisi string phantom), skip-cert-verify true (untuk
    Mihomo), plus metadata '_phantom' supaya mode TCP/TLS & Xray tetap memverifikasi sertifikat terhadap domain server.
    Node lain dikembalikan apa adanya (salinan)."""
    q = clean_node(node, keep_meta=True)
    ph = parse_phantom_sni(_get_sni(q)) if _is_tls(q) else None
    if not ph:
        return q
    q.pop("servername", None)
    q.pop("sni", None)
    q[_sni_key(q)] = ph["bug"]
    if _net(q) in ("ws", "h2", "http"):
        cur = _get_host(q)
        if not cur or parse_phantom_sni(cur):
            _set_host(q, ph["server"])
    q["skip-cert-verify"] = True
    q[PH] = {"server": ph["server"], "mode": ph["mode"]}
    return q


def phantom_export_node(node):
    """Varian Phantom -> node untuk link PhantomNG: SNI 'phantom:<server>:<bug>[:mode]', verifikasi sertifikat aktif
    (tanpa allowInsecure). None kalau node bukan Phantom."""
    ph = node.get(PH)
    if not ph:
        return None
    q = clean_node(node)
    q[_sni_key(q)] = build_phantom_sni(ph["server"], _get_sni(q), ph.get("mode", ""))
    q["skip-cert-verify"] = False
    return q


def apply_variant(node, field, value):
    """Return (node_baru, None) atau (None, (SAME|NA, alasan)). Node asli tidak diubah.
    Mengganti Address: SNI & Host asli dikunci dulu (kalau belum ada) supaya tidak ikut berubah ke Address baru."""
    q = clean_node(node, keep_meta=True)
    tls = _is_tls(q)
    net = _net(q)
    if field == "server":
        old = str(q.get("server") or "")
        if str(value).lower() == old.lower():
            return None, (SAME, "sama dengan config asli")
        if old and not is_ip(old):
            if tls and not _get_sni(q):
                q[_sni_key(q)] = old
            if net in ("ws", "h2", "http") and not _get_host(q):
                _set_host(q, old)
        q["server"] = value
        if tls:
            q["skip-cert-verify"] = True        # sertifikat IP/CDN lain jarang cocok dengan SNI asli
    elif field == "sni":
        if not tls:
            return None, (NA, "node tanpa TLS")
        if str(value).lower() == _get_sni(q).lower():
            return None, (SAME, "sama dengan config asli")
        q[_sni_key(q)] = value
        q["skip-cert-verify"] = True            # SNI custom -> sertifikat tidak cocok
    elif field == "host":
        if net not in ("ws", "h2", "http"):
            return None, (NA, f"transport {net} tidak punya header Host")
        if str(value).lower() == _get_host(q).lower():
            return None, (SAME, "sama dengan config asli")
        _set_host(q, value)
    elif field == "port":
        if int(value) == int(q.get("port") or 0):
            return None, (SAME, "sama dengan config asli")
        q["port"] = int(value)
    elif field == "path":
        if net == "ws":
            o = q.setdefault("ws-opts", {})
            if o.get("path") == value:
                return None, (SAME, "sama dengan config asli")
            o["path"] = value
        elif net == "h2":
            q.setdefault("h2-opts", {})["path"] = value
        elif net == "http":
            q.setdefault("http-opts", {})["path"] = [value]
        elif net == "grpc":
            q.setdefault("grpc-opts", {})["grpc-service-name"] = str(value).lstrip("/")
        else:
            return None, (NA, f"transport {net} tidak punya path")
    elif field == "alpn":
        if not tls:
            return None, (NA, "node tanpa TLS")
        q["alpn"] = list(value)
    elif field == "fp":
        if not tls:
            return None, (NA, "node tanpa TLS")
        if str(q.get("client-fingerprint") or "").lower() == value:
            return None, (SAME, "sama dengan config asli")
        q["client-fingerprint"] = value
    elif field == "phantom":
        if not tls:
            return None, (NA, "node tanpa TLS")
        if q.get("reality-opts"):
            return None, (NA, "Reality tidak dipakai bersama Phantom")
        ph = q.get(PH) or {}
        srv = ph.get("server") or _phantom_server(q)
        if not srv:
            return None, (NA, "tidak ada domain server (Host/SNI/Address kosong atau berupa IP)")
        if str(value).lower() == _get_sni(q).lower() and ph.get("server") == srv:
            return None, (SAME, "sama dengan config asli")
        q[_sni_key(q)] = value                  # SNI = bug murni
        if net in ("ws", "h2", "http"):
            _set_host(q, srv)                   # Host = domain server
        q["skip-cert-verify"] = True            # Mihomo tidak bisa verifikasi per-nama; mode TCP/Xray memakai _phantom
        q[PH] = {"server": srv, "mode": ph.get("mode", DEFAULT_PHANTOM_MODE)}
    else:
        raise ValueError(f"field tidak dikenal: {field}")
    return q, None


def _fmt_val(v):
    return ",".join(v) if isinstance(v, (list, tuple)) else str(v)


def _variant(vid, bi, kind, fields, node, base_name, base_node):
    if kind == "base":
        name = base_name
    elif kind == "combo":
        name = f"{base_name} [combo]"
    elif kind == "lazy":
        name = f"{base_name} [{fields['lazy']['tag']}]"
    else:
        name = f"{base_name} [{FIELD_TAG[kind]}:{_fmt_val(fields[kind])}]"
    node = dict(node)
    node["name"] = name
    return {"id": vid, "base": bi, "base_name": base_name, "kind": kind, "fields": dict(fields),
            "node": node, "base_node": base_node, "res": {}, "ok": False, "ms": None, "reason": ""}


def describe_fields(v):
    if v["kind"] == "base":
        return "(config asli)"
    if v["kind"] == "lazy":
        lz = v["fields"]["lazy"]
        return (f"{lz['method']} {lz['addr']}:{lz['port']} host={lz['host'] or '-'} sni={lz['sni'] or '-'}"
                + (f" path={lz['path']}" if lz.get('path') else ""))
    return " ".join(f"{FIELD_TAG[k]}={_fmt_val(v['fields'][k])}" for k in FIELDS if k in v["fields"])


def build_variants(nodes, candidates, include_base=True):
    """nodes: list node Clash. candidates: {field: [nilai]}.
    Return (variants, skipped); skipped = [(index_node, nama, field, alasan)] untuk field yang tak berlaku."""
    variants, skipped, vid = [], [], 0
    for bi, node in enumerate(nodes):
        base_name = str(node.get("name") or f"node{bi + 1}")
        base = normalize_phantom(node)
        if include_base:
            variants.append(_variant(vid, bi, "base", {}, base, base_name, base)); vid += 1
        for field in FIELDS:
            for val in candidates.get(field) or []:
                q, why = apply_variant(base, field, val)
                if q is None:
                    if why[0] == NA:
                        skipped.append((bi, base_name, field, why[1]))
                        break
                    continue
                variants.append(_variant(vid, bi, field, {field: val}, q, base_name, base)); vid += 1
    return variants, skipped


def make_combos(variants, start_id=None):
    """Gabungan terbaik: per node, ambil varian lolos tercepat dari tiap field (min. 2 field) lalu terapkan semuanya
    sekaligus. Return list varian baru (belum dites)."""
    vid = (max((v["id"] for v in variants), default=-1) + 1) if start_id is None else start_id
    best = {}
    for v in variants:
        if v["ok"] and v["kind"] in FIELDS:
            cur = best.setdefault(v["base"], {}).get(v["kind"])
            if cur is None or (v["ms"] or 10 ** 9) < (cur["ms"] or 10 ** 9):
                best[v["base"]][v["kind"]] = v
    out = []
    for bi, per in sorted(best.items()):
        if "phantom" in per:                    # Phantom sudah menentukan SNI sendiri: jangan ditimpa SNI biasa
            per = {k: x for k, x in per.items() if k != "sni"}
        if len(per) < 2:
            continue
        any_v = next(iter(per.values()))
        node, fields = any_v["base_node"], {}
        order = [f for f in FIELDS if f in per and f != "phantom"]
        if "phantom" in per:                    # lebih dulu: domain server dibaca dari Host asli, sebelum Host kandidat dipasang
            order.insert(0, "phantom")
        for f in order:
            if f in per:
                node, why = apply_variant(node, f, per[f]["fields"][f])
                if node is None:
                    break
                fields[f] = per[f]["fields"][f]
        if node is None or len(fields) < 2:
            continue
        v = _variant(vid, bi, "combo", fields, node, any_v["base_name"], any_v["base_node"]); vid += 1
        out.append(v)
    return out


# =====================================================================
#  Mode Lazy: coba semua metode (address / port / host / SNI) dari bug yang diinput
# =====================================================================
# Simbol: S = domain server (dari Host, lalu SNI, lalu Address node), B = bug, IP = IP edge CDN,
#         W = <bug>.<server> (wildcard).  Tiap metode = (id, address, host, sni).
LAZY_METHODS = (
    ("bug-sni",      "S",  "S",  "B"),      # server asli, SNI = bug
    ("bug-addr",     "B",  "S",  "S"),      # address = bug (satu CDN dengan server), Host & SNI = server
    ("ip-edge",      "IP", "S",  "S"),      # address = IP edge CDN
    ("host-ip",      "S",  "IP", "IP"),     # Host & SNI = IP
    ("sni-ip",       "S",  "S",  "IP"),     # SNI = IP (praktis tanpa SNI)
    ("bug-addr-sni", "B",  "S",  "B"),
    ("ip-bug-sni",   "IP", "S",  "B"),
    ("wildcard",     "S",  "W",  "W"),
    ("wildcard-ip",  "IP", "W",  "W"),
    ("host-bug",     "S",  "B",  "S"),      # injeksi Host
    ("host-bug-sni", "S",  "B",  "B"),
)
# Port tanpa TLS: SNI tidak dipakai, jadi kombinasi (address, host) yang sama digabung dan diberi label sendiri.
LAZY_PLAIN_LABEL = {("S", "S"): "http-direct", ("B", "S"): "http-bug-addr", ("IP", "S"): "http-ip-edge",
                    ("S", "IP"): "http-host-ip", ("S", "W"): "http-wildcard", ("IP", "W"): "http-wildcard-ip",
                    ("S", "B"): "http-host-bug"}
# Bug berpath (mis. 'www.line.me/en'): metode yang memakai bug sebagai address/Host dicoba lagi dengan path = awalan bug + path node.
LAZY_PATH_METHODS = (
    # label,               Address, Host, SNI
    ("path-bug-addr",     "B", "S", "S"),
    ("path-bug-addr-sni", "B", "S", "B"),
    ("path-host-bug",     "S", "B", "S"),
    ("path-host-bug-sni", "S", "B", "B"),
)
LAZY_PATH_PLAIN_LABEL = {("B", "S"): "http-path-bug-addr", ("S", "B"): "http-path-host-bug"}
LAZY_ORDER = ([m[0] for m in LAZY_METHODS] + list(LAZY_PLAIN_LABEL.values()) + [m[0] for m in LAZY_PATH_METHODS]
              + list(LAZY_PATH_PLAIN_LABEL.values()))
# Mode Lazy: "full" = semua metode; "fast" = tanpa metode yang memakai IP edge sebagai pasangan bug/host/SNI
# (host-ip, sni-ip, ip-bug-sni, wildcard-ip + padanan http-). ip-bug-sni, wildcard-ip, dan http-wildcard-ip
# memasangkan SETIAP bug dengan SETIAP IP edge, sumber ribuan varian per node.
LAZY_FULL_ONLY = frozenset({"host-ip", "sni-ip", "ip-bug-sni", "wildcard-ip", "http-host-ip", "http-wildcard-ip"})
LAZY_MODE_LABEL = {"fast": "Fast (metode utama, tanpa pasangan bug × IP edge)", "full": "Full (semua metode)"}
LAZY_PLAIN_PORTS = (80, 8080, 8880, 2052, 2082, 2086, 2095)     # port HTTP; port lain dianggap TLS
DEFAULT_LAZY_PORTS = (443, 80)
LAZY_MAX_IPS = 2        # IP edge yang di-resolve otomatis dari domain server (di luar IP node & IP tambahan)
LAZY_TYPES = ("vless", "vmess", "trojan")
HOST_NETS = ("ws", "h2", "http")


def port_is_tls(port):
    return int(port) not in LAZY_PLAIN_PORTS


def lazy_pattern(label):
    """Teks pola metode untuk tampilan: 'addr=S host=S sni=B'."""
    for mid, a, h, s in LAZY_METHODS:
        if mid == label:
            return f"addr={a} host={h} sni={s}"
    for (a, h), lab in LAZY_PLAIN_LABEL.items():
        if lab == label:
            return f"addr={a} host={h} (tanpa TLS)"
    for mid, a, h, s in LAZY_PATH_METHODS:
        if mid == label:
            return f"addr={a} host={h} sni={s} path=bug+path"
    for (a, h), lab in LAZY_PATH_PLAIN_LABEL.items():
        if lab == label:
            return f"addr={a} host={h} path=bug+path (tanpa TLS)"
    return ""


def _resolve_all(host):
    """Semua IPv4 dari host (DNS operator kalau diset). Raise OSError kalau gagal."""
    host = str(host).strip("[]")
    if is_ip(host):
        return [host]
    if DNS_SERVERS:
        last = None
        for srv in list(DNS_SERVERS):
            try:
                return dns_query_a(host, srv)
            except (OSError, ValueError, struct.error, IndexError, UnicodeError) as e:
                last = f"{srv}: {getattr(e, 'strerror', None) or e}"
        raise OSError(f"DNS operator gagal ({last})")
    out = []
    for info in socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM):
        if info[4][0] not in out:
            out.append(info[4][0])
    return out


def lazy_edge_ips(base, server, extra=(), limit=LAZY_MAX_IPS):
    """IP edge untuk metode berbasis IP: Address node (kalau IP) + hasil resolve domain server + IP tambahan.
    Return (list_ip, catatan_error)."""
    ips, note = [], ""

    def add(ip):
        if ip and ip not in ips:
            ips.append(ip)

    if is_ip(str(base.get("server") or "")):
        add(str(base["server"]).strip("[]"))
    try:
        for ip in _resolve_all(server)[:limit]:
            add(ip)
    except (OSError, ValueError, UnicodeError) as e:
        note = f"resolve {server} gagal ({getattr(e, 'strerror', None) or e})"
    for ip in extra:
        add(ip)
    return ips, note


def _lazy_node(base, addr, port, host, sni, path_prefix=""):
    """Node varian untuk satu kombinasi. Return (node, None) atau (None, alasan)."""
    q = clean_node(base)
    t, net, tls = str(q.get("type", "")).lower(), _net(q), port_is_tls(port)
    if not tls:
        if t == "trojan":
            return None, "trojan selalu TLS"
        if net in ("grpc", "h2"):
            return None, f"{net} butuh TLS"
    q["server"], q["port"] = addr, int(port)
    for k in ("servername", "sni"):
        q.pop(k, None)
    if tls:
        if t != "trojan":
            q["tls"] = True
        q[_sni_key(q)] = sni
        q["skip-cert-verify"] = True            # sertifikat server hampir pasti tidak cocok dengan SNI/Address kombinasi
    else:
        q["tls"] = False
        for k in ("skip-cert-verify", "alpn", "client-fingerprint"):
            q.pop(k, None)
    if net in HOST_NETS:
        _set_host(q, host)
    if path_prefix:
        if net not in PATH_NETS:
            return None, f"transport {net} tidak punya path"
        _set_path(q, prefix_path(path_prefix, _get_path(q)))
    return q, None


def _lazy_sig(q):
    """Tanda tangan efektif node (field yang tidak dipakai transport/port itu tidak ikut) untuk membuang duplikat."""
    tls = _is_tls(q)
    return (str(q.get("server")), int(q.get("port") or 0), tls, _get_sni(q) if tls else "",
            _get_host(q) if _net(q) in HOST_NETS else "", _get_path(q) if _net(q) in PATH_NETS else "")


def build_lazy_variants(nodes, bugs, ports=None, extra_ips=(), opts=None, include_base=True):
    """Mode Lazy: untuk tiap node buat varian dari SEMUA metode (LAZY_METHODS x port x bug x IP edge).
    bugs: list domain bug; ports: default (443, 80); extra_ips: IP edge tambahan; opts['dns_servers'] dipakai untuk
    me-resolve IP edge. opts['lazy_mode'] = 'full' (default, semua metode) atau 'fast' (tanpa LAZY_FULL_ONLY).
    Return (variants, skipped) seperti build_variants (field 'lazy')."""
    set_dns_servers((opts or {}).get("dns_servers"))
    skip = LAZY_FULL_ONLY if (opts or {}).get("lazy_mode") == "fast" else frozenset()
    try:
        return _build_lazy(nodes, list(bugs or []), [int(p) for p in (ports or DEFAULT_LAZY_PORTS)],
                           list(extra_ips or []), include_base, skip)
    finally:
        set_dns_servers(None)


def _build_lazy(nodes, bugs, ports, extra_ips, include_base, skip=frozenset()):
    variants, skipped, vid = [], [], 0
    for bi, node in enumerate(nodes):
        base_name = str(node.get("name") or f"node{bi + 1}")
        base = normalize_phantom(node)
        if include_base:
            variants.append(_variant(vid, bi, "base", {}, base, base_name, base)); vid += 1
        t = str(base.get("type", "")).lower()
        if t not in LAZY_TYPES:
            skipped.append((bi, base_name, "lazy", f"tipe {t or '?'} tidak didukung (vless/vmess/trojan saja)")); continue
        if base.get("reality-opts"):
            skipped.append((bi, base_name, "lazy", "Reality tidak didukung mode Lazy")); continue
        server = _phantom_server(base)
        if not server:
            skipped.append((bi, base_name, "lazy", "tidak ada domain server (Host/SNI/Address kosong atau berupa IP)")); continue
        ips, note = lazy_edge_ips(base, server, extra_ips)
        if not ips:
            skipped.append((bi, base_name, "lazy", "metode berbasis IP edge dilewati — " + (note or "tidak ada IP edge")))
        net = _net(base)
        seen = {_lazy_sig(base)}
        domains = list(dict.fromkeys(split_bug(x)[0] for x in bugs))        # bug 'a.com/en' dan 'a.com' = domain yang sama
        path_bugs = [split_bug(x) for x in bugs if split_bug(x)[1]]
        if path_bugs and net not in PATH_NETS:
            skipped.append((bi, base_name, "lazy", f"metode ganti path dilewati — transport {net} tidak punya path (ws/h2/http saja)"))
            path_bugs = []
        plain_pairs = []
        for _mid, a, h, _s in LAZY_METHODS:
            if (a, h) not in plain_pairs:
                plain_pairs.append((a, h))

        def add(label, a, h, s_, port, b_, ip, prefix=""):
            tls = port_is_tls(port)
            sym = {"S": server, "B": b_, "IP": ip, "W": f"{b_}.{server}" if b_ else None}
            q, _why = _lazy_node(base, sym[a], port, sym[h], sym[s_] if s_ else None, prefix)
            if q is None:
                return
            sig = _lazy_sig(q)
            if sig in seen:
                return
            seen.add(sig)
            used = [a] + ([h] if net in HOST_NETS else []) + ([s_] if tls else [])
            tag = ":".join([label] + ([b_ + prefix] if b_ and ("B" in used or "W" in used) else [])
                           + ([ip] if ip and "IP" in used else []) + [str(port)])
            lz = {"method": label, "tag": tag, "addr": sig[0], "port": sig[1], "host": sig[4], "sni": sig[3],
                  "path": sig[5] if prefix else "", "bug": (b_ + prefix) if b_ else "", "ip": ip or "", "tls": tls}
            variants.append(_variant(len(variants), bi, "lazy", {"lazy": lz}, q, base_name, base))

        for port in ports:
            tls = port_is_tls(port)
            combos = ([(m[0], m[1], m[2], m[3]) for m in LAZY_METHODS] if tls
                      else [(LAZY_PLAIN_LABEL[p], p[0], p[1], None) for p in plain_pairs])
            for label, a, h, s_ in combos:
                if label in skip:
                    continue
                syms = [x for x in (a, h, s_) if x]
                if ("B" in syms or "W" in syms) and not domains:
                    continue
                if "IP" in syms and not ips:
                    continue
                for b_ in (domains if ("B" in syms or "W" in syms) else [None]):
                    for ip in (ips if "IP" in syms else [None]):
                        add(label, a, h, s_, port, b_, ip)
            if path_bugs:                       # bug berpath: awalan path bug dipasang di depan path node
                pcombos = (LAZY_PATH_METHODS if tls
                           else [(LAZY_PATH_PLAIN_LABEL[k], k[0], k[1], None) for k in LAZY_PATH_PLAIN_LABEL])
                for label, a, h, s_ in pcombos:
                    for dom, prefix in path_bugs:
                        add(label, a, h, s_, port, dom, None, prefix)
    return variants, skipped


def lazy_summary(variants):
    """Ringkasan per metode: [{'method','pattern','tested','ok','best'}] sesuai urutan LAZY_ORDER."""
    rows = {}
    for v in variants:
        if v["kind"] != "lazy":
            continue
        m = v["fields"]["lazy"]["method"]
        r = rows.setdefault(m, {"method": m, "pattern": lazy_pattern(m), "tested": 0, "ok": 0, "best": None})
        r["tested"] += 1
        if v["ok"]:
            r["ok"] += 1
            if v["ms"] and (r["best"] is None or v["ms"] < r["best"]):
                r["best"] = v["ms"]
    order = {m: i for i, m in enumerate(LAZY_ORDER)}
    return sorted(rows.values(), key=lambda r: order.get(r["method"], len(order)))


# =====================================================================
#  Mode TCP / TLS / WebSocket
# =====================================================================
def _ms(t0):
    return max(1, int(round((time.perf_counter() - t0) * 1000)))


def _tls_ctx(alpn=None):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    if alpn:
        try:
            ctx.set_alpn_protocols([str(a) for a in alpn])
        except (NotImplementedError, ssl.SSLError):
            pass
    return ctx


DNS_SERVERS = []        # IP DNS operator (opsional) untuk mode TCP/TLS; kosong = resolver sistem


def set_dns_servers(servers):
    DNS_SERVERS[:] = [str(x) for x in (servers or [])]


def _skip_dns_name(data, pos):
    while True:
        n = data[pos]
        if n == 0:
            return pos + 1
        if n & 0xC0 == 0xC0:
            return pos + 2
        pos += 1 + n


def build_dns_query(host, qid):
    labels = str(host).rstrip(".").encode("idna").split(b".")
    if any(not l or len(l) > 63 for l in labels):
        raise ValueError("nama host tidak valid")
    return (struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(l)]) + l for l in labels)
            + b"\x00" + struct.pack(">HH", 1, 1))


def parse_dns_a(data):
    """Jawaban DNS (UDP) -> list IPv4 dari record A. Raise OSError kalau rcode != 0 atau tidak ada record A."""
    if len(data) < 12:
        raise OSError("jawaban DNS terlalu pendek")
    _id, flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", data[:12])
    if flags & 0xF:
        raise OSError({3: "NXDOMAIN", 2: "SERVFAIL", 5: "REFUSED"}.get(flags & 0xF, f"rcode {flags & 0xF}"))
    pos = 12
    for _ in range(qd):
        pos = _skip_dns_name(data, pos) + 4
    ips = []
    for _ in range(an):
        pos = _skip_dns_name(data, pos)
        typ, _cls, _ttl, rdlen = struct.unpack(">HHIH", data[pos:pos + 10])
        pos += 10
        if typ == 1 and rdlen == 4:
            ips.append(socket.inet_ntoa(data[pos:pos + 4]))
        pos += rdlen
    if not ips:
        raise OSError("tidak ada record A")
    return ips


def dns_query_a(host, server, timeout=3.0, port=53):
    """Tanya satu server DNS lewat UDP (tanpa dnspython). Return list IPv4."""
    qid = random.randrange(0x10000)
    pkt = build_dns_query(host, qid)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.sendto(pkt, (server, port))
        while True:
            data, _ = s.recvfrom(4096)
            if len(data) >= 12 and struct.unpack(">H", data[:2])[0] == qid:
                return parse_dns_a(data)


CA_FILE = None          # bundel CA untuk verifikasi sertifikat varian Phantom; None = CA bawaan sistem / SSL_CERT_FILE


def _phantom_ctx(alpn=None):
    """Konteks TLS yang memverifikasi rantai sertifikat (nama dicek manual terhadap domain server, bukan terhadap SNI).
    None kalau tidak ada CA yang bisa dimuat (mis. Termux tanpa ca-certificates) -> pemanggil melewati verifikasi."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    try:
        if CA_FILE:
            ctx.load_verify_locations(CA_FILE)
        else:
            ctx.load_default_certs()
    except (OSError, ssl.SSLError):
        return None
    if not ctx.get_ca_certs():
        return None
    ctx.verify_mode = ssl.CERT_REQUIRED
    if alpn:
        try:
            ctx.set_alpn_protocols([str(a) for a in alpn])
        except (NotImplementedError, ssl.SSLError):
            pass
    return ctx


def cert_names(cert):
    """Nama DNS dari hasil getpeercert(): subjectAltName; kalau tidak ada, commonName."""
    names = [str(v).lower() for k, v in (cert or {}).get("subjectAltName", ()) if k == "DNS"]
    if not names:
        names = [str(v).lower() for rdn in (cert or {}).get("subject", ()) for k, v in rdn if k == "commonName"]
    return names


def cert_matches(cert, name):
    """True kalau sertifikat berlaku untuk `name` (wildcard '*.x.y' hanya menutup satu label di kirinya)."""
    name = str(name).lower().rstrip(".")
    for pat in cert_names(cert):
        pat = pat.rstrip(".")
        if pat == name:
            return True
        if pat.startswith("*.") and "." in name and name.split(".", 1)[1] == pat[2:] and name.split(".", 1)[0]:
            return True
    return False


def _resolve(host, port):
    host = str(host).strip("[]")
    if is_ip(host):
        return host
    if DNS_SERVERS:
        last = None
        for srv in list(DNS_SERVERS):
            try:
                return dns_query_a(host, srv)[0]
            except (OSError, ValueError, struct.error, IndexError, UnicodeError) as e:
                last = f"{srv}: {getattr(e, 'strerror', None) or e}"
        raise OSError(f"DNS operator gagal ({last})")
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    infos.sort(key=lambda i: i[0] != socket.AF_INET)
    return infos[0][4][0]


def _ws_params(node):
    o = node.get("ws-opts") or {}
    hd = o.get("headers") or {}
    host = hd.get("Host") or hd.get("host") or _get_sni(node) or str(node.get("server") or "")
    return str(host), str(o.get("path") or "/")


def _read_status_line(sock, limit=4096):
    buf = b""
    while b"\r\n" not in buf and len(buf) < limit:
        chunk = sock.recv(1024)
        if not chunk:
            break
        buf += chunk
    return buf.split(b"\r\n", 1)[0].decode("latin-1", "replace")


def tcp_probe(node, timeout=5.0, phantom_verify=True):
    """Tes satu node secara langsung. Return dict(ok True/False/None, ms, conn_ms, detail). Tidak melempar exception.
    ok=None = tidak bisa diuji di mode ini.
    Node Phantom ('_phantom'): sertifikat wajib valid DAN cocok dengan domain server (phantom_verify=False = lewati)."""
    res = {"ok": False, "ms": None, "conn_ms": None, "detail": ""}
    typ = str(node.get("type", "")).lower()
    if typ in UDP_ONLY_TYPES:
        res.update(ok=None, detail="node UDP — pakai mode Mihomo/V2Ray")
        return res
    host, port = str(node.get("server") or ""), node.get("port")
    try:
        port = int(port)
    except (TypeError, ValueError):
        res["detail"] = "port tidak valid"
        return res
    if not host:
        res["detail"] = "server kosong"
        return res
    t_all = time.perf_counter()
    try:
        ip = _resolve(host, port)
    except (socket.gaierror, OSError) as e:
        res["detail"] = f"DNS gagal ({getattr(e, 'strerror', None) or e})"
        return res
    sock = None
    try:
        t0 = time.perf_counter()
        try:
            sock = socket.create_connection((ip, port), timeout=timeout)
        except socket.timeout:
            res["detail"] = "TCP timeout"
            return res
        except ConnectionRefusedError:
            res["detail"] = "TCP ditolak (port tertutup)"
            return res
        except OSError as e:
            res["detail"] = f"TCP gagal ({e.strerror or e})"
            return res
        res["conn_ms"] = _ms(t0)
        stage = "TCP"
        net = _net(node)
        reality = bool(node.get("reality-opts"))
        ws = net == "ws" and typ in ("vless", "vmess", "trojan")
        cert_note = ""
        if _is_tls(node) and not reality:
            sni = _get_sni(node)
            alpn = ["http/1.1"] if ws else node.get("alpn")
            ph = node.get(PH) if phantom_verify else None
            ctx = _tls_ctx(alpn)
            if ph:
                vctx = _phantom_ctx(alpn)
                if vctx is None:
                    cert_note = " · sertifikat tidak diverifikasi (CA tidak tersedia)"
                else:
                    ctx = vctx
            sock.settimeout(timeout)
            try:
                sock = ctx.wrap_socket(sock, server_hostname=None if (not sni or is_ip(sni)) else sni)
            except socket.timeout:
                res["detail"] = "TLS timeout"
                return res
            except ssl.SSLCertVerificationError as e:
                res["detail"] = f"sertifikat tidak valid ({getattr(e, 'verify_message', None) or e.__class__.__name__})"
                return res
            except (ssl.SSLError, OSError) as e:
                res["detail"] = f"TLS gagal ({getattr(e, 'reason', None) or e.__class__.__name__})"
                return res
            stage = "TLS"
            if ph and ctx.verify_mode == ssl.CERT_REQUIRED:
                if not cert_matches(sock.getpeercert(), ph["server"]):
                    got = ", ".join(cert_names(sock.getpeercert())[:3]) or "tanpa nama"
                    res["detail"] = f"sertifikat tidak cocok dengan {ph['server']} (dapat: {got})"
                    return res
                cert_note = f" · cert ✓ {ph['server']}"
        if ws:
            whost, path = _ws_params(node)
            key = base64.b64encode(os.urandom(16)).decode()
            req = (f"GET {path} HTTP/1.1\r\nHost: {whost}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                   f"User-Agent: Mozilla/5.0\r\n\r\n")
            sock.settimeout(timeout)
            try:
                sock.sendall(req.encode("latin-1", "replace"))
                status = _read_status_line(sock)
            except socket.timeout:
                res["detail"] = "WS timeout (tidak ada jawaban)"
                return res
            except (ssl.SSLError, OSError) as e:
                res["detail"] = f"WS gagal ({e.__class__.__name__})"
                return res
            m = re.match(r"HTTP/\d(?:\.\d)?\s+(\d{3})", status)
            code = int(m.group(1)) if m else 0
            if code != 101:
                res["detail"] = f"WS ditolak (HTTP {code})" if code else "WS: jawaban bukan HTTP"
                return res
            stage = "WS 101"
        res["ok"] = True
        res["ms"] = _ms(t_all)
        if reality:
            res["detail"] = "TCP saja (reality tidak bisa dites di mode ini)"
        elif stage == "TLS" and net in ("grpc", "h2", "http"):
            res["detail"] = f"TLS OK (protokol {net} tidak dites)"
        else:
            res["detail"] = stage + " OK" + cert_note
        return res
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def tcp_unsupported(v):
    """Alasan varian tidak bisa dites di mode TCP (atau None)."""
    node = v["node"]
    if "fp" in v["fields"]:
        return "fingerprint (uTLS) tidak bisa dites di mode TCP"
    if node.get("reality-opts") and "sni" in v["fields"]:
        return "SNI reality hanya bisa dites lewat core"
    return None


def run_tcp(variants, timeout=5.0, workers=32, progress=None, phantom_verify=True):
    """Isi v['res']['tcp'] untuk tiap varian."""
    done = 0
    lock = threading.Lock()

    def job(v):
        why = tcp_unsupported(v)
        if why:
            return v, {"ok": None, "ms": None, "conn_ms": None, "detail": why}
        return v, tcp_probe(v["node"], timeout, phantom_verify)

    ex = ThreadPoolExecutor(max_workers=max(1, min(workers, len(variants) or 1)))
    futs = [ex.submit(job, v) for v in variants]
    try:
        for f in as_completed(futs):
            v, r = f.result()
            v["res"]["tcp"] = r
            with lock:
                done += 1
            if progress:
                progress("tcp", done, len(variants))
    except BaseException:                       # Ctrl+C: batalkan antrean; yang sudah selesai tetap dicatat
        ex.shutdown(wait=False, cancel_futures=True)
        for f in futs:
            if f.done() and not f.cancelled() and f.exception() is None:
                v, r = f.result()
                v["res"].setdefault("tcp", r)
        raise
    ex.shutdown()


def tcp_intercepted(variants):
    """True kalau hampir semua TCP connect <=3 ms: koneksi dijawab proxy/VPN lokal (Box/Nikki/TUN), hasil TCP tidak berarti."""
    ms = [v["res"]["tcp"]["conn_ms"] for v in variants if v["res"].get("tcp") and v["res"]["tcp"].get("conn_ms")]
    return len(ms) >= 4 and sum(1 for m in ms if m <= 3) / len(ms) > 0.5


# =====================================================================
#  Mode Mihomo
# =====================================================================
def _sub2yaml():
    import sub2yaml
    return sub2yaml


def find_mihomo():
    try:
        return _sub2yaml().find_core()
    except Exception:
        return None


def download_mihomo():
    return _sub2yaml().download_core()


def run_mihomo(variants, core, test_url=DEFAULT_TEST_URL, timeout_ms=5000, workers=16, progress=None,
               dns_servers=None):
    """Isi v['res']['mihomo']. Raise RuntimeError kalau core gagal total (bukan kalau node gagal)."""
    s2y = _sub2yaml()
    proxies = {v["id"]: clean_node(v["node"]) for v in variants}
    done = [0]

    def tick(_ok):
        done[0] += 1
        if progress:
            progress("mihomo", done[0], len(variants))

    sink = {}
    try:
        ok, fails, rejected = s2y.mihomo_delays(core, proxies, test_url, timeout_ms, workers, tick=tick,
                                                dns_servers=dns_servers, sink=sink)
    except KeyboardInterrupt:                   # hasil sementara: hanya varian yang sudah selesai dites
        ok, fails, rejected = sink.get("ok", {}), sink.get("fails", {}), sink.get("rejected", {})
        _apply_mihomo(variants, ok, fails, rejected, partial=True)
        raise
    _apply_mihomo(variants, ok, fails, rejected)


def _apply_mihomo(variants, ok, fails, rejected, partial=False):
    for v in variants:
        i = v["id"]
        if partial and i not in ok and i not in fails and i not in rejected:
            continue
        if i in ok:
            v["res"]["mihomo"] = {"ok": True, "ms": ok[i], "detail": f"URL-test {ok[i]}ms"}
        elif i in rejected:
            v["res"]["mihomo"] = {"ok": False, "ms": None, "detail": "ditolak mihomo: " + str(rejected[i])[:100]}
        else:
            kind, msg = fails.get(i, ("urltest", "gagal"))
            v["res"]["mihomo"] = {"ok": False, "ms": None, "detail": f"{kind}: {str(msg)[:100]}"}


# =====================================================================
#  Mode V2Ray / Xray
# =====================================================================
def v2ray_flavor(path):
    """'xray' | 'v2ray' | None (bukan core yang bisa dipakai). v2ray hanya >=5."""
    try:
        r = subprocess.run([path, "version"], capture_output=True, text=True, timeout=15)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        if not out:
            r = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=15)
            out = ((r.stdout or "") + (r.stderr or "")).strip()
    except Exception:
        return None
    first = out.splitlines()[0].lower() if out else ""
    if first.startswith("xray"):
        return "xray"
    m = re.match(r"v2ray\s+v?(\d+)", first)
    if m and int(m.group(1)) >= 5:
        return "v2ray"
    return None


def find_v2ray(extra=None):
    """Cari binary xray / v2ray: argumen, env HIKARI_XRAY / HIKARI_V2RAY, ./bin, ~/.hikari-clash/bin, PATH."""
    cands = [extra, os.environ.get("HIKARI_XRAY"), os.environ.get("HIKARI_V2RAY")]
    dirs = [os.path.join(SCRIPT_DIR, "bin"), os.path.join(os.path.expanduser("~"), ".hikari-clash", "bin"), SCRIPT_DIR]
    for name in ("xray", "v2ray"):
        cands += [os.path.join(d, name) for d in dirs] + [shutil.which(name)]
    seen = set()
    for c in cands:
        if c and c not in seen and os.path.isfile(c) and os.access(c, os.X_OK):
            seen.add(c)
            fl = v2ray_flavor(c)
            if fl:
                return c, fl
    return None, None


def _xray_stream(node):
    net, tls = _net(node), _is_tls(node)
    ss = {}
    if net == "ws" and (node.get("ws-opts") or {}).get("v2ray-http-upgrade"):
        o = node["ws-opts"]
        ss["network"] = "httpupgrade"
        hu = {"path": o.get("path") or "/"}
        host = (o.get("headers") or {}).get("Host")
        if host:
            hu["host"] = host
        ss["httpupgradeSettings"] = hu
    elif net == "ws":
        o = node.get("ws-opts") or {}
        ws = {"path": o.get("path") or "/"}
        if o.get("headers"):
            ws["headers"] = {str(k): str(v) for k, v in o["headers"].items()}
        ss["network"] = "ws"
        ss["wsSettings"] = ws
    elif net == "grpc":
        ss["network"] = "grpc"
        ss["grpcSettings"] = {"serviceName": (node.get("grpc-opts") or {}).get("grpc-service-name", "")}
    elif net == "h2":
        o = node.get("h2-opts") or {}
        h = {"path": o.get("path") or "/"}
        if o.get("host"):
            h["host"] = o["host"] if isinstance(o["host"], list) else [o["host"]]
        ss["network"] = "h2"
        ss["httpSettings"] = h
    elif net in ("tcp", "raw"):
        ss["network"] = "tcp"
    else:
        raise ValueError(f"transport '{net}' belum didukung mode V2Ray")
    if node.get("reality-opts"):
        ro = node["reality-opts"]
        ss["security"] = "reality"
        ss["realitySettings"] = {"serverName": _get_sni(node), "fingerprint": node.get("client-fingerprint") or "chrome",
                                 "publicKey": ro.get("public-key", ""), "shortId": ro.get("short-id", ""),
                                 "spiderX": ""}
    elif tls:
        if node.get(PH):                    # Phantom: SNI = bug, sertifikat diverifikasi terhadap domain server
            ts = {"serverName": _get_sni(node), "verifyPeerCertByName": node[PH]["server"]}
        else:
            ts = {"serverName": _get_sni(node), "allowInsecure": bool(node.get("skip-cert-verify"))}
        if node.get("alpn"):
            ts["alpn"] = list(node["alpn"])
        if node.get("client-fingerprint"):
            ts["fingerprint"] = node["client-fingerprint"]
        if not ts["serverName"]:
            del ts["serverName"]
        ss["security"] = "tls"
        ss["tlsSettings"] = ts
    return ss


def node_to_xray_outbound(node, tag):
    """Node Clash -> outbound Xray/V2Ray (dict). Raise ValueError untuk tipe/transport yang belum didukung."""
    typ = str(node.get("type", "")).lower()
    addr, port = str(node["server"]), int(node["port"])
    if typ == "vless":
        user = {"id": node["uuid"], "encryption": "none"}
        if node.get("flow"):
            user["flow"] = node["flow"]
        out = {"protocol": "vless", "settings": {"vnext": [{"address": addr, "port": port, "users": [user]}]}}
    elif typ == "vmess":
        user = {"id": node["uuid"], "alterId": int(node.get("alterId") or 0), "security": node.get("cipher") or "auto"}
        out = {"protocol": "vmess", "settings": {"vnext": [{"address": addr, "port": port, "users": [user]}]}}
    elif typ == "trojan":
        out = {"protocol": "trojan", "settings": {"servers": [{"address": addr, "port": port, "password": node["password"]}]}}
    elif typ in ("ss", "shadowsocks"):
        out = {"protocol": "shadowsocks", "settings": {"servers": [
            {"address": addr, "port": port, "method": node.get("cipher", ""), "password": node.get("password", "")}]}}
    else:
        raise ValueError(f"tipe '{typ}' belum didukung mode V2Ray")
    out["tag"] = tag
    if typ != "ss":
        out["streamSettings"] = _xray_stream(node)
    return out


def _free_ports(n):
    socks = []
    try:
        for _ in range(n):
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            socks.append(s)
        return [s.getsockname()[1] for s in socks]
    finally:
        for s in socks:
            s.close()


def build_xray_config(items, ports):
    """items: [(id, outbound_dict_tanpa_tag)] -> config Xray: satu inbound SOCKS (127.0.0.1) per outbound."""
    inbounds, outbounds, rules = [], [], []
    for (vid, ob), port in zip(items, ports):
        ob = dict(ob)
        ob["tag"] = f"out{vid}"
        inbounds.append({"tag": f"in{vid}", "listen": "127.0.0.1", "port": port, "protocol": "socks",
                         "settings": {"auth": "noauth", "udp": False}})
        outbounds.append(ob)
        rules.append({"type": "field", "inboundTag": [f"in{vid}"], "outboundTag": f"out{vid}"})
    return {"log": {"loglevel": "none"}, "inbounds": inbounds, "outbounds": outbounds,
            "routing": {"domainStrategy": "AsIs", "rules": rules}}


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("koneksi ditutup")
        buf += chunk
    return buf


def socks5_http_status(port, url, timeout=6.0):
    """GET `url` lewat SOCKS5 di 127.0.0.1:port. Return (status_http, ms). Raise OSError/ValueError kalau gagal."""
    u = urllib.parse.urlsplit(url)
    host = u.hostname or ""
    https = u.scheme == "https"
    dport = u.port or (443 if https else 80)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    t0 = time.perf_counter()
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if _recv_exact(s, 2) != b"\x05\x00":
            raise ValueError("SOCKS5 menolak handshake")
        hb = host.encode("idna")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + struct.pack(">H", dport))
        head = _recv_exact(s, 4)
        if head[1] != 0:
            raise ValueError(f"koneksi lewat node gagal (SOCKS5 kode {head[1]})")
        atyp = head[3]
        if atyp == 3:                                   # alamat bind berupa domain: 1 byte panjang + isi
            _recv_exact(s, _recv_exact(s, 1)[0] + 2)
        else:                                           # IPv4 (4) / IPv6 (16) + 2 byte port
            _recv_exact(s, (16 if atyp == 4 else 4) + 2)
        if https:
            s = _tls_ctx().wrap_socket(s, server_hostname=host)
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n".encode())
        m = re.match(r"HTTP/\d(?:\.\d)?\s+(\d{3})", _read_status_line(s))
        if not m:
            raise ValueError("jawaban bukan HTTP")
        return int(m.group(1)), _ms(t0)
    finally:
        try:
            s.close()
        except OSError:
            pass


def _status_ok(url, status):
    return status == 204 if urllib.parse.urlsplit(url).path.endswith("generate_204") else 200 <= status < 400


def _xray_cmds(core, flavor, cfg_path):
    if flavor == "xray":
        return [core, "run", "-test", "-c", cfg_path], [core, "run", "-c", cfg_path]
    return [core, "test", "-c", cfg_path], [core, "run", "-c", cfg_path]


def _xray_batch(core, flavor, items, test_url, timeout, workers, tick):
    """items: [(vid, outbound)] -> {vid: result}. Config ditolak -> dibelah dua sampai yang rusak ketemu."""
    if not items:
        return {}
    work = tempfile.mkdtemp(prefix="hikari_xray_")
    proc = log = None
    try:
        ports = _free_ports(len(items))
        cfg_path = os.path.join(work, "config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(build_xray_config(items, ports), f)
        test_cmd, run_cmd = _xray_cmds(core, flavor, cfg_path)
        r = subprocess.run(test_cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            msg = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
            msg = (msg[-1] if msg else f"kode {r.returncode}")[:120]
            if len(items) == 1:
                tick()
                return {items[0][0]: {"ok": False, "ms": None, "detail": "ditolak core: " + msg}}
            mid = len(items) // 2
            out = _xray_batch(core, flavor, items[:mid], test_url, timeout, workers, tick)
            out.update(_xray_batch(core, flavor, items[mid:], test_url, timeout, workers, tick))
            return out
        log = open(os.path.join(work, "core.log"), "wb")
        proc = subprocess.Popen(run_cmd, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.time() + 8
        while True:
            if proc.poll() is not None:
                log.flush()
                tail = open(os.path.join(work, "core.log"), "rb").read()[-200:].decode("utf-8", "replace").strip()
                raise RuntimeError(f"core berhenti sendiri: {tail or 'tanpa pesan'}")
            try:
                socket.create_connection(("127.0.0.1", ports[-1]), timeout=0.5).close()
                break
            except OSError:
                if time.time() > deadline:
                    raise RuntimeError("inbound SOCKS core tidak aktif dalam 8 detik")
                time.sleep(0.15)

        def probe(item_port):
            (vid, _), port = item_port
            try:
                status, ms = socks5_http_status(port, test_url, timeout)
            except (OSError, ValueError) as e:
                res = {"ok": False, "ms": None, "detail": "gagal: " + (str(e) or e.__class__.__name__)[:90]}
            else:
                res = ({"ok": True, "ms": ms, "detail": f"HTTP {status} {ms}ms"} if _status_ok(test_url, status)
                       else {"ok": False, "ms": None, "detail": f"HTTP {status} (bukan jawaban yang diharapkan)"})
            tick()
            return vid, res

        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(items)))) as ex:
            return dict(ex.map(probe, list(zip(items, ports))))
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        if log is not None:
            log.close()
        shutil.rmtree(work, ignore_errors=True)


def run_v2ray(variants, core, flavor, test_url=DEFAULT_TEST_URL, timeout=6.0, workers=16, batch=40, progress=None):
    """Isi v['res']['v2ray']. Raise RuntimeError kalau core gagal total."""
    done = [0]
    lock = threading.Lock()

    def tick():
        with lock:
            done[0] += 1
            n = done[0]
        if progress:
            progress("v2ray", n, len(variants))

    items = []
    for v in variants:
        try:
            items.append((v["id"], node_to_xray_outbound(v["node"], "x")))
        except (ValueError, KeyError) as e:
            v["res"]["v2ray"] = {"ok": False, "ms": None, "detail": f"tidak didukung: {e}"}
            tick()
    results = {}
    try:
        for i in range(0, len(items), batch):
            results.update(_xray_batch(core, flavor, items[i:i + batch], test_url, timeout, workers, tick))
    finally:                                    # Ctrl+C: batch yang sudah selesai tetap dicatat
        for v in variants:
            if v["id"] in results:
                v["res"]["v2ray"] = results[v["id"]]


# =====================================================================
#  Orkestrasi
# =====================================================================
def finalize(v, modes):
    """Hitung v['ok'] / v['ms'] / v['reason'] dari hasil per mode yang sudah jalan."""
    rs = [(m, v["res"][m]) for m in modes if m in v["res"]]
    v["ok"] = bool(rs) and all(r["ok"] is not False for _, r in rs) and any(r["ok"] is True for _, r in rs)
    v["ms"] = next((r["ms"] for _, r in reversed(rs) if r.get("ms")), None)
    bad = next(((m, r) for m, r in rs if r["ok"] is False), None)
    if bad:
        v["reason"] = f"{MODE_LABEL[bad[0]]}: {bad[1]['detail']}"
    elif not v["ok"]:
        v["reason"] = "; ".join(f"{MODE_LABEL[m]}: {r['detail']}" for m, r in rs) or "tidak dites"
    else:
        v["reason"] = ""


def _priority(variants):
    """Urutan uji: config asli dulu, lalu bergiliran antar node (varian ke-1 tiap node, ke-2, ...). Kalau uji dihentikan
    di tengah, hasil sementara tetap mewakili semua node dan metode termurah (urutan bawaan = metode paling murah dulu)."""
    seen, keyed = {}, []
    for pos, v in enumerate(variants):
        if v["kind"] == "base":
            keyed.append(((0, 0, v["base"], pos), v))
        else:
            r = seen.get(v["base"], 0)
            seen[v["base"]] = r + 1
            keyed.append(((1, r, v["base"], pos), v))
    return [v for _, v in sorted(keyed, key=lambda kv: kv[0])]


def is_complete(v, modes):
    """Varian selesai diuji: ada mode yang menggagalkannya, atau semua mode terpilih sudah punya hasil."""
    return any(v["res"].get(m, {}).get("ok") is False for m in modes) or all(m in v["res"] for m in modes)


def settle_interrupted(variants, modes):
    """Setelah uji dihentikan: hitung hasil, tandai varian yang belum selesai sebagai v['untested'] (bukan lolos, bukan gagal).
    Return jumlah varian yang belum selesai."""
    modes = [m for m in MODES if m in modes]
    n = 0
    for v in variants:
        finalize(v, modes)
        if not is_complete(v, modes):
            v["ok"], v["ms"], v["untested"], v["reason"] = False, None, True, "belum diuji (uji dihentikan)"
            n += 1
    return n


def test_variants(variants, modes, opts=None, progress=None):
    """Jalankan mode berurutan sesuai urutan MODES. Varian yang gagal di satu mode tidak ikut mode berikutnya.
    opts: timeout (detik), test_url, mihomo_core, v2ray_core, v2ray_flavor, workers.
    Raise RuntimeError kalau core yang dipilih gagal total / tidak tersedia."""
    opts = opts or {}
    modes = [m for m in MODES if m in modes]
    timeout = float(opts.get("timeout", 5.0))
    url = opts.get("test_url") or DEFAULT_TEST_URL
    alive = _priority(variants)
    set_dns_servers(opts.get("dns_servers"))
    try:
        return _test_variants(variants, modes, opts, progress, timeout, url, alive)
    except KeyboardInterrupt:                   # hasil sementara tetap valid; pemanggil memutuskan apa yang ditampilkan
        settle_interrupted(variants, modes)
        raise
    finally:
        set_dns_servers(None)


def _test_variants(variants, modes, opts, progress, timeout, url, alive):
    for m in modes:
        if not alive:
            break
        if m == "tcp":
            run_tcp(alive, timeout, opts.get("workers", 32), progress, opts.get("phantom_verify", True))
        elif m == "mihomo":
            if not opts.get("mihomo_core"):
                raise RuntimeError("core Mihomo tidak tersedia")
            extra = {"dns_servers": opts["dns_servers"]} if opts.get("dns_servers") else {}
            run_mihomo(alive, opts["mihomo_core"], url, int(timeout * 1000), opts.get("workers", 16), progress, **extra)
        elif m == "v2ray":
            if not opts.get("v2ray_core"):
                raise RuntimeError("core Xray/V2Ray tidak tersedia")
            run_v2ray(alive, opts["v2ray_core"], opts.get("v2ray_flavor") or "xray", url, timeout + 1,
                      opts.get("workers", 16), progress=progress)
        for v in alive:
            finalize(v, modes)
        alive = [v for v in alive if v["res"].get(m, {}).get("ok") is not False]
    for v in variants:
        finalize(v, modes)
    return variants


def passing(variants, include_base=False):
    out = [v for v in variants if v["ok"] and (include_base or v["kind"] != "base")]
    order = {k: i for i, k in enumerate(("base",) + RESULT_KINDS)}
    return sorted(out, key=lambda v: (v["base"], order[v["kind"]], v["ms"] or 10 ** 9, v["id"]))


def summarize(variants):
    """{'base': {idx: v}, 'fields': {kind: (tested, ok)}}"""
    base = {v["base"]: v for v in variants if v["kind"] == "base"}
    fields = {}
    for v in variants:
        if v["kind"] == "base":
            continue
        t, o = fields.get(v["kind"], (0, 0))
        fields[v["kind"]] = (t + 1, o + (1 if v["ok"] else 0))
    return {"base": base, "fields": fields}


# =====================================================================
#  Keluaran
# =====================================================================
def report_data(variants, modes, skipped=(), meta=None):
    """Data laporan Uji Bug sebagai dict (dasar laporan; keluaran ke file memakai report_markdown)."""
    meta = meta or {}
    rep = {"aplikasi": "HIKARI /.CLASH — Bug Test",
           "waktu": meta.get("when", time.strftime("%Y-%m-%d %H:%M:%S")),
           "mode": [MODE_LABEL[m] for m in MODES if m in modes]}
    if meta.get("test_url") and any(m in modes for m in ("mihomo", "v2ray")):
        rep["url_tes"] = meta["test_url"]
    if meta.get("interrupted"):
        rep["dihentikan"] = dict(meta["interrupted"])
    names = {}
    for v in variants:
        names.setdefault(v["base"], v["base_name"])
    tested = [v for v in variants if v["kind"] != "base"]
    rep["ringkasan"] = {"node": len(names), "varian_diuji": len(tested), "varian_lolos": sum(1 for v in tested if v["ok"])}
    notes = []
    if any(v["node"].get(PH) for v in variants):
        notes.append("Phantom: mode TCP/TLS dan V2Ray/Xray memverifikasi sertifikat terhadap domain server; "
                     "mode Mihomo tidak bisa (hanya skip-cert-verify), jadi lolos di Mihomo bukan bukti sertifikat cocok.")
    if notes:
        rep["catatan"] = notes
    nodes = []
    for bi in sorted(names):
        entry = {"nama": names[bi]}
        base = next((v for v in variants if v["base"] == bi and v["kind"] == "base"), None)
        if base:
            entry["config_asli"] = {"status": "OK" if base["ok"] else "GAGAL", "ms": base["ms"] or None,
                                    "alasan": "" if base["ok"] else base["reason"]}
        skip = [{"bagian": FIELD_LABEL[s[2]], "alasan": s[3]} for s in skipped if s[0] == bi]
        if skip:
            entry["dilewati"] = skip
        hasil = {}
        for kind in RESULT_KINDS:
            rows = [v for v in variants if v["base"] == bi and v["kind"] == kind]
            if not rows:
                continue
            rows.sort(key=lambda v: (not v["ok"], v["ms"] or 10 ** 9, v["id"]))
            hasil[FIELD_LABEL.get(kind, "Gabungan")] = {
                "lolos": sum(1 for v in rows if v["ok"]), "diuji": len(rows),
                "varian": [{"status": "lolos" if v["ok"] else "gagal", "detail": describe_fields(v),
                            "ms": v["ms"] if v["ok"] and v["ms"] else None,
                            "alasan": "" if v["ok"] else v["reason"]} for v in rows]}
        entry["hasil"] = hasil
        nodes.append(entry)
    rep["node"] = nodes
    sm = lazy_summary(variants)
    if sm:
        rep["ringkasan_lazy"] = {
            "keterangan": "S=domain server  B=bug  IP=IP edge  W=<bug>.<server>",
            "metode": [{"metode": r["method"], "pola": r["pattern"], "status": "lolos" if r["ok"] else "gagal",
                        "lolos": r["ok"], "diuji": r["tested"], "terbaik_ms": r["best"]} for r in sm]}
    return rep


# =====================================================================
#  Profil bug per operator (riwayat), rekomendasi, dan laporan Markdown
# =====================================================================
PROFILE_DIR_NAME = "bugprofile"


def profile_path(base_dir, operator):
    """hasil/bugprofile/<operator>.json"""
    return os.path.join(base_dir, PROFILE_DIR_NAME, f"{operator}.json")


# The history file the user reads holds only the values that passed (SNI, host, address, edge IP, ...).
# Per-variant statistics (used for recommendations and regressions) live next to it in <operator>.stats.json.
VALUE_GROUPS = ("sni", "host", "address", "ip_edge", "bug", "port", "path", "alpn", "fingerprint", "phantom")
_FIELD_GROUP = {"server": "address", "fp": "fingerprint"}
PROFILE_NOTE = ("Bug values that have passed on this operator (written by HIKARI /.CLASH), fastest first. "
                "You may edit or delete entries.")


def _stats_path(path):
    return os.path.splitext(path)[0] + ".stats.json"


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _clean_entries(data):
    entri = (data or {}).get("entri")
    return {k: e for k, e in entri.items() if isinstance(e, dict)} if isinstance(entri, dict) else {}


def _value_pairs(kind, nilai, lazy=None):
    """One variant -> set of (group, value). Lazy bugs are filed under the role(s) they actually played."""
    out = set()
    if kind == "lazy":
        lz = lazy or {}
        bug, ip = str(nilai.get("bug") or ""), str(nilai.get("ip") or "")
        if bug:
            domain = bug.split("/", 1)[0]
            roles = [group for group, key in (("sni", "sni"), ("host", "host"), ("address", "addr"))
                     if str(lz.get(key) or "") == domain or str(lz.get(key) or "").startswith(domain + ".")]
            out.update((group, bug) for group in (roles or ["bug"]))
        if ip:
            out.add(("ip_edge", ip))
        return out
    for field, val in nilai.items():
        for x in (val if isinstance(val, list) else [val]):
            if x not in (None, ""):
                out.add((_FIELD_GROUP.get(field, field), str(x)))
    return out


def _values_from_entries(entri):
    """Derive the value lists from per-variant statistics (old single-file format)."""
    rows = []
    for e in entri.values():
        if e.get("status") != "lolos":
            continue
        detail = str(e.get("detail") or "")
        lz = {}
        for key, pat in (("addr", r"^\S+ (\S+):\d+ "), ("host", r" host=(\S+)"), ("sni", r" sni=(\S+)")):
            m = re.search(pat, detail)
            lz[key] = m.group(1) if m else ""
        rows += [(e.get("ms") or 10 ** 9, g, x) for g, x in _value_pairs(e.get("kind"), e.get("nilai") or {}, lz)]
    values = {}
    for _ms_, group, x in sorted(rows):
        if x not in values.setdefault(group, []):
            values[group].append(x)
    return values


def load_profile(path, operator=""):
    """Profil bug operator. File hilang / rusak -> profil kosong (tidak pernah raise)."""
    empty = {"operator": operator, "diperbarui": "", "entri": {}}
    data = _read_json(path)
    if data is None:
        return empty
    empty["operator"] = data.get("operator") or operator
    empty["diperbarui"] = data.get("updated") or data.get("diperbarui") or ""
    if isinstance(data.get("entri"), dict):                 # old format: everything in one file
        empty["entri"] = _clean_entries(data)
        empty["values"] = _values_from_entries(empty["entri"])
        return empty
    empty["values"] = {g: [str(x) for x in data[g]] for g in VALUE_GROUPS if isinstance(data.get(g), list)}
    empty["entri"] = _clean_entries(_read_json(_stats_path(path)))
    return empty


def save_profile(path, profile):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = _read_json(path)
    if old and "entri" in old:                              # keep the old format once before converting it
        shutil.copyfile(path, path + ".bak")
    values = profile["values"] if "values" in profile else _values_from_entries(profile.get("entri", {}))
    view = {"operator": profile.get("operator", ""), "updated": profile.get("diperbarui", ""), "note": PROFILE_NOTE}
    view.update({g: values[g] for g in VALUE_GROUPS if values.get(g)})
    for target, data in ((_stats_path(path), {"entri": profile.get("entri", {})}), (path, view)):
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")


def variant_key(v):
    """Kunci stabil sebuah varian lintas pengujian: server asli + jenis + detail (bukan id/nama yang berubah-ubah)."""
    server = str((v.get("base_node") or {}).get("server") or "")
    return f"{server}|{v['kind']}|{describe_fields(v)}"


def _variant_values(v):
    if v["kind"] == "lazy":
        lz = v["fields"]["lazy"]
        return {"bug": lz.get("bug") or "", "ip": lz.get("ip") or "", "metode": lz.get("method") or ""}
    return {k: v["fields"][k] for k in FIELDS if k in v["fields"]}


def _hist_ratio(profile, v):
    e = (profile or {}).get("entri", {}).get(variant_key(v))
    return (e["lolos"] / e["uji"]) if e and e.get("uji") else 0.0


def profile_changes(profile, variants):
    """Bandingkan hasil sekarang dengan riwayat. {'regresi': [...], 'baru': [...]}.
    regresi = dulu lolos (status terakhir lolos), sekarang gagal. baru = lolos dan belum ada di riwayat."""
    entri = (profile or {}).get("entri", {})
    reg, new = [], []
    for v in variants:
        if v["kind"] == "base":
            continue
        e = entri.get(variant_key(v))
        row = {"node": v["base_name"], "detail": describe_fields(v), "jenis": FIELD_LABEL.get(v["kind"], "Gabungan")}
        if e and e.get("status") == "lolos" and not v["ok"]:
            reg.append(dict(row, terakhir_lolos=e.get("terakhir_lolos", ""), alasan=v["reason"]))
        elif v["ok"] and not e:
            new.append(dict(row, ms=v["ms"]))
    return {"regresi": reg, "baru": new, "ada_riwayat": bool(entri)}


def update_profile(profile, variants, when):
    """Perbarui riwayat in-place. Hanya varian yang pernah lolos yang disimpan (yang selalu gagal tidak menumpuk)."""
    entri = profile.setdefault("entri", {})
    values = profile.get("values")
    if values is None:
        values = _values_from_entries(entri)
    passed, tested = {}, set()
    for v in variants:
        if v["kind"] == "base":
            continue
        for pair in _value_pairs(v["kind"], _variant_values(v), v["fields"].get("lazy")):
            tested.add(pair)
            if v["ok"]:
                passed[pair] = min(passed.get(pair, 10 ** 9), v["ms"] or 10 ** 9)
    merged = {}
    for _ms_, group, x in sorted((ms, g, x) for (g, x), ms in passed.items()):
        merged.setdefault(group, []).append(x)
    for group, items in values.items():                 # untested values stay; tested-and-failed ones are dropped
        merged.setdefault(group, []).extend(x for x in items if (group, x) not in tested)
    profile["values"] = {g: x for g, x in merged.items() if x}
    for v in variants:
        if v["kind"] == "base":
            continue
        key = variant_key(v)
        e = entri.get(key)
        if e is None:
            if not v["ok"]:
                continue
            e = entri[key] = {"node": v["base_name"], "server": str((v.get("base_node") or {}).get("server") or ""),
                              "jenis": FIELD_LABEL.get(v["kind"], "Gabungan"), "kind": v["kind"],
                              "detail": describe_fields(v), "nilai": _variant_values(v),
                              "uji": 0, "lolos": 0, "pertama_lolos": when}
        e["uji"] += 1
        e["terakhir_uji"] = when
        e["status"] = "lolos" if v["ok"] else "gagal"
        if v["ok"]:
            e["lolos"] += 1
            e["terakhir_lolos"] = when
            e["ms"] = v["ms"]
    profile["diperbarui"] = when
    return profile


def profile_candidates(profile, field):
    """Token kandidat dari riwayat (hanya yang status terakhirnya lolos), tercepat dulu.
    field: 'bug' / 'ip' (mode Lazy) atau nama field Uji Bug (sni, host, server, port, path, alpn, fp, phantom)."""
    values = (profile or {}).get("values")
    if values is None:
        values = _values_from_entries((profile or {}).get("entri", {}))
    if field == "bug":
        groups = ("sni", "host", "address", "bug")
    elif field == "ip":
        groups = ("ip_edge",)
    else:
        groups = (_FIELD_GROUP.get(field, field),)
    return list(dict.fromkeys(x for g in groups for x in values.get(g, [])))


def recommend(variants, profile=None):
    """Satu varian terbaik per node asli: yang paling stabil di riwayat dulu, lalu paling cepat.
    Return [{'base', 'variant', 'riwayat'}] urut index node."""
    best = {}
    for v in passing(variants):
        score = (-round(_hist_ratio(profile, v), 3), v["ms"] or 10 ** 9, v["id"])
        if v["base"] not in best or score < best[v["base"]][0]:
            best[v["base"]] = (score, v)
    out = []
    for bi in sorted(best):
        v = best[bi][1]
        e = (profile or {}).get("entri", {}).get(variant_key(v))
        out.append({"base": bi, "variant": v,
                    "riwayat": f"{e['lolos']}/{e['uji']} uji lolos" if e and e.get("uji") else "baru"})
    return out


def _md(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(_md(c) for c in r) + " |" for r in rows]
    return out


MD_ROW_LIMIT = 40


def passing_bugs(variants):
    """Bug/IP edge/nilai field yang lolos, per node asli (nama lengkap, tidak dipotong).
    Return [{'base', 'name', 'bugs': [{'bug','methods','ports','n','best'}], 'ips': [{'ip',...}],
             'fields': [{'kind','text','best'}]}] urut index node; node tanpa yang lolos tidak disertakan."""
    names = {}
    for v in variants:
        names.setdefault(v["base"], v["base_name"])
    out = []
    for bi in sorted(names):
        bugs, ips, flds = {}, {}, []
        for v in variants:
            if v["base"] != bi or v["kind"] == "base" or not v["ok"]:
                continue
            if v["kind"] == "lazy":
                lz = v["fields"]["lazy"]
                for key, bucket, name in ((lz.get("bug"), bugs, "bug"), (lz.get("ip"), ips, "ip")):
                    if not key:
                        continue
                    e = bucket.setdefault(key, {name: key, "methods": [], "ports": [], "n": 0, "best": None})
                    if lz["method"] not in e["methods"]:
                        e["methods"].append(lz["method"])
                    if lz["port"] not in e["ports"]:
                        e["ports"].append(lz["port"])
                    e["n"] += 1
                    if v["ms"] and (e["best"] is None or v["ms"] < e["best"]):
                        e["best"] = v["ms"]
            else:
                flds.append({"kind": v["kind"], "text": describe_fields(v), "best": v["ms"]})
        b_list = sorted(bugs.values(), key=lambda e: (e["best"] or 10 ** 9, e["bug"]))
        i_list = sorted(ips.values(), key=lambda e: (e["best"] or 10 ** 9, e["ip"]))
        flds.sort(key=lambda e: (e["best"] or 10 ** 9, e["text"]))
        if b_list or i_list or flds:
            out.append({"base": bi, "name": names[bi], "bugs": b_list, "ips": i_list, "fields": flds})
    return out


def passing_bugs_lines(variants):
    """passing_bugs() sebagai baris tampil [(jenis, teks)]; jenis: node | item | detail | head. Tanpa pemotongan."""
    def det(e):
        parts = [", ".join(e["methods"]), "port " + ", ".join(map(str, e["ports"])), f"{e['n']} varian"]
        if e["best"]:
            parts.append(f"tercepat {e['best']}ms")
        return " · ".join(parts)

    lines = []
    for g in passing_bugs(variants):
        lines.append(("node", g["name"]))
        for e in g["bugs"]:
            lines += [("item", e["bug"]), ("detail", det(e))]
        if g["ips"]:
            lines.append(("head", "IP edge yang lolos"))
            for e in g["ips"]:
                lines += [("item", e["ip"]), ("detail", det(e))]
        if g["fields"]:
            lines.append(("head", "Nilai field yang lolos"))
            for e in g["fields"]:
                lines.append(("item", e["text"] + (f"  {e['best']}ms" if e["best"] else "")))
    return lines


def passing_bugs_text(variants):
    """Teks polos daftar bug lolos (dipakai laporan; isinya sama dengan tampilan terminal)."""
    pre = {"node": "  ", "item": "    ✓ ", "detail": "        ", "head": "    "}
    return [pre[k] + t for k, t in passing_bugs_lines(variants)]


def result_text(variants, limit=12, lazy_limit=5):
    """Hasil uji sebagai teks polos, sama dengan tampilan terminal (tanpa warna): per node config asli, jumlah lolos
    per field, varian tercepat, dan tabel per metode untuk Lazy."""
    names = {}
    for v in variants:
        names.setdefault(v["base"], v["base_name"])
    out = []

    def ms(v):
        return f"{v['ms']}ms" if v["ms"] else ""

    for bi in sorted(names):
        base = next((v for v in variants if v["base"] == bi and v["kind"] == "base"), None)
        out.append(f"  {names[bi]}")
        if base:
            if base["ok"]:
                out.append(f"    config asli : ✓ OK {ms(base)}".rstrip())
            else:
                out.append(f"    config asli : ✗ gagal {base['reason']}")
        for kind in RESULT_KINDS:
            rows = [v for v in variants if v["base"] == bi and v["kind"] == kind]
            if not rows:
                continue
            good = sorted((v for v in rows if v["ok"]), key=lambda v: (v["ms"] or 10 ** 9, v["id"]))
            label = FIELD_LABEL.get(kind, "Gabungan")
            out.append(f"    {label:<11} : {len(good)}/{len(rows)} lolos")
            if kind == "lazy":
                for v in good[:lazy_limit]:
                    lz = v["fields"]["lazy"]
                    out.append(f"      ✓ {lz['method']} · port {lz['port']} {ms(v)}".rstrip())
                    out.append(f"        address {lz['addr']}")
                    out.append(f"        host    {lz['host'] or '-'}")
                    out.append(f"        sni     {lz['sni'] or '-'}")
                    if lz.get("path"):
                        out.append(f"        path    {lz['path']}")
                if len(good) > lazy_limit:
                    out.append(f"      ... +{len(good) - lazy_limit} lainnya (lihat bug-ok.yaml)")
                out.append("      per metode (S=server B=bug IP=IP edge W=bug.server):")
                for r in lazy_summary(rows):
                    out.append(f"      {'✓' if r['ok'] else '✗'} {r['method']:<18} {r['ok']}/{r['tested']}")
                continue
            for v in good[:limit]:
                out.append(f"      ✓ {describe_fields(v):<34} {ms(v):>7}".rstrip())
            if len(good) > limit:
                out.append(f"      ... +{len(good) - limit} lainnya (lihat bug-ok.yaml)")
    n_ok = len(passing(variants))
    n_tested = sum(1 for v in variants if v["kind"] != "base")
    pb = passing_bugs_text(variants)
    if pb:
        out += ["", "  Bug yang lolos:"] + pb
    out += ["", f"  {n_ok} varian lolos dari {n_tested} diuji"]
    if any(v["kind"] == "base" and not v["ok"] for v in variants) and n_ok == 0:
        out.append("  Config asli juga gagal — server/UUID mungkin mati atau jaringan ini memblokirnya; varian ikut gagal karena itu.")
    return "\n".join(out)


def report_markdown(variants, modes, skipped=(), meta=None, recs=None, changes=None, operator=None):
    """Laporan Uji Bug dalam Markdown: tabel ringkasan, rekomendasi, perubahan dari riwayat, rincian per node."""
    meta = meta or {}
    L = ["# HIKARI /.CLASH — Laporan Uji Bug", ""]
    L.append(f"- **Waktu:** {meta.get('when', time.strftime('%Y-%m-%d %H:%M:%S'))}")
    if operator:
        L.append(f"- **Operator:** {operator}")
    L.append(f"- **Mode:** {' + '.join(MODE_LABEL[m] for m in MODES if m in modes)}")
    if meta.get("test_url") and any(m in modes for m in ("mihomo", "v2ray")):
        L.append(f"- **URL tes:** {meta['test_url']}")
    if meta.get("lazy_mode"):
        L.append(f"- **Mode Lazy:** {LAZY_MODE_LABEL.get(meta['lazy_mode'], meta['lazy_mode'])}")
    if meta.get("interrupted"):
        it = meta["interrupted"]
        L.append(f"- **Uji dihentikan (hasil sementara):** {it.get('done', 0)} dari {it.get('total', 0)} varian sempat diuji; "
                 f"{it.get('total', 0) - it.get('done', 0)} lainnya belum diuji dan tidak ada di laporan ini")
    names = {}
    for v in variants:
        names.setdefault(v["base"], v["base_name"])
    tested = [v for v in variants if v["kind"] != "base"]
    n_ok = sum(1 for v in tested if v["ok"])
    L += [f"- **Hasil:** {n_ok} dari {len(tested)} varian lolos ({len(names)} node)", ""]

    L += ["## Hasil Uji", "", "Sama dengan tampilan di terminal.", "", "```text", result_text(variants), "```", ""]

    L += ["## Ringkasan per node", ""]
    rows = []
    for bi in sorted(names):
        base = next((v for v in variants if v["base"] == bi and v["kind"] == "base"), None)
        mine = [v for v in tested if v["base"] == bi]
        good = [v for v in mine if v["ok"]]
        if not base:
            asli = "—"
        elif base["ok"]:
            asli = "✅ OK" + (" %s ms" % base["ms"] if base["ms"] else "")
        else:
            asli = "❌ gagal"
        fastest = min((v["ms"] for v in good if v["ms"]), default=None)
        rows.append([names[bi], asli, f"{len(good)}/{len(mine)}", f"{fastest} ms" if fastest else "—"])
    L += _table(["Node", "Config asli", "Varian lolos", "Tercepat"], rows) + [""]

    if recs:
        L += ["## ⭐ Rekomendasi", "",
              "Satu varian terbaik per node: yang paling stabil di riwayat operator ini, lalu yang paling cepat. "
              "Semuanya ada di `bug-best.yaml`.", ""]
        L += _table(["Node", "Varian", "Latensi", "Riwayat"],
                    [[names[r["base"]], describe_fields(r["variant"]),
                      f"{r['variant']['ms']} ms" if r["variant"]["ms"] else "—", r["riwayat"]] for r in recs]) + [""]
    elif n_ok == 0:
        L += ["## ⭐ Rekomendasi", "", "Belum ada varian yang lolos.", ""]

    reg = (changes or {}).get("regresi") or []
    if reg:
        L += ["## ⚠️ Dulu lolos, sekarang gagal", ""]
        if any(v["kind"] == "base" and not v["ok"] for v in variants):
            L += ["> Config asli juga gagal pada uji ini: server/UUID mungkin mati atau jaringan sedang memblokirnya, "
                  "jadi sebagian kegagalan di bawah bisa bukan salah bug-nya.", ""]
        L += _table(["Node", "Varian", "Terakhir lolos", "Alasan gagal"],
                    [[r["node"], r["detail"], r["terakhir_lolos"], r["alasan"]] for r in reg[:MD_ROW_LIMIT]])
        if len(reg) > MD_ROW_LIMIT:
            L.append(f"\n_… dan {len(reg) - MD_ROW_LIMIT} lainnya (lihat profil bug)._")
        L.append("")
    new = (changes or {}).get("baru") or []
    if new and (changes or {}).get("ada_riwayat"):
        L += [f"## ✨ Baru lolos ({len(new)})", "",
              "Belum ada di riwayat operator ini sebelumnya.", ""]
        L += _table(["Node", "Varian", "Latensi"],
                    [[r["node"], r["detail"], f"{r['ms']} ms" if r["ms"] else "—"] for r in new[:MD_ROW_LIMIT]])
        if len(new) > MD_ROW_LIMIT:
            L.append(f"\n_… dan {len(new) - MD_ROW_LIMIT} lainnya._")
        L.append("")

    sm = lazy_summary(variants)
    if sm:
        L += ["## Ringkasan metode Lazy", "", "`S`=domain server · `B`=bug · `IP`=IP edge · `W`=`<bug>.<server>`", ""]
        L += _table(["Metode", "Pola", "Lolos/Diuji", "Terbaik"],
                    [[r["method"], r["pattern"], f"{r['ok']}/{r['tested']}",
                      f"{r['best']} ms" if r["best"] else "—"] for r in sm]) + [""]

    L += ["## Rincian lengkap per node", "",
          "Tabel lengkap (sampai %d varian lolos per kelompok) dan alasan gagal terbanyak." % MD_ROW_LIMIT, ""]
    for bi in sorted(names):
        L += [f"### {names[bi]}", ""]
        base = next((v for v in variants if v["base"] == bi and v["kind"] == "base"), None)
        if base:
            if base["ok"]:
                L.append("- **Config asli:** ✅ OK" + (" (%s ms)" % base["ms"] if base["ms"] else ""))
            else:
                L.append("- **Config asli:** ❌ gagal — " + str(base["reason"]))
        for s in skipped:
            if s[0] == bi:
                L.append(f"- **Dilewati ({FIELD_LABEL[s[2]]}):** {s[3]}")
        L.append("")
        for kind in RESULT_KINDS:
            rows_k = [v for v in variants if v["base"] == bi and v["kind"] == kind]
            if not rows_k:
                continue
            good = sorted((v for v in rows_k if v["ok"]), key=lambda v: (v["ms"] or 10 ** 9, v["id"]))
            bad = [v for v in rows_k if not v["ok"]]
            L += [f"#### {FIELD_LABEL.get(kind, 'Gabungan')} — {len(good)}/{len(rows_k)} lolos", ""]
            if good:
                L += _table(["Varian", "Latensi"],
                            [[describe_fields(v), f"{v['ms']} ms" if v["ms"] else "—"] for v in good[:MD_ROW_LIMIT]])
                if len(good) > MD_ROW_LIMIT:
                    L.append(f"\n_… dan {len(good) - MD_ROW_LIMIT} lolos lainnya (lihat `bug-ok.yaml`)._")
                L.append("")
            if bad:
                reasons = {}
                for v in bad:
                    reasons[v["reason"] or "tidak dites"] = reasons.get(v["reason"] or "tidak dites", 0) + 1
                top = sorted(reasons.items(), key=lambda kv: -kv[1])[:6]
                L.append(f"Gagal ({len(bad)}), alasan terbanyak:")
                L += [f"- {n}× {r}" for r, n in top]
                L.append("")
    if any(v["node"].get(PH) for v in variants):
        L += ["## Catatan", "",
              "- **Phantom:** mode TCP/TLS dan V2Ray/Xray memverifikasi sertifikat terhadap domain server; mode Mihomo tidak "
              "bisa (hanya skip-cert-verify), jadi lolos di Mihomo bukan bukti sertifikat cocok.", ""]
    L += ["---", "_Lolos TCP/TLS bukan bukti internet tembus; konfirmasi pemenang di Mihomo._", ""]
    return "\n".join(L)


def write_outputs(variants, modes, out_dir, dump, skipped=(), meta=None, recs=None, changes=None, operator=None):
    """Tulis hasil ke out_dir: custom-<field>.yaml (hanya yang punya varian lolos), bug-ok.yaml (semua yang lolos),
    bug-best.yaml (satu terbaik per node, bila `recs` diberikan) dan report.md. dump(list_node) -> teks YAML.
    Return [(nama_file, jumlah_node)] dengan report.md paling akhir."""
    os.makedirs(out_dir, exist_ok=True)
    written = []

    def put(fn, nodes):
        with open(os.path.join(out_dir, fn), "w", encoding="utf-8") as f:
            f.write(dump(nodes))
        written.append((fn, len(nodes)))

    ok = passing(variants)
    for kind in RESULT_KINDS:
        nodes = [clean_node(v["node"]) for v in ok if v["kind"] == kind]
        if nodes:
            put(FIELD_FILE[kind], nodes)
    if ok:
        put("bug-ok.yaml", [clean_node(v["node"]) for v in ok])
    if recs:
        put("bug-best.yaml", [clean_node(r["variant"]["node"]) for r in recs])
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(report_markdown(variants, modes, skipped, meta, recs, changes, operator))
    written.append(("report.md", 0))
    return written
