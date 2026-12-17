"""Menu Misc > Install NetStat: deteksi arsitektur, pencarian paket, perintah kontrol (0.30.0)."""
import builtins
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n                    # noqa: E402
import boxutil as bx           # noqa: E402
import hikari_converter as h   # noqa: E402
import netstat_install as ns   # noqa: E402


class Pure(unittest.TestCase):
    def test_parse_opkg_arches_orders_by_priority(self):
        out = "arch all 1\narch noarch 1\narch aarch64_generic 10\narch aarch64_cortex-a53 20\n"
        self.assertEqual(ns.parse_opkg_arches(out), ["aarch64_cortex-a53", "aarch64_generic"])
        self.assertEqual(ns.parse_opkg_arches(""), [])

    def test_goarch_mapping(self):
        self.assertEqual(ns.goarch_for("aarch64"), ("arm64", ""))
        self.assertEqual(ns.goarch_for("armv7l"), ("arm", "7"))
        self.assertEqual(ns.goarch_for("x86_64"), ("amd64", ""))
        self.assertEqual(ns.goarch_for("mips", "mipsel_24kc"), ("mipsle", "softfloat"))
        self.assertEqual(ns.goarch_for("mips", "mips_24kc"), ("mips", "softfloat"))
        self.assertEqual(ns.goarch_for("riscv64"), (None, ""))

    def test_detect(self):
        t = ns.detect(True, False, "aarch64", ["aarch64_generic"])
        self.assertEqual((t["kind"], t["goarch"], t["opkg_arch"]), ("openwrt", "arm64", "aarch64_generic"))
        self.assertEqual(ns.detect(False, True, "aarch64")["kind"], "android")
        self.assertIsNone(ns.detect(False, False, "x86_64")["kind"])

    def test_binary_for(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "netstat", "bin"))
            self.assertIsNone(ns.binary_for(d, "arm64"))
            open(os.path.join(d, "netstat", "bin", "hikari-stats"), "w").close()
            open(os.path.join(d, "netstat", "bin", "hikari-stats-amd64"), "w").close()
            self.assertTrue(ns.binary_for(d, "arm64").endswith("hikari-stats"))
            self.assertTrue(ns.binary_for(d, "amd64").endswith("hikari-stats-amd64"))
            self.assertIsNone(ns.binary_for(d, "arm"))
            self.assertIsNone(ns.binary_for(d, None))

    def test_find_ipk_prefers_current_version_then_highest(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("hikari-netstat_0.28.0-1_aarch64_generic.ipk", "hikari-netstat_0.29.0-1_aarch64_generic.ipk",
                      "hikari-netstat_0.30.0-1_aarch64_generic.ipk", "hikari-netstat_0.31.0-1_mipsel_24kc.ipk"):
                open(os.path.join(d, n), "w").close()
            a = ["aarch64_cortex-a53", "aarch64_generic"]
            self.assertTrue(ns.find_ipk([d], a, "0.29.0").endswith("0.29.0-1_aarch64_generic.ipk"))
            self.assertTrue(ns.find_ipk([d], a).endswith("0.30.0-1_aarch64_generic.ipk"))
            self.assertIsNone(ns.find_ipk([d], ["x86_64"]))

    def test_control_cmds(self):
        self.assertEqual(ns.control_cmds("openwrt", "install", ipk="/tmp/a b.ipk"), ["opkg install '/tmp/a b.ipk'"])
        self.assertIn("/etc/init.d/hikari-stats restart", ns.control_cmds("openwrt", "restart")[0])
        a = ns.control_cmds("android", "stop")[0]
        self.assertIn("/data/adb/hikari-stats/stats-ctl.sh stop", a)
        inst = ns.control_cmds("android", "install", "/sdcard/Project/hikari-clash", root_path=bx.root_path)[0]
        self.assertEqual(inst, "sh /data/media/0/Project/hikari-clash/netstat/install.sh")
        self.assertIn("opkg remove hikari-netstat", ns.control_cmds("openwrt", "uninstall")[0])
        un = ns.control_cmds("android", "uninstall")[0]
        self.assertIn("stats-ctl.sh stop", un)
        self.assertIn("/data/adb/service.d/hikari-stats.sh", un)
        self.assertIn("rm -f", un)
        with self.assertRaises(ValueError):
            ns.control_cmds("openwrt", "install")
        with self.assertRaises(ValueError):
            ns.control_cmds("openwrt", "remove")

    def test_guard_when_not_installed(self):
        cmd = ns.control_cmds("android", "status")[0].replace(ns.ANDROID_DIR, "/nonexistent-hikari")
        r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True)
        self.assertEqual(r.returncode, 3)
        self.assertIn("belum terpasang", r.stdout)


class Menu(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.saved = (builtins.input, ns.RUNNER, h.is_openwrt, bx.is_android, bx.can_use_root, h.SCRIPT_DIR, bx.RUNNER)
        ns.RUNNER = self.runner
        i18n.set_lang("id")

    def tearDown(self):
        builtins.input, ns.RUNNER, h.is_openwrt, bx.is_android, bx.can_use_root, h.SCRIPT_DIR, bx.RUNNER = self.saved
        i18n.set_lang("id")

    def runner(self, kind, cmd, timeout):
        self.calls.append((kind, cmd))
        if "print-architecture" in cmd:
            return 0, "arch all 1\narch aarch64_generic 10"
        return 0, "ok-output"

    def run_menu(self, answers):
        it = iter(answers)
        builtins.input = lambda *_: next(it)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            h.feature_misc_netstat()
        return buf.getvalue()

    def openwrt(self):
        h.is_openwrt = lambda root="/": True
        bx.is_android = lambda: False
        self._machine = None

    def test_openwrt_status_start_stop(self):
        self.openwrt()
        import platform
        orig = platform.machine
        platform.machine = lambda: "aarch64"
        try:
            out = self.run_menu(["2", "", "3", "", "", "5", "", "", "0"])
        finally:
            platform.machine = orig
        self.assertIn("OpenWrt", out)
        cmds = [c for k, c in self.calls if "print-architecture" not in c]
        self.assertIn("/etc/init.d/hikari-stats status", cmds[0])
        self.assertIn("/etc/init.d/hikari-stats start", cmds[1])
        self.assertIn("/etc/init.d/hikari-stats stop", cmds[2])

    def test_openwrt_install_uses_found_ipk_and_asks_approval(self):
        self.openwrt()
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "VERSION"), "w").write("0.29.0\n")
            os.makedirs(os.path.join(d, "hasil", "ipk"))
            ipk = os.path.join(d, "hasil", "ipk", "hikari-netstat_0.29.0-1_aarch64_generic.ipk")
            open(ipk, "w").close()
            h.SCRIPT_DIR = d
            import platform
            orig = platform.machine
            platform.machine = lambda: "aarch64"
            try:
                self.run_menu(["1", "n", "", "0"])                 # tolak
                self.assertEqual([c for k, c in self.calls if "opkg install" in c], [])
                self.run_menu(["1", "y", "", "0"])                 # setuju
            finally:
                platform.machine = orig
        inst = [c for k, c in self.calls if "opkg install" in c]
        self.assertEqual(len(inst), 1)
        self.assertIn("hikari-netstat_0.29.0-1_aarch64_generic.ipk", inst[0])

    def test_openwrt_install_without_ipk_explains(self):
        self.openwrt()
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "VERSION"), "w").write("0.29.0\n")
            h.SCRIPT_DIR = d
            import platform
            orig = platform.machine
            platform.machine = lambda: "aarch64"
            try:
                out = self.run_menu(["1", "", "0"])
            finally:
                platform.machine = orig
        self.assertIn("build_netstat_ipk.py", out)
        self.assertEqual([c for k, c in self.calls if "opkg install" in c], [])

    def test_android_install_goes_through_root(self):
        h.is_openwrt = lambda root="/": False
        bx.is_android = lambda: True
        bx.can_use_root = lambda: True
        rooted = []
        bx.RUNNER = lambda cmd, timeout: (rooted.append(cmd) or (0, "ok"))
        ns.RUNNER = None
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "netstat"))
            for f in ("install.sh", "stats-ctl.sh", "stats.conf.example"):
                open(os.path.join(d, "netstat", f), "w").close()
            h.SCRIPT_DIR = d
            import platform
            orig = platform.machine
            platform.machine = lambda: "aarch64"
            try:
                out = self.run_menu(["1", "y", "", "4", "", "", "0"])
            finally:
                platform.machine = orig
        self.assertIn("Android", out)
        self.assertTrue(any(c.startswith("sh ") and c.endswith("netstat/install.sh") for c in rooted), rooted)
        self.assertTrue(any("stats-ctl.sh restart" in c for c in rooted), rooted)

    def test_openwrt_uninstall_default_is_no(self):
        self.openwrt()
        import platform
        orig = platform.machine
        platform.machine = lambda: "aarch64"
        try:
            self.run_menu(["6", "", "", "0"])          # Enter = tidak
            self.assertEqual([c for k, c in self.calls if "opkg remove" in c], [])
            self.run_menu(["6", "y", "", "0"])
        finally:
            platform.machine = orig
        self.assertEqual(len([c for k, c in self.calls if "opkg remove hikari-netstat" in c]), 1)

    def test_unsupported_platform(self):
        h.is_openwrt = lambda root="/": False
        bx.is_android = lambda: False
        out = self.run_menu([""])
        self.assertIn("hanya untuk Android", out)

    def test_english_screen(self):
        self.openwrt()
        i18n.set_lang("en")
        import platform
        orig = platform.machine
        platform.machine = lambda: "aarch64"
        try:
            out = self.run_menu(["0"])
        finally:
            platform.machine = orig
        self.assertIn("(install or update)", out)


if __name__ == "__main__":
    unittest.main()
