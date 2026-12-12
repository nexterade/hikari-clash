"""Tes v0.18: Box disembunyikan di OpenWrt + paket .ipk NetStat."""
import builtins
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import hikari_converter as h   # noqa: E402

spec = importlib.util.spec_from_file_location("build_netstat_ipk", os.path.join(ROOT, "packaging", "openwrt", "build_netstat_ipk.py"))
bn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bn)


def run_with_input(fn, inputs):
    it = iter(inputs)

    def fake(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    saved = builtins.input
    builtins.input = fake
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                result = fn()
            except SystemExit:
                result = "exit"
    finally:
        builtins.input = saved
    return result, buf.getvalue()


class OpenwrtMode(unittest.TestCase):
    def setUp(self):
        self._saved = (h.is_openwrt, h.clear_screen, h.banner, h.ensure_emoji_file, h.migrate_legacy_layout,
                       h.load_emoji_cfg, h.prepare_dirs, h.feature_box_menu)
        h.clear_screen = lambda: None
        h.banner = lambda *a, **k: None

    def tearDown(self):
        (h.is_openwrt, h.clear_screen, h.banner, h.ensure_emoji_file, h.migrate_legacy_layout,
         h.load_emoji_cfg, h.prepare_dirs, h.feature_box_menu) = self._saved

    def test_android_keeps_box(self):
        h.is_openwrt = lambda root="/": False
        self.assertEqual(h.active_platforms(), ["box", "nikki", "openclash"])
        self.assertEqual(h.default_platform_key(), "b")

    def test_openwrt_hides_box(self):
        h.is_openwrt = lambda root="/": True
        self.assertEqual(h.active_platforms(), ["nikki", "openclash"])
        self.assertEqual([k for k, _, _ in h.platform_menu()], ["n", "o"])
        self.assertIn(h.default_platform_key(), ("n", "o"))

    def test_is_openwrt_reads_release_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(h.is_openwrt(d))
            os.makedirs(os.path.join(d, "etc"))
            open(os.path.join(d, "etc", "openwrt_release"), "w").close()
            self.assertTrue(h.is_openwrt(d))

    def test_ask_platform_rejects_box_and_accepts_nikki(self):
        h.is_openwrt = lambda root="/": True
        pid, out = run_with_input(h.ask_platform, ["b", "n"])
        self.assertEqual(pid, "nikki")
        self.assertNotIn("Box", out.split("tidak valid")[0])          # legenda tanpa Box
        self.assertIn("tidak valid", out)

    def test_ask_platform_all_excludes_box(self):
        h.is_openwrt = lambda root="/": True
        pids, _ = run_with_input(lambda: h.ask_platform(with_all=True), [""])
        self.assertEqual(pids, ["nikki", "openclash"])

    def test_android_ask_platform_default_box(self):
        h.is_openwrt = lambda root="/": False
        pid, out = run_with_input(h.ask_platform, [""])
        self.assertEqual(pid, "box")
        self.assertIn("Box", out)

    def _main(self, inputs):
        h.ensure_emoji_file = lambda: None
        h.migrate_legacy_layout = lambda: []
        h.load_emoji_cfg = lambda: None
        h.prepare_dirs = lambda: None
        called = []
        h.feature_box_menu = lambda: called.append(1)
        _, out = run_with_input(h.main, inputs)
        return called, out

    def test_main_menu_without_box_on_openwrt(self):
        h.is_openwrt = lambda root="/": True
        called, out = self._main(["6", "q"])
        self.assertNotIn("Box Utilities", out)
        self.assertEqual(called, [])                                   # "6" ditolak

    def test_main_menu_with_box_on_android(self):
        h.is_openwrt = lambda root="/": False
        called, out = self._main(["6", "q"])
        self.assertIn("Box Utilities", out)
        self.assertEqual(called, [1])

    def test_generate_output_menu_on_openwrt(self):
        h.is_openwrt = lambda root="/": True
        # hentikan setelah pilihan platform: jawaban "b" ditolak, lalu EOF mengakhiri
        _, out = run_with_input(lambda: h._generate_and_report([{"name": "x", "type": "vless"}]), ["b"])
        self.assertIn("Config for Nikki", out)
        self.assertNotIn("Config for Box", out)
        self.assertIn("tidak valid", out)


class NetstatIpk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.path = bn.build(cls._tmp.name, revision=2, mtime=1_700_000_000)
        outer = tarfile.open(cls.path, "r:gz")
        cls.outer = outer
        cls.ctl = tarfile.open(fileobj=io.BytesIO(outer.extractfile("./control.tar.gz").read()), mode="r:gz")
        cls.data = tarfile.open(fileobj=io.BytesIO(outer.extractfile("./data.tar.gz").read()), mode="r:gz")
        cls.control = cls.ctl.extractfile("./control").read().decode()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_name_arch_and_layout(self):
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
            ver = f.read().strip()
        self.assertEqual(os.path.basename(self.path), f"hikari-netstat_{ver}-2_aarch64_generic.ipk")
        self.assertEqual(sorted(self.outer.getnames()), ["./control.tar.gz", "./data.tar.gz", "./debian-binary"])
        self.assertIn("Architecture: aarch64_generic", self.control)
        self.assertIn(f"Version: {ver}-2", self.control)
        self.assertNotIn("Depends:", self.control)                     # binary static

    def test_files_and_modes(self):
        m = {x.name: x for x in self.data.getmembers() if x.isfile()}
        self.assertEqual(sorted(m), [
            "./etc/hikari-stats/stats.conf", "./etc/init.d/hikari-stats", "./usr/bin/hikari-stats",
            "./usr/share/luci/menu.d/luci-app-hikari-netstat.json",
            "./usr/share/rpcd/acl.d/luci-app-hikari-netstat.json",
            "./www/luci-static/resources/view/hikari-netstat/status.js"])
        self.assertEqual(m["./www/luci-static/resources/view/hikari-netstat/status.js"].mode, 0o644)
        self.assertEqual(m["./usr/bin/hikari-stats"].mode, 0o755)
        self.assertEqual(m["./etc/init.d/hikari-stats"].mode, 0o755)
        self.assertEqual(m["./etc/hikari-stats/stats.conf"].mode, 0o600)        # bisa berisi secret
        binary = self.data.extractfile("./usr/bin/hikari-stats").read()
        self.assertEqual(binary[:4], b"\x7fELF")
        self.assertEqual(binary[18:20], b"\xb7\x00")                            # e_machine = AArch64

    def test_conffiles_and_scripts(self):
        self.assertEqual(self.ctl.extractfile("./conffiles").read().decode().split(), ["/etc/hikari-stats/stats.conf"])
        for name in ("./postinst", "./prerm"):
            self.assertEqual(self.ctl.getmember(name).mode, 0o755)
            self.assertIn("IPKG_INSTROOT", self.ctl.extractfile(name).read().decode())

    def test_shell_scripts_parse(self):
        sh = shutil.which("sh")
        for name in ("./etc/init.d/hikari-stats", "./etc/hikari-stats/stats.conf"):
            text = self.data.extractfile(name).read()
            r = subprocess.run([sh, "-n"], input=text, capture_output=True)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
        for name in ("./postinst", "./prerm"):
            r = subprocess.run([sh, "-n"], input=self.ctl.extractfile(name).read(), capture_output=True)
            self.assertEqual(r.returncode, 0, (name, r.stderr))

    def test_init_script_passes_flags_the_binary_supports(self):
        init = self.data.extractfile("./etc/init.d/hikari-stats").read().decode()
        self.assertTrue(init.startswith("#!/bin/sh /etc/rc.common"))
        self.assertIn("USE_PROCD=1", init)
        with open(os.path.join(ROOT, "netstat", "src", "main.go"), encoding="utf-8") as f:
            src = f.read()
        for flag in ("api", "data", "listen", "tz", "interval", "flush", "wifi"):
            self.assertIn(f"-{flag}", init)                                   # dipakai init script
            self.assertRegex(src, r'flag\.\w+\("%s",' % flag)               # dan dikenal binary

    def test_config_sources_with_defaults(self):
        conf = self.data.extractfile("./etc/hikari-stats/stats.conf").read().decode()
        script = 'eval "$(cat)"; echo "$API|$LISTEN|$FLUSH|$DATA|$TZ_NAME"'
        r = subprocess.run([shutil.which("sh"), "-c", script], input=conf, capture_output=True, text=True)
        # LISTEN dan SECRET kosong = otomatis (IP LAN router:9199, secret dari config core yang berjalan)
        self.assertEqual(r.stdout.strip(), "http://127.0.0.1:9090||10m|/etc/hikari-stats/stats.json|Asia/Jakarta")
        r = subprocess.run([shutil.which("sh"), "-c", 'eval "$(cat)"; echo "[$SECRET][$LISTEN]"'], input=conf, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "[][]")

    def _init_fn(self, call, env=None, path_extra=None):
        """Jalankan fungsi init script di sh (di-source; hanya mendefinisikan fungsi)."""
        init = self.data.extractfile("./etc/init.d/hikari-stats").read().decode()
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "init.sh")
            with open(script, "w", encoding="utf-8") as f:
                f.write(init)
            e = dict(os.environ, **(env or {}))
            if path_extra:
                e["PATH"] = path_extra + os.pathsep + e["PATH"]
            r = subprocess.run([shutil.which("sh"), "-c", f'. "{script}"; {call}'], capture_output=True, text=True, env=e)
        return r.stdout.strip()

    def test_detect_secret_from_running_core_config(self):
        with tempfile.TemporaryDirectory() as d:
            nikki = os.path.join(d, "nikki.yaml")
            clash = os.path.join(d, "openclash.yaml")
            with open(nikki, "w", encoding="utf-8", newline="") as f:
                f.write("port: 7890\nexternal-controller: '[::]:9090'\nsecret: \"179220\"\r\n")
            with open(clash, "w", encoding="utf-8") as f:
                f.write("secret: 'abc'\n")
            both = f"{nikki} {clash}"
            self.assertEqual(self._init_fn("detect_secret", {"HIKARI_SECRET_FILES": both}), "179220")
            self.assertEqual(self._init_fn("detect_secret", {"HIKARI_SECRET_FILES": f"{d}/tidak-ada {clash}"}), "abc")
            self.assertEqual(self._init_fn("detect_secret", {"HIKARI_SECRET_FILES": f"{d}/tidak-ada"}), "")
            with open(nikki, "w", encoding="utf-8") as f:
                f.write("secret: ''\n")
            self.assertEqual(self._init_fn("detect_secret", {"HIKARI_SECRET_FILES": nikki}), "")

    def test_lan_ip_from_uci_with_loopback_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            uci = os.path.join(d, "uci")
            with open(uci, "w", encoding="utf-8") as f:
                f.write('#!/bin/sh\necho "192.168.3.1/24"\n')
            os.chmod(uci, 0o755)
            self.assertEqual(self._init_fn("lan_ip", path_extra=d), "192.168.3.1")
            with open(uci, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\nexit 1\n")
            self.assertEqual(self._init_fn("lan_ip", path_extra=d), "127.0.0.1")

    def test_luci_menu_acl_and_view(self):
        menu = json.loads(self.data.extractfile("./usr/share/luci/menu.d/luci-app-hikari-netstat.json").read())
        ent = menu["admin/services/hikari-netstat"]
        self.assertEqual(ent["action"], {"type": "view", "path": "hikari-netstat/status"})
        acl = json.loads(self.data.extractfile("./usr/share/rpcd/acl.d/luci-app-hikari-netstat.json").read())
        self.assertEqual(ent["depends"]["acl"], list(acl))                               # menu hanya muncul bila ACL ada
        self.assertEqual(acl["luci-app-hikari-netstat"]["read"]["file"], {"/etc/hikari-stats/stats.conf": ["read"]})
        js = self.data.extractfile("./www/luci-static/resources/view/hikari-netstat/status.js").read().decode()
        self.assertIn("'require view'", js)
        self.assertIn("view.extend", js)
        self.assertIn("9199", js)                                                       # port bawaan bila conf tak terbaca
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as d:
                f = os.path.join(d, "status.js")
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(js)
                r = subprocess.run(["node", "--check", f], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_postinst_refreshes_luci_and_url_hint(self):
        post = self.ctl.extractfile("./postinst").read().decode()
        self.assertIn("luci-indexcache", post)
        self.assertIn("rpcd reload", post)
        self.assertIn("Services > Hikari NetStat", post)

    def test_deterministic_and_custom_arch(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            a = bn.build(d1, mtime=5)
            b = bn.build(d2, mtime=5)
            with open(a, "rb") as fa, open(b, "rb") as fb:
                self.assertEqual(fa.read(), fb.read())
            c = bn.build(d1, mtime=5, arch="aarch64_cortex-a53")
            self.assertTrue(c.endswith("_aarch64_cortex-a53.ipk"))
        with self.assertRaises(ValueError):
            bn.build(self._tmp.name, arch="x/../y")
        with self.assertRaises(FileNotFoundError):
            bn.build(self._tmp.name, binary="/tidak/ada")


if __name__ == "__main__":
    unittest.main()
