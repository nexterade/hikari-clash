"""Tes v0.15: pembersih node (nodeclean.py) dan menunya, serta template v2.1."""
import builtins
import contextlib
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import hikari_converter as h   # noqa: E402
import nodeclean as nc         # noqa: E402
import nodetest as nt          # noqa: E402
import yaml                    # noqa: E402

NOW = 1_000_000.0


def node(name, server="a.example", **kw):
    return dict({"name": name, "type": "vless", "server": server, "port": 443, "uuid": "u"}, **kw)


def ent(n, src="active.yaml"):
    return {"node": n, "src": src}


def res(ok=True, ms=10, status=None):
    return {"ok": ok, "tcp_ms": ms, "tls_ms": 0, "status": status or ("OK" if ok else "TCP timeout")}


def names(nodes):
    return [n["name"] for n in nodes]


class Logic(unittest.TestCase):
    def test_dedupe_ignores_name_keeps_first(self):
        kept, dups = nc.dedupe([ent(node("a")), ent(node("b")), ent(node("c", "b.example"), "trial.yaml")])
        self.assertEqual([e["node"]["name"] for e in kept], ["a", "c"])
        self.assertEqual([e["node"]["name"] for e in dups], ["b"])

    def test_failure_needs_threshold_runs(self):
        entries = [ent(node("a"))]
        p = nc.plan_clean(entries, [res(False)], {"nodes": {}}, now=NOW, threshold=3)
        self.assertEqual((names(p["files"]["active.yaml"]), len(p["pending"]), len(p["quarantine"])), (["a"], 1, 0))
        st = p["state"]
        for i in (1, 2):                                                    # dua kegagalan lagi, berjarak > min_gap
            p = nc.plan_clean(entries, [res(False)], st, now=NOW + i * 2 * nc.MIN_GAP, threshold=3)
            st = p["state"]
        self.assertEqual(names(p["files"]["dead.yaml"]), ["a"])
        self.assertEqual(p["files"]["active.yaml"], [])
        self.assertEqual(p["quarantine"][0]["fails"], 3)

    def test_quick_repeat_does_not_count(self):
        entries = [ent(node("a"))]
        st = {"nodes": {}}
        for i in range(5):                                                  # lima uji beruntun dalam 5 menit
            p = nc.plan_clean(entries, [res(False)], st, now=NOW + i * 60, threshold=2)
            st = p["state"]
        self.assertEqual(names(p["files"]["active.yaml"]), ["a"])
        self.assertEqual(st["nodes"][nc.node_key(node("a"))]["fails"], 1)

    def test_success_resets_fail_counter(self):
        entries = [ent(node("a"))]
        p = nc.plan_clean(entries, [res(False)], {"nodes": {}}, now=NOW)
        p = nc.plan_clean(entries, [res(True)], p["state"], now=NOW + 10)
        self.assertEqual(p["state"]["nodes"][nc.node_key(node("a"))]["fails"], 0)

    def test_restore_from_dead_to_origin(self):
        n = node("a")
        st = {"nodes": {nc.node_key(n): {"fails": 3, "reason": "dead", "origin": "trial.yaml"}}}
        p = nc.plan_clean([ent(n, "dead.yaml")], [res(True)], st, now=NOW)
        self.assertEqual(names(p["files"]["trial.yaml"]), ["a"])
        self.assertEqual(p["files"]["dead.yaml"], [])
        self.assertEqual(len(p["restore"]), 1)

    def test_dead_stays_dead_when_still_failing(self):
        n = node("a")
        p = nc.plan_clean([ent(n, "dead.yaml")], [res(False)], {"nodes": {}}, now=NOW)
        self.assertEqual(names(p["files"]["dead.yaml"]), ["a"])

    def test_keep_top_trims_slowest_and_does_not_auto_restore(self):
        a, b, c = node("fast", "1.example"), node("mid", "2.example"), node("slow", "3.example")
        p = nc.plan_clean([ent(a), ent(b), ent(c)], [res(ms=10), res(ms=50), res(ms=90)], {"nodes": {}}, now=NOW, keep_top=2)
        self.assertEqual(names(p["files"]["active.yaml"]), ["fast", "mid"])
        self.assertEqual(names(p["files"]["dead.yaml"]), ["slow"])
        self.assertEqual(p["state"]["nodes"][nc.node_key(c)]["reason"], "trim")
        p2 = nc.plan_clean([ent(a), ent(b), ent(c, "dead.yaml")], [res(ms=10), res(ms=50), res(ms=90)], p["state"], now=NOW + 1)
        self.assertEqual(names(p2["files"]["dead.yaml"]), ["slow"])           # lolos, tapi alasan trim: tidak kembali

    def test_udp_skipped_untouched(self):
        n = node("u", type="hysteria2")
        p = nc.plan_clean([ent(n)], [res(False, status="dilewati (UDP)")], {"nodes": {}}, now=NOW, threshold=1)
        self.assertEqual(names(p["files"]["active.yaml"]), ["u"])
        self.assertEqual((len(p["unknown"]), len(p["quarantine"])), (1, 0))

    def test_result_count_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            nc.plan_clean([ent(node("a"))], [], {"nodes": {}})

    def test_write_files_backup_and_skip_empty_dead(self):
        with tempfile.TemporaryDirectory() as d:
            saved = []
            save = lambda nodes, path: (open(path, "w").write("proxies: []\n"), saved.append(os.path.basename(path)))
            open(os.path.join(d, "active.yaml"), "w").write("lama\n")
            nc.write_files(d, {"active.yaml": [node("a")], "trial.yaml": [], "dead.yaml": []}, save)
            self.assertTrue(os.path.isfile(os.path.join(d, "active.yaml.bak")))
            self.assertEqual(saved, ["active.yaml", "trial.yaml"])
            self.assertFalse(os.path.exists(os.path.join(d, "dead.yaml")))

    def test_state_roundtrip_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            p = nc.state_path(d, "xl")
            nc.save_state(p, {"nodes": {"k": {"fails": 2}}})
            self.assertEqual(nc.load_state(p)["nodes"]["k"]["fails"], 2)
            open(p, "w").write("{rusak")
            self.assertEqual(nc.load_state(p), {"nodes": {}})


class Flow(unittest.TestCase):
    def setUp(self):
        self._saved = (h.BASE_DIR, h.SETTINGS_PATH, nt.run_batch)
        core, install = h._clean_pick_core, h.box_install_flow
        h._clean_pick_core = lambda: (None, None)          # TCP/TLS fallback: no core needed
        self.installs = []
        h.box_install_flow = lambda *a, **k: self.installs.append(a)
        self.addCleanup(setattr, h, "_clean_pick_core", core)
        self.addCleanup(setattr, h, "box_install_flow", install)
        self._tmp = tempfile.TemporaryDirectory()
        h.BASE_DIR = os.path.join(self._tmp.name, "hasil")
        h.SETTINGS_PATH = os.path.join(self._tmp.name, "settings.json")
        os.makedirs(h.BASE_DIR)
        self.dead = {"dead.example"}

        def fake(nodes, timeout=5.0, workers=16, do_tls=True, progress=None):
            return [res(n["server"] not in self.dead, 10 + i) for i, n in enumerate(nodes)]
        nt.run_batch = fake

    def tearDown(self):
        h.BASE_DIR, h.SETTINGS_PATH, nt.run_batch = self._saved
        self._tmp.cleanup()

    def run_flow(self, fn, inputs):
        it = iter(inputs)

        def fake_input(prompt=""):
            try:
                return next(it)
            except StopIteration:
                raise EOFError
        buf, old = io.StringIO(), builtins.input
        builtins.input = fake_input
        try:
            with contextlib.redirect_stdout(buf):
                fn()
        finally:
            builtins.input = old
        return buf.getvalue()

    def make(self):
        v = ("vless://11111111-2222-3333-4444-555555555555@{}:443?security=tls&type=ws&host={}&path=%2Fws&sni={}#{}")
        lines = [v.format(s, s, s, n) for s, n in (("good.example", "G1"), ("good.example", "G1-dup"),
                                                   ("good2.example", "G2"), ("dead.example", "D1"))]
        nodes = [h.convert_line(x) for x in lines]
        _, _, _, err = h.setup_full_config(nodes, "active.yaml", "box", operator="xl")
        self.assertIsNone(err)
        return os.path.join(h.BASE_DIR, h.PLATFORMS["box"]["out"], "proxy", "xl")

    def test_clean_flow_dedupes_and_quarantines(self):
        d = self.make()
        out = self.run_flow(lambda: h._clean_run(nt, nc), ["b", "1", "", "", "1", "", "", ""])    # threshold 1
        self.assertEqual(sorted(n["server"] for n in h.load_provider_nodes(d + "/active.yaml")), ["good.example", "good2.example"])
        self.assertEqual([n["server"] for n in h.load_provider_nodes(d + "/dead.yaml")], ["dead.example"])
        self.assertTrue(os.path.isfile(d + "/active.yaml.bak"))
        self.assertIn("Duplikat dibuang (1)", out)
        self.assertIn("Masuk karantina (1)", out)
        self.assertEqual(len(self.installs), 1)                 # Enter on every Y/n prompt installs
        self.assertTrue(os.path.isfile(nc.state_path(h.BASE_DIR, "xl")))

    def test_decline_changes_nothing(self):
        d = self.make()
        before = h.read_text(d + "/active.yaml")
        self.run_flow(lambda: h._clean_run(nt, nc), ["b", "1", "y", "", "1", "", "n"])
        self.assertEqual(h.read_text(d + "/active.yaml"), before)
        self.assertFalse(os.path.exists(d + "/dead.yaml"))
        self.assertFalse(os.path.exists(nc.state_path(h.BASE_DIR, "xl")))

    def test_wrong_network_cancels(self):
        d = self.make()
        out = self.run_flow(lambda: h._clean_run(nt, nc), ["b", "1", "n"])
        self.assertIn("Dibatalkan", out)
        self.assertFalse(os.path.exists(d + "/dead.yaml"))

    def test_default_threshold_keeps_failing_node_for_now(self):
        d = self.make()
        self.run_flow(lambda: h._clean_run(nt, nc), ["b", "1", "y", "", "", "", "", "n"])           # threshold 3
        self.assertEqual(len(h.load_provider_nodes(d + "/active.yaml")), 3)                    # hanya duplikat yang hilang
        self.assertTrue(os.path.isfile(nc.state_path(h.BASE_DIR, "xl")))                       # kegagalan ke-1 tercatat

    def test_purge_empties_dead(self):
        d = self.make()
        self.run_flow(lambda: h._clean_run(nt, nc), ["b", "1", "", "", "1", "", "", ""])
        self.run_flow(lambda: h._clean_purge(nc), ["b", "1", "y"])
        self.assertEqual(h.load_provider_nodes(d + "/dead.yaml"), [])
        self.assertTrue(os.path.isfile(d + "/dead.yaml.bak"))

    def test_menu_entry_exists(self):
        out = self.run_flow(lambda: h.feature_misc_menu(), ["0"])
        self.assertIn("Bersih-bersih Node", out)


class ExpiredAccounts(unittest.TestCase):
    def entries(self):
        node = lambda name, uuid, server, src="active.yaml": {
            "src": src, "node": {"name": name, "type": "vless", "server": server, "port": 443, "uuid": uuid}}
        return [node("magadir", "a", "s1"), node("magadir [sni]", "a", "s2"),
                node("rizal", "b", "s3"), node("rizal [sni]", "b", "s4"), node("magadir old", "a", "s5", "dead.yaml")]

    def test_only_accounts_with_no_passing_variant(self):
        dead = nc.find_dead_accounts(self.entries(), [res(False), res(False), res(True), res(False), res(False)])
        self.assertEqual([(d["label"], len(d["names"])) for d in dead], [("magadir", 3)])

    def test_remove_moves_all_variants_and_later_pass_restores(self):
        entries, results = self.entries(), [res(False), res(False), res(True), res(False), res(False)]
        plan = nc.plan_clean(entries, results, {"nodes": {}}, now=1000)
        dead = nc.find_dead_accounts(entries, results)
        self.assertEqual(nc.remove_accounts(plan, [dead[0]["key"]]), 2)
        self.assertEqual([n["server"] for n in plan["files"]["active.yaml"]], ["s3", "s4"])
        self.assertEqual(sorted(n["server"] for n in plan["files"]["dead.yaml"]), ["s1", "s2", "s5"])
        again = [{"node": n, "src": f} for f, ns in plan["files"].items() for n in ns]
        back = nc.plan_clean(again, [res(True)] * len(again), plan["state"], now=9999)
        self.assertIn("s1", [n["server"] for n in back["files"]["active.yaml"]])

    def test_mihomo_batch_retries_and_leaves_rejected_untouched(self):
        calls = []

        def delays(core, proxies, url, timeout_ms, workers, tick=None, dns_servers=None):
            calls.append(sorted(proxies))
            if len(calls) == 1:
                return {0: 90}, {1: ("urltest", "timeout"), 2: ("urltest", "timeout")}, {3: "bad cipher"}
            return {1: 200}, {2: ("urltest", "timeout")}, {}

        out = nt.run_mihomo_batch("core", [{"name": str(i)} for i in range(4)], delays)
        self.assertEqual(calls, [[0, 1, 2, 3], [1, 2]])
        self.assertEqual([r["ok"] for r in out], [True, True, False, False])
        self.assertTrue(nc.is_skipped(out[3]))


class TemplateV21(unittest.TestCase):
    def setUp(self):
        self.cfg = h.load_template_cfg(os.path.join(h.TEMPLATE_DIR, "config_v2.1.yaml"))
        self.v20 = h.load_template_cfg(os.path.join(h.TEMPLATE_DIR, "config_v2.0.yaml"))
        self.g = {x["name"]: x for x in self.cfg["proxy-groups"]}

    def test_latest_and_multi(self):
        self.assertEqual([os.path.basename(p) for p in h.list_master_templates()][-1], "config_v2.2.yaml")
        self.assertEqual(h.template_version(h.find_template()), "2.2")
        self.assertTrue(h.is_multi_operator(self.cfg))

    def test_operator_first_and_updater_chain(self):
        self.assertEqual(self.g["🧩 INJECT"]["proxies"][0], "🪲 OPERATOR")
        self.assertEqual(self.g["🗃️ UPDATER"]["proxies"], ["🪲 OPERATOR", "💫 AUTO MODE", "🎮 DIRECT"])

    def test_no_reference_cycles(self):
        edges = {n: [p for p in x.get("proxies", []) if p in self.g] for n, x in self.g.items()}
        state = {}

        def dfs(n):
            state[n] = 1
            for m in edges[n]:
                self.assertNotEqual(state.get(m), 1, f"siklus lewat {n} -> {m}")
                if m not in state:
                    dfs(m)
            state[n] = 2
        for n in self.g:
            if n not in state:
                dfs(n)

    def test_lighter_auto_params(self):
        auto = [n for n in self.g if n.endswith(" AUTO") or n in ("💫 AUTO MODE", "💫 FALLBACK")]
        self.assertEqual(len(auto), 10)
        for n in auto:
            self.assertEqual((self.g[n]["interval"], self.g[n]["timeout"]), (600, 3000), n)
            if self.g[n]["type"] == "url-test":
                self.assertEqual(self.g[n]["tolerance"], 100, n)
        for p in self.cfg["proxy-providers"].values():
            self.assertEqual(p["health-check"]["interval"], 1800)

    def test_otherwise_identical_to_v20(self):
        a, b = dict(self.v20), dict(self.cfg)
        for k in ("proxy-groups", "proxy-providers"):
            a.pop(k), b.pop(k)
        self.assertEqual(a, b)
        self.assertEqual(sorted(self.g), sorted(x["name"] for x in self.v20["proxy-groups"]))

    def test_validates_clean_all_platforms(self):
        text = h.read_text(os.path.join(h.TEMPLATE_DIR, "config_v2.1.yaml"))
        for plat in h.PLATFORMS:
            cfg, _ = h.build_config(text, plat)
            self.assertEqual([m for lv, m in h.validate_config(cfg, plat) if lv == "ERR" and "file tidak ada" not in m], [], plat)


if __name__ == "__main__":
    unittest.main()
