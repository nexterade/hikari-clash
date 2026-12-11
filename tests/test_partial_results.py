"""Tes v0.19: kandidat dari laporan .md dan hasil sementara saat uji dihentikan (Ctrl+C)."""
import os
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bugtest as bt          # noqa: E402
import hikari_converter as h  # noqa: E402

MD = """# Hasil sniffer

## Aplikasi: `com.apps.MyXL`

| # | Host (SNI) | Port | Proto | Konek | IP | ASN · Geo | Chain | ↑ Up | ↓ Down | Total | Catatan |
|--:|---|--:|---|--:|---|---|---|--:|--:|--:|---|
| 1 | api.myxl.xlaxiata.co.id | 443 | TCP | 3 | 172.64.144.4, 104.18.43.252 | Cloudflare | x | 1 B | 1 B | 2 B | - |
| 2 | mall.shopee.co.id | 443 | TCP | 1 | 134.65.77.140 | Shopee | x | 1 B | 1 B | 2 B | - |
| 3 | time.google.com | 123 | UDP | 2 | 216.239.35.8 | Google | x | 1 B | 1 B | 2 B | host dari DNS |

## Kandidat SNI / Address

### SNI (host hasil sniff) — 2

```text
api.myxl.xlaxiata.co.id
mall.shopee.co.id
```

### Address (host:port) — 4

```text
api.myxl.xlaxiata.co.id:443
mall.shopee.co.id:443 # udp
time.google.com:123 # udp
74.125.24.188:5228
```

### Host di IP milik operator — 1

```text
free.operator.example
```

## Kandidat bug berpath

```
www.line.me/en
```
"""


class MdCandidates(unittest.TestCase):
    def test_sections_are_read(self):
        c = h.md_file_candidates(MD)
        self.assertEqual(c["domains"][:2], ["api.myxl.xlaxiata.co.id", "mall.shopee.co.id"])
        self.assertIn("free.operator.example", c["domains"])
        self.assertIn("www.line.me", c["domains"])                       # host dari bug berpath ikut
        self.assertEqual(c["bugpaths"], ["www.line.me/en"])
        self.assertEqual(c["paths"], ["/en"])
        self.assertNotIn("time.google.com", c["domains"])                # tidak ada di blok SNI (hanya dari DNS)
        self.assertIn("74.125.24.188", c["ips"])
        self.assertIn("5228", c["ports"])

    def test_ips_follow_the_sni_list_so_editing_the_md_prunes_them(self):
        full = h.md_file_candidates(MD)
        self.assertIn("134.65.77.140", full["ips"])
        self.assertIn("172.64.144.4", full["ips"])
        self.assertNotIn("216.239.35.8", full["ips"])                    # time.google.com bukan SNI
        edited = MD.replace("mall.shopee.co.id\n```", "```", 1)         # hapus dari daftar SNI
        c = h.md_file_candidates(edited)
        self.assertNotIn("mall.shopee.co.id", c["domains"])
        self.assertNotIn("134.65.77.140", c["ips"])
        self.assertIn("172.64.144.4", c["ips"])

    def test_without_sni_block_falls_back_to_address_hosts(self):
        c = h.md_file_candidates("### Address (host:port) — 2\n\n```text\nfoo.example:443\n1.2.3.4:80\n```\n")
        self.assertEqual(c["domains"], ["foo.example"])
        self.assertEqual(c["ips"], ["1.2.3.4"])

    def test_path_report_and_junk(self):
        pm = "# Path HTTP tertangkap\n\n## Kandidat bug berpath\n\n```\nx.example/id\n```\n\n## SNI (handshake TLS lewat penangkap)\n\n```\ntls.example\n```\n"
        c = h.md_file_candidates(pm)
        self.assertEqual(sorted(c["domains"]), ["tls.example", "x.example"])
        empty = h.md_file_candidates("bukan laporan")
        self.assertEqual(empty, {"domains": [], "ips": [], "ports": [], "paths": [], "bugpaths": []})

    def test_file_entry_point_and_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "xl_1.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(MD)
            c = h.sniffer_file_candidates(p)
            self.assertIn("api.myxl.xlaxiata.co.id", h._sniffer_tokens_for("bug", c))
            self.assertIn("www.line.me/en", h._sniffer_tokens_for("bug", c))
            self.assertIn("172.64.144.4", h._sniffer_tokens_for("ip", c))


def fake_variants(n, nodes=2):
    out = []
    vid = 0
    for b in range(nodes):
        out.append(bt._variant(vid, b, "base", {}, {"name": f"n{b}", "type": "vless", "server": "a.example", "port": 443}, f"n{b}", {})); vid += 1
    for i in range(n):
        b = i % nodes
        out.append(bt._variant(vid, b, "lazy", {"lazy": {"method": "bug-sni", "tag": f"t{i}", "addr": f"s{i}.example", "port": 443, "host": "", "sni": "", "path": "", "bug": "", "ip": "", "tls": True}}, {"name": "x", "type": "vless", "server": f"s{i}.example", "port": 443}, f"n{b}", {})); vid += 1
    return out


class Priority(unittest.TestCase):
    def test_base_first_then_round_robin_across_nodes(self):
        vs = [v for v in fake_variants(6, nodes=2)]
        order = bt._priority(vs)
        self.assertEqual([v["kind"] for v in order[:2]], ["base", "base"])
        self.assertEqual([v["base"] for v in order[2:6]], [0, 1, 0, 1])    # bergiliran, bukan node 0 habis dulu
        self.assertEqual(sorted(v["id"] for v in order), sorted(v["id"] for v in vs))


class Settle(unittest.TestCase):
    def test_complete_rules(self):
        v1, v2, v3 = fake_variants(3, nodes=1)[1:4]
        v1["res"]["tcp"] = {"ok": True, "ms": 5, "detail": ""}
        v2["res"]["tcp"] = {"ok": False, "ms": None, "detail": "x"}
        modes = ["tcp", "mihomo"]
        self.assertFalse(bt.is_complete(v1, modes))        # lolos TCP tapi Mihomo belum jalan
        self.assertTrue(bt.is_complete(v2, modes))         # gagal di mode murah = selesai
        self.assertFalse(bt.is_complete(v3, modes))
        n = bt.settle_interrupted([v1, v2, v3], modes)
        self.assertEqual(n, 2)
        self.assertTrue(v1["untested"] and not v1["ok"])   # tidak boleh dianggap lolos
        self.assertFalse(v2.get("untested"))
        self.assertFalse(v2["ok"])

    def test_single_mode_pass_stays_ok(self):
        v = fake_variants(1, nodes=1)[1]
        v["res"]["tcp"] = {"ok": True, "ms": 9, "detail": ""}
        self.assertEqual(bt.settle_interrupted([v], ["tcp"]), 0)
        self.assertTrue(v["ok"])


class InterruptedRuns(unittest.TestCase):
    def setUp(self):
        self._probe = bt.tcp_probe

    def tearDown(self):
        bt.tcp_probe = self._probe

    def test_tcp_ctrl_c_keeps_finished_and_cancels_queue(self):
        vs = fake_variants(40, nodes=2)
        started = []

        def probe(node, timeout, verify):
            started.append(node["server"])
            if len(started) > 6:
                time.sleep(0.05)
            return {"ok": True, "ms": 3, "conn_ms": 5, "detail": "ok"}

        bt.tcp_probe = probe
        calls = []

        def progress(mode, done, total):
            calls.append(done)
            if done >= 10:
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            bt.test_variants(vs, ["tcp"], {"workers": 2}, progress=progress)
        done = [v for v in vs if not v.get("untested")]
        untested = [v for v in vs if v.get("untested")]
        self.assertTrue(10 <= len(done) < len(vs))
        self.assertEqual(len(done) + len(untested), len(vs))
        self.assertTrue(all(v["ok"] for v in done))
        self.assertTrue(all(not v["ok"] for v in untested))
        self.assertLess(len(started), len(vs))             # antrean dibatalkan, tidak semuanya dijalankan

    def test_mihomo_ctrl_c_applies_partial_sink(self):
        vs = fake_variants(6, nodes=1)

        class FakeS2Y:
            @staticmethod
            def mihomo_delays(core, proxies, url, timeout_ms, workers, tick=None, dns_servers=None, sink=None):
                ids = list(proxies)
                sink["rejected"] = {}
                sink["ok"] = {ids[0]: 40, ids[1]: 55}
                sink["fails"] = {ids[2]: ("urltest", "timeout")}
                raise KeyboardInterrupt

        saved = bt._sub2yaml
        bt._sub2yaml = lambda: FakeS2Y
        try:
            with self.assertRaises(KeyboardInterrupt):
                bt.test_variants(vs, ["mihomo"], {"mihomo_core": "x"})
        finally:
            bt._sub2yaml = saved
        by_id = {v["id"]: v for v in vs}
        order = [v["id"] for v in bt._priority(vs)]
        ok_ids = [i for i in order[:2]]
        for i in ok_ids:
            self.assertTrue(by_id[i]["ok"])
        self.assertFalse(by_id[order[2]]["ok"])
        self.assertFalse(by_id[order[2]].get("untested"))   # gagal sungguhan, bukan belum diuji
        for i in order[3:]:
            self.assertTrue(by_id[i]["untested"])
        self.assertEqual(sorted(v["id"] for v in bt.passing(vs, include_base=True)), sorted(ok_ids))

    def test_report_mentions_interruption(self):
        vs = fake_variants(2, nodes=1)
        for v in vs:
            v["res"]["tcp"] = {"ok": True, "ms": 4, "detail": ""}
        bt.settle_interrupted(vs, ["tcp"])
        md = bt.report_markdown(vs, ["tcp"], meta={"interrupted": {"done": 2, "total": 5}})
        self.assertIn("Uji dihentikan (hasil sementara)", md)
        self.assertIn("2 dari 5", md)
        self.assertEqual(bt.report_data(vs, ["tcp"], meta={"interrupted": {"done": 2, "total": 5}})["dihentikan"], {"done": 2, "total": 5})


class MihomoDelaysSink(unittest.TestCase):
    """sub2yaml.mihomo_delays asli, dengan core palsu: Ctrl+C di tengah → sink berisi yang sudah selesai saja."""

    def test_sink_has_only_finished_nodes_and_queue_is_cancelled(self):
        import sub2yaml as s2y
        seen = []
        orig = (s2y.subprocess.run, s2y.subprocess.Popen, s2y.free_port, s2y.mihomo_probe_config)

        class Done:
            returncode = 0
            stdout = stderr = ""

        class Proc:
            def poll(self): return None
            def terminate(self): pass
            def wait(self, timeout=None): return 0
            def kill(self): pass

        class Resp:
            def __init__(self, body): self.body = body
            def read(self): return self.body
            def __enter__(self): return self
            def __exit__(self, *a): return False

        class Opener:
            def open(self, url, timeout=None):
                if url.endswith("/version"):
                    return Resp(b"{}")
                pid = url.split("/proxies/p")[1].split("/")[0]
                seen.append(pid)
                if len(seen) == 8:
                    raise KeyboardInterrupt            # simulasi Ctrl+C di thread utama lewat tick di bawah
                return Resp(b'{"delay": 50}')

        s2y.subprocess.run = lambda *a, **k: Done()
        s2y.subprocess.Popen = lambda *a, **k: Proc()
        s2y.free_port = lambda: 9
        s2y.mihomo_probe_config = lambda plist, port, dns: "x"
        saved_build = s2y.urllib.request.build_opener
        s2y.urllib.request.build_opener = lambda *a, **k: Opener()
        done = []

        def tick(ok):
            done.append(ok)
            if len(done) == 5:
                raise KeyboardInterrupt

        sink = {}
        try:
            proxies = {i: {"type": "vless", "server": "1.1.1.1", "port": 443} for i in range(200)}
            with self.assertRaises(KeyboardInterrupt):
                s2y.mihomo_delays("core", proxies, "http://x", 5000, 2, tick=tick, sink=sink)
        finally:
            s2y.subprocess.run, s2y.subprocess.Popen, s2y.free_port, s2y.mihomo_probe_config = orig
            s2y.urllib.request.build_opener = saved_build
        self.assertGreaterEqual(len(sink["ok"]), 4)
        self.assertLess(len(sink["ok"]) + len(sink["fails"]), 200)       # sisanya tidak dikerjakan
        self.assertTrue(all(v == 50 for v in sink["ok"].values()))


if __name__ == "__main__":
    unittest.main()
