"""Tes v0.20: Mode Lazy Fast/Full dan daftar bug lolos (nama lengkap) di terminal + laporan."""
import builtins
import contextlib
import io
import os
import sys
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bugtest as bt          # noqa: E402
import hikari_converter as h  # noqa: E402

NODE = {"name": "magadir-cdn-grpc-dengan-nama-yang-sangat-panjang-sekali", "type": "vless", "server": "vpn10.example.com", "port": 443,
        "uuid": "11111111-2222-3333-4444-555555555555", "network": "ws", "tls": True, "servername": "vpn10.example.com",
        "ws-opts": {"path": "/ws", "headers": {"Host": "vpn10.example.com"}}}
BUGS = ["a.example.com", "b.example.com", "www.line.me/en"]
IPS = ["104.18.1.1", "104.18.1.2", "104.18.1.3", "104.18.1.4"]


def methods(vs):
    return Counter(v["fields"]["lazy"]["method"] for v in vs if v["kind"] == "lazy")


class FastFull(unittest.TestCase):
    def setUp(self):
        self._r = bt._resolve_all
        bt._resolve_all = lambda host: []

    def tearDown(self):
        bt._resolve_all = self._r

    def build(self, mode=None):
        opts = {"lazy_mode": mode} if mode else None
        return bt.build_lazy_variants([NODE], BUGS, [443, 80], IPS, opts, include_base=False)[0]

    def test_default_is_full(self):
        self.assertEqual(methods(self.build()), methods(self.build("full")))

    def test_fast_drops_only_the_ip_pairing_methods(self):
        full, fast = methods(self.build("full")), methods(self.build("fast"))
        self.assertEqual(set(full) - set(fast), set(bt.LAZY_FULL_ONLY) & set(full))
        self.assertTrue(set(full) - set(fast))
        for m in ("bug-sni", "bug-addr", "host-bug", "host-bug-sni", "wildcard", "ip-edge", "http-direct", "http-host-bug",
                  "path-bug-addr"):
            self.assertIn(m, fast)
        for m in bt.LAZY_FULL_ONLY:
            self.assertNotIn(m, fast)
        for m in fast:                                              # jumlah per metode yang sama dipertahankan
            self.assertEqual(fast[m], full[m], m)

    def test_fast_is_much_smaller_when_many_bugs_and_ips(self):
        bugs = [f"bug{i}.example.com" for i in range(50)]
        ips = [f"10.0.0.{i}" for i in range(1, 80)]
        full = bt.build_lazy_variants([NODE], bugs, [443, 80], ips, {"lazy_mode": "full"}, include_base=False)[0]
        fast = bt.build_lazy_variants([NODE], bugs, [443, 80], ips, {"lazy_mode": "fast"}, include_base=False)[0]
        self.assertGreater(len(full), 10000)
        self.assertLess(len(fast), 1000)

    def test_menu_letters(self):
        def pick(raw):
            saved = builtins.input
            builtins.input = lambda *a: raw
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    return h._bug_pick_fields()
            finally:
                builtins.input = saved
        for raw in ("l", "L", "lazy"):
            self.assertEqual(pick(raw), ["lazy"])
        for raw in ("f", "F", "full"):
            self.assertEqual(pick(raw), ["lazy", "full"])
        self.assertEqual(pick("1,2"), ["sni", "host"])

    def test_report_names_lazy_mode(self):
        vs = self.build("fast")
        for v in vs:
            v["res"]["tcp"] = {"ok": True, "ms": 4, "detail": ""}
            bt.finalize(v, ["tcp"])
        md = bt.report_markdown(vs, ["tcp"], meta={"lazy_mode": "fast"})
        self.assertIn("**Mode Lazy:** Fast", md)


def passed_variants():
    bt._resolve_all, saved = (lambda host: []), bt._resolve_all
    try:
        vs = bt.build_lazy_variants([NODE], BUGS, [443], IPS, {"lazy_mode": "full"})[0]
    finally:
        bt._resolve_all = saved
    for v in vs:
        lz = v.get("fields", {}).get("lazy", {})
        ok = v["kind"] == "base" or lz.get("bug") in ("a.example.com", "www.line.me/en") or lz.get("method") == "ip-edge"
        v["res"]["tcp"] = {"ok": bool(ok), "ms": 50 + v["id"] % 7, "detail": ""}
        bt.finalize(v, ["tcp"])
    return vs


class PassingBugs(unittest.TestCase):
    def test_grouping_and_full_names(self):
        g = bt.passing_bugs(passed_variants())
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["name"], NODE["name"])
        bugs = {e["bug"]: e for e in g[0]["bugs"]}
        self.assertEqual(set(bugs), {"a.example.com", "www.line.me/en"})       # b.example.com gagal, tidak ada
        self.assertIn("bug-sni", bugs["a.example.com"]["methods"])
        self.assertEqual(bugs["a.example.com"]["ports"], [443])
        self.assertGreater(bugs["a.example.com"]["n"], 1)
        self.assertEqual({e["ip"] for e in g[0]["ips"]}, set(IPS))             # IP edge dari ip-edge

    def test_no_pass_gives_nothing(self):
        vs = passed_variants()
        for v in vs:
            v["ok"] = False
        self.assertEqual(bt.passing_bugs(vs), [])
        self.assertEqual(bt.passing_bugs_lines(vs), [])

    def test_terminal_and_report_show_untruncated(self):
        vs = passed_variants()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            h._bug_show_results(bt, vs, ["tcp"])
        out = buf.getvalue()
        self.assertIn("Bug yang lolos", out)
        self.assertIn(NODE["name"], out)                                       # nama node panjang utuh
        self.assertIn("www.line.me/en", out)
        sect = out.split("Bug yang lolos", 1)[1]
        self.assertNotIn("...", sect.split("varian lolos dari")[0])
        self.assertNotIn("b.example.com", sect)
        text = bt.result_text(vs)
        self.assertIn("Bug yang lolos:", text)
        self.assertIn("✓ a.example.com", text)
        md = bt.report_markdown(vs, ["tcp"])
        self.assertIn("✓ www.line.me/en", md)

    def test_field_mode_values_listed(self):
        v = bt._variant(1, 0, "sni", {"sni": "bug.example.com"}, dict(NODE, servername="bug.example.com"), "n0", NODE)
        b = bt._variant(0, 0, "base", {}, NODE, "n0", NODE)
        for x in (v, b):
            x["res"]["tcp"] = {"ok": True, "ms": 7, "detail": ""}
            bt.finalize(x, ["tcp"])
        g = bt.passing_bugs([b, v])
        self.assertEqual(g[0]["fields"][0]["text"], "sni=bug.example.com")
        self.assertTrue(any("sni=bug.example.com" in t for _, t in bt.passing_bugs_lines([b, v])))


if __name__ == "__main__":
    unittest.main()
