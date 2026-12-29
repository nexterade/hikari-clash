#!/usr/bin/env python3
"""
Hikari /.CLASH — pembersih node (logika murni, tanpa UI; dipakai menu Miscellaneous > Bersih-bersih Node).

Aturan:
  1. Duplikat (semua field sama kecuali nama) dibuang; yang pertama (active > trial > dead) dipertahankan.
  2. Node yang gagal diuji TIDAK langsung dibuang. Kegagalan dihitung per node; setelah `threshold` kegagalan
     (masing-masing berjarak minimal `min_gap` detik, supaya uji beruntun tidak mempercepat) node dipindah ke
     dead.yaml (karantina). Node karantina yang lolos lagi dikembalikan ke file asalnya.
  3. Opsional `keep_top`: dari node yang lolos, hanya N tercepat yang tetap di active/trial; sisanya masuk karantina
     dengan alasan "trim" (tidak dikembalikan otomatis).
  4. Node yang dilewati tester (UDP: hysteria/tuic/wireguard) tidak dianggap mati dan tidak disentuh.

The menu tests nodes with a real Mihomo URL-test; DNS -> TCP -> TLS is only a fallback without a core and cannot
detect an expired account. Results are only valid for the operator/network the test ran on.
"""

import json
import os
import shutil
import time

DEAD_FILE = "dead.yaml"
ACTIVE_FILE = "active.yaml"
TRIAL_FILE = "trial.yaml"
DEFAULT_THRESHOLD = 3
MIN_GAP = 1800            # detik antar kegagalan yang dihitung
SKIPPED_PREFIX = "dilewati"


def node_key(node):
    """Identitas node: semua field kecuali nama (nama boleh berubah, mis. emoji)."""
    return json.dumps({k: v for k, v in node.items() if k != "name"}, sort_keys=True, default=str, ensure_ascii=False)


def state_path(base_dir, operator):
    return os.path.join(base_dir, "nodeclean", f"{operator}.json")


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"nodes": {}}
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), dict):
        return {"nodes": {}}
    return data


def save_state(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1, sort_keys=True)


def dedupe(entries):
    """entries: list[{'node','src'}] berurutan prioritas. Return (kept, duplicates)."""
    seen, kept, dups = set(), [], []
    for e in entries:
        k = node_key(e["node"])
        if k in seen:
            dups.append(e)
        else:
            seen.add(k)
            kept.append(e)
    return kept, dups


def is_skipped(result):
    return str((result or {}).get("status", "")).startswith(SKIPPED_PREFIX)


def latency(result):
    return (result.get("tcp_ms") or 0) + (result.get("tls_ms") or 0)


def plan_clean(entries, results, state, now=None, threshold=DEFAULT_THRESHOLD, min_gap=MIN_GAP, keep_top=0):
    """entries: list[{'node','src'}] dengan src di {active.yaml, trial.yaml, dead.yaml}, urut prioritas (active, trial, dead).
    results: hasil nodetest.test_node untuk node di `kept` hasil dedupe(entries) — dipanggil lewat `run_plan`.
    Return dict: files (isi akhir tiap file), quarantine, restore, duplicates, pending, trimmed, unknown, ok, state."""
    now = time.time() if now is None else now
    st = {"nodes": {k: dict(v) for k, v in state.get("nodes", {}).items()}}
    kept, dups = dedupe(entries)
    if len(results) != len(kept):
        raise ValueError("jumlah hasil tes tidak sama dengan jumlah node unik")

    files = {ACTIVE_FILE: [], TRIAL_FILE: [], DEAD_FILE: []}
    out = {"quarantine": [], "restore": [], "duplicates": dups, "pending": [], "trimmed": [], "unknown": [], "ok": 0}
    live = []                                     # (latensi, entry, ref ke daftar tujuan) untuk keep_top

    for e, r in zip(kept, results):
        key, node, src = node_key(e["node"]), e["node"], e["src"]
        s = st["nodes"].setdefault(key, {"fails": 0, "last_fail": 0, "reason": "", "origin": ""})
        s["name"] = str(node.get("name", ""))
        in_dead = src == DEAD_FILE
        origin = s.get("origin") or ACTIVE_FILE

        if is_skipped(r):
            out["unknown"].append(e)
            files[src].append(node)
            continue

        if r.get("ok"):
            out["ok"] += 1
            s["fails"], s["ms"] = 0, round(latency(r), 1)
            if in_dead and s.get("reason") != "trim":
                s["reason"] = ""
                out["restore"].append(dict(e, to=origin))
                files[origin].append(node)
                live.append((latency(r), e, origin))
            elif in_dead:
                files[DEAD_FILE].append(node)             # sengaja dipangkas: tetap di karantina
            else:
                files[src].append(node)
                live.append((latency(r), e, src))
            continue

        # gagal
        if in_dead:
            files[DEAD_FILE].append(node)
            continue
        if not s.get("last_fail") or now - s["last_fail"] >= min_gap:
            s["fails"] = int(s.get("fails", 0)) + 1
            s["last_fail"] = now
        if s["fails"] >= threshold:
            s["reason"], s["origin"] = "dead", src
            out["quarantine"].append(dict(e, fails=s["fails"], status=r.get("status", "")))
            files[DEAD_FILE].append(node)
        else:
            out["pending"].append(dict(e, fails=s["fails"], status=r.get("status", "")))
            files[src].append(node)

    if keep_top and keep_top > 0 and len(live) > keep_top:
        live.sort(key=lambda t: t[0])
        for _, e, dest in live[keep_top:]:
            k = node_key(e["node"])
            st["nodes"][k]["reason"], st["nodes"][k]["origin"] = "trim", dest
            files[dest] = [n for n in files[dest] if n is not e["node"]]
            files[DEAD_FILE].append(e["node"])
            out["trimmed"].append(e)
            out["restore"] = [x for x in out["restore"] if x["node"] is not e["node"]]

    out["files"], out["state"] = files, st
    return out


def account_key(node):
    """Credential shared by all variants of one account (None when the node has none)."""
    cred = node.get("uuid") or node.get("password")
    return (str(node.get("type", "")).lower(), str(cred)) if cred else None


def find_dead_accounts(entries, results):
    """Accounts where no variant passed (likely expired). results align with dedupe(entries)[0].
    Only accounts that still have a node in active/trial are returned."""
    groups = {}
    for e, r in zip(dedupe(entries)[0], results):
        key = account_key(e["node"])
        if key is None:
            continue
        g = groups.setdefault(key, {"key": key, "names": [], "ok": 0, "failed": 0, "in_use": 0, "status": ""})
        g["names"].append(str(e["node"].get("name", "?")))
        g["in_use"] += e["src"] != DEAD_FILE
        if is_skipped(r):
            continue
        if r.get("ok"):
            g["ok"] += 1
        else:
            g["failed"] += 1
            g["status"] = g["status"] or str(r.get("status", ""))
    out = [g for g in groups.values() if not g["ok"] and g["failed"] and g["in_use"]]
    for g in out:
        g["label"] = min(g["names"], key=len)
    return out


def remove_accounts(plan, keys):
    """Move every variant of the given accounts from active/trial to dead.yaml (not a permanent delete;
    a variant that passes a later test is restored). Updates the plan in place and returns the moved count."""
    keys, moved = set(keys), {}
    for name in (ACTIVE_FILE, TRIAL_FILE):
        keep = []
        for node in plan["files"][name]:
            if account_key(node) in keys:
                k = node_key(node)
                s = plan["state"]["nodes"].setdefault(k, {"fails": 0, "last_fail": 0, "name": ""})
                s["reason"], s["origin"] = "expired", name
                plan["files"][DEAD_FILE].append(node)
                moved[k] = node
            else:
                keep.append(node)
        plan["files"][name] = keep
    for field in ("pending", "quarantine", "restore", "trimmed"):
        plan[field] = [x for x in plan[field] if node_key(x["node"]) not in moved]
    plan["expired"] = list(moved.values())
    return len(moved)


def run_plan(entries, test_fn, state, **kw):
    """Dedupe -> tes node unik dengan test_fn(list[node]) -> list[hasil] -> plan_clean."""
    kept, _ = dedupe(entries)
    results = test_fn([e["node"] for e in kept]) if kept else []
    return plan_clean(entries, results, state, **kw)


def write_files(op_dir, files, save, backup=True):
    """Tulis isi akhir ke op_dir (dengan cadangan .bak). `save(nodes, path)` menulis YAML `proxies:`.
    Return daftar path yang ditulis. dead.yaml tidak ditulis bila kosong dan belum ada."""
    written = []
    os.makedirs(op_dir, exist_ok=True)
    for name, nodes in files.items():
        path = os.path.join(op_dir, name)
        if name == DEAD_FILE and not nodes and not os.path.exists(path):
            continue
        if backup and os.path.exists(path):
            shutil.copyfile(path, path + ".bak")
        save(nodes, path)
        written.append(path)
    return written
