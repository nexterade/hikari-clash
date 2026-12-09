"""Tes v0.14: template v2.0 (satu config untuk semua operator) di generator dan Box install."""
import builtins
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import boxutil as bx               # noqa: E402
import hikari_converter as h       # noqa: E402
import yaml                        # noqa: E402

VLESS = ("vless://11111111-2222-3333-4444-555555555555@example.com:443?security=tls&type=ws&host=example.com"
         "&path=%2Fws&sni=example.com#Singapore")
OPS = ("byu", "telkomsel", "xl", "axis", "smartfren", "three", "indosat", "other")


class Base(unittest.TestCase):
    def setUp(self):
        self._saved = (h.BASE_DIR, h.SETTINGS_PATH)
        self._tmp = tempfile.TemporaryDirectory()
        h.BASE_DIR = os.path.join(self._tmp.name, "hasil")
        h.SETTINGS_PATH = os.path.join(self._tmp.name, "settings.json")
        os.makedirs(h.BASE_DIR)

    def tearDown(self):
        h.BASE_DIR, h.SETTINGS_PATH = self._saved
        self._tmp.cleanup()

    def out(self, plat):
        return os.path.join(h.BASE_DIR, h.PLATFORMS[plat]["out"])

    def gen(self, plat="box", operator="xl", target="active.yaml", **kw):
        res = h.setup_full_config([h.convert_line(VLESS)], target, plat, operator=operator, **kw)
        self.assertIsNone(res[3], res)
        return res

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


class Template(Base):
    def test_v20_is_latest_master_and_multi(self):
        masters = [os.path.basename(p) for p in h.list_master_templates()]
        self.assertIn("config_v2.0.yaml", masters)
        self.assertEqual(masters[-1], "config_v2.1.yaml")
        self.assertTrue(h.template_is_multi())
        self.assertFalse(h.template_is_multi(os.path.join(h.TEMPLATE_DIR, "config_v1.3.yaml")))
        self.assertEqual(h.template_version(h.find_template()), "2.1")

    def test_operator_groups_and_providers(self):
        cfg = h.load_template_cfg(os.path.join(h.TEMPLATE_DIR, "config_v2.0.yaml"))
        groups = {g["name"]: g for g in cfg["proxy-groups"]}
        self.assertEqual(len(cfg["proxy-providers"]), 2 * len(OPS) + 2)           # Active+Trial per operator, + Free + Keyring
        self.assertEqual(len([n for n in groups if n.startswith("🪲 ") and n != "🪲 OPERATOR"]), len(OPS))
        self.assertEqual(len(groups["🪲 OPERATOR"]["proxies"]), len(OPS))
        self.assertIn("🪲 OPERATOR", groups["🧩 INJECT"]["proxies"])
        for op in OPS:
            self.assertIn(f"./proxy/{op}/active.yaml", [p["path"] for p in cfg["proxy-providers"].values()])
        self.assertNotIn("🗳️ Active", cfg["proxy-providers"])                       # provider umum dihapus
        for g in ("💫 AUTO MODE", "💫 FALLBACK", "🗳️ PROXY LIST"):
            self.assertEqual(len(groups[g]["use"]), 2 * len(OPS), g)

    def test_no_emoji_clash_with_group_names(self):
        cfg = h.load_template_cfg(os.path.join(h.TEMPLATE_DIR, "config_v2.0.yaml"))
        used = " ".join(str(g["name"]).split(" ")[0] for g in cfg["proxy-groups"])
        for e in h.DEFAULT_EMOJIS:
            if e != "🐬":
                self.assertNotIn(e, used)


class Generate(Base):
    def test_all_platforms_single_config_and_all_provider_files(self):
        for plat in h.PLATFORMS:
            _, notes, issues, error = h.setup_full_config([h.convert_line(VLESS)], "active.yaml", plat, operator="xl")
            self.assertIsNone(error, plat)
            self.assertEqual([m for lv, m in issues if lv == "ERR"], [], (plat, issues))
            self.assertTrue(any("multi-operator" in n for n in notes))
            out, pdir = self.out(plat), h.PLATFORMS[plat]["proxy_dir"]
            self.assertTrue(os.path.isfile(os.path.join(out, "config.yaml")))
            self.assertFalse(os.path.exists(os.path.join(out, "xl.yaml")))
            for op in OPS:
                for f in ("active.yaml", "trial.yaml"):
                    self.assertTrue(os.path.isfile(os.path.join(out, pdir, op, f)), (plat, op, f))
            self.assertTrue(os.path.isfile(os.path.join(out, pdir, "free.yaml")))
            self.assertTrue(os.path.isfile(os.path.join(out, pdir, "subs.yaml")))

    def test_nodes_land_in_chosen_operator_and_others_survive(self):
        self.gen("nikki", "xl")
        self.gen("nikki", "byu")                                     # operator lain tidak menghapus node xl
        d = os.path.join(self.out("nikki"), "proxy")
        self.assertEqual(len(h.load_provider_nodes(os.path.join(d, "xl", "active.yaml"))), 1)
        self.assertEqual(len(h.load_provider_nodes(os.path.join(d, "byu", "active.yaml"))), 1)
        self.assertEqual(h.load_provider_nodes(os.path.join(d, "indosat", "active.yaml")), [])
        cfg = yaml.safe_load(h.read_text(os.path.join(self.out("nikki"), "config.yaml")))
        self.assertEqual(cfg["proxy-providers"]["🗳️ XL AXIATA Active"]["path"], "/etc/nikki/run/proxy/xl/active.yaml")

    def test_without_operator_uses_other(self):
        self.gen("box", None)
        self.assertEqual(len(h.load_provider_nodes(os.path.join(self.out("box"), "proxy", "other", "active.yaml"))), 1)

    def test_unknown_operator_rejected(self):
        res = h.setup_full_config([h.convert_line(VLESS)], "active.yaml", "box", operator="my-isp")
        self.assertIn("tidak ada di template", res[3])

    def test_isp_profile_not_derived_from_operator(self):
        self.gen("nikki", "xl", isp="xl")
        cfg = yaml.safe_load(h.read_text(os.path.join(self.out("nikki"), "config.yaml")))
        self.assertNotIn("112.215.203.254", cfg["dns"]["default-nameserver"])
        self.assertNotIn("112.215.203.254", cfg["dns"]["proxy-server-nameserver"])

    def test_regenerate_sources_per_operator(self):
        self.gen("nikki", "telkomsel")
        labels = [lab for lab, *_ in h.stored_node_sources()]
        self.assertTrue(any(lab.endswith("telkomsel/active.yaml") for lab in labels), labels)


class AskOperator(Base):
    def test_multi_has_no_custom_name(self):
        out = self.run_flow(lambda: self.assertEqual(h._ask_operator(), "smartfren"), ["my-isp", "9", "3"])
        self.assertNotIn("Lainnya", out)
        self.assertIn("proxy/xl/", out)
        self.assertIn("tidak ada di template", out)
        self.assertIn("Nomor di luar daftar", out)

    def test_legacy_template_keeps_custom_name(self):
        old = h.TEMPLATE_GLOB
        h.TEMPLATE_GLOB = "config_v1.*.yaml"
        try:
            out = self.run_flow(lambda: self.assertEqual(h._ask_operator(), "my-isp"), ["9", "My Isp"])
        finally:
            h.TEMPLATE_GLOB = old
        self.assertIn("Lainnya", out)


class BoxInstall(Base):
    def test_plan_keeps_other_operators_files_on_device(self):
        self.gen("box", "xl")
        src = self.out("box")
        dev = os.path.join(self._tmp.name, "dev")
        info = {"clash_dir": dev + "/clash", "provide_path": dev + "/clash/proxy"}
        os.makedirs(info["provide_path"] + "/byu")
        with open(info["provide_path"] + "/byu/active.yaml", "w") as f:
            f.write("proxies: [{name: dari-perangkat}]\n")
        ok, log = bx.run_steps(bx.plan_install(src, "xl", info, cfg_name="config.yaml", all_operators=True))
        self.assertTrue(ok, log)
        self.assertTrue(os.path.isfile(dev + "/clash/config.yaml"))
        self.assertIn("dari-perangkat", h.read_text(info["provide_path"] + "/byu/active.yaml"))   # tidak ditimpa file kosong
        for op in OPS:
            self.assertTrue(os.path.isfile(f"{info['provide_path']}/{op}/trial.yaml"), op)
        self.assertIn("Singapore", h.read_text(info["provide_path"] + "/xl/active.yaml"))        # operator terpilih disalin

    def test_install_flow_detects_multi_config(self):
        self.gen("box", "xl")
        self.assertTrue(h._cfg_is_multi(os.path.join(self.out("box"), "config.yaml")))


if __name__ == "__main__":
    unittest.main()
