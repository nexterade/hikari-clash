"""Tes v0.16: pembuat paket OpenWrt (.ipk) — struktur, isi, dan paket hasil ekstrak masih bisa dimuat."""
import importlib.util
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("build_ipk", os.path.join(ROOT, "packaging", "openwrt", "build_ipk.py"))
bi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bi)

INSTALL = "./usr/lib/hikari-clash/"


def read_version():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


class Ipk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.path = bi.build(cls._tmp.name, revision=3, mtime=1_700_000_000)
        cls.outer = tarfile.open(cls.path, "r:gz")
        cls.control_tar = tarfile.open(fileobj=io.BytesIO(cls.outer.extractfile("./control.tar.gz").read()), mode="r:gz")
        cls.data_tar = tarfile.open(fileobj=io.BytesIO(cls.outer.extractfile("./data.tar.gz").read()), mode="r:gz")
        cls.names = [m.name for m in cls.data_tar.getmembers()]
        cls.control = cls.control_tar.extractfile("./control").read().decode()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_file_name_and_outer_layout(self):
        self.assertEqual(os.path.basename(self.path), f"hikari-clash_{read_version()}-3_all.ipk")
        self.assertEqual([m.name for m in self.outer.getmembers()], ["./debian-binary", "./data.tar.gz", "./control.tar.gz"])
        self.assertEqual(self.outer.extractfile("./debian-binary").read(), b"2.0\n")

    def test_control_fields(self):
        fields = dict(line.split(": ", 1) for line in self.control.splitlines() if ": " in line and not line.startswith(" "))
        self.assertEqual(fields["Package"], "hikari-clash")
        self.assertEqual(fields["Version"], f"{read_version()}-3")
        self.assertEqual(fields["Architecture"], "all")
        self.assertEqual(fields["Depends"], "python3, python3-yaml")
        total = sum(m.size for m in self.data_tar.getmembers() if m.isfile())
        self.assertEqual(int(fields["Installed-Size"]), -(-total // 1024))
        self.assertTrue(self.control.endswith("\n"))
        self.assertIn("\n Description", "\n" + self.control.replace("Description:", " Description"))   # field Description ada

    def test_control_scripts_and_conffiles(self):
        members = {m.name: m for m in self.control_tar.getmembers()}
        self.assertEqual(sorted(members), ["./conffiles", "./control", "./postinst", "./prerm"])
        self.assertEqual(members["./postinst"].mode, 0o755)
        self.assertEqual(members["./prerm"].mode, 0o755)
        self.assertEqual(self.control_tar.extractfile("./conffiles").read().decode().split(), ["/usr/lib/hikari-clash/emoji.json"])
        self.assertTrue(self.control_tar.extractfile("./postinst").read().startswith(b"#!/bin/sh"))
        for name in ("./postinst", "./prerm"):
            subprocess.run(["sh", "-n"], input=self.control_tar.extractfile(name).read(), check=True)   # sintaks shell valid

    def test_wrapper_is_executable_and_runs_converter(self):
        m = self.data_tar.getmember("./usr/bin/hikari-clash")
        self.assertEqual(m.mode, 0o755)
        body = self.data_tar.extractfile(m).read().decode()
        self.assertTrue(body.startswith("#!/bin/sh"))
        self.assertIn("cd /usr/lib/hikari-clash", body)
        self.assertIn('exec python3 hikari_converter.py "$@"', body)

    def test_ownership_is_root_and_paths_are_confined(self):
        for m in self.data_tar.getmembers():
            self.assertEqual((m.uid, m.gid, m.uname, m.gname), (0, 0, "root", "root"), m.name)
            self.assertTrue(m.name == "./usr" or m.name.startswith("./usr/"), m.name)
            self.assertNotIn("..", m.name)
            self.assertFalse(m.issym() or m.islnk(), m.name)

    def test_contents_include_runtime_and_exclude_dev_files(self):
        for rel in bi.RUNTIME_PY + bi.RUNTIME_FILES:
            self.assertIn(INSTALL + rel, self.names, rel)
        latest = sorted(n for n in os.listdir(os.path.join(ROOT, "template")) if n.startswith("config_v"))
        self.assertTrue(all(INSTALL + "template/" + n in self.names for n in latest))
        self.assertIn(INSTALL + "template/sniffer_only.yaml", self.names)
        self.assertTrue(any(n.startswith(INSTALL + "ruleset/") and n.endswith(".mrs") for n in self.names))
        for bad in ("tests/", "docs/", "icon/", "archive/", "netstat/", "hasil/", "__pycache__", "hc_test.py", "AUDIT.md",
                    "template/template.yaml", "settings.json", ".bak", ".pyc"):
            self.assertFalse(any(bad in n for n in self.names), bad)

    def test_deterministic_for_same_mtime(self):
        again = bi.build(tempfile.mkdtemp(dir=self._tmp.name), revision=3, mtime=1_700_000_000)
        with open(self.path, "rb") as a, open(again, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_missing_required_file_is_reported(self):
        with tempfile.TemporaryDirectory() as empty:
            with open(os.path.join(empty, "VERSION"), "w") as f:
                f.write("0.0.1\n")
            with self.assertRaises(FileNotFoundError):
                bi.build(os.path.join(empty, "out"), root=empty)

    def test_extracted_package_modules_import(self):
        with tempfile.TemporaryDirectory() as root:
            self.data_tar.extractall(root, filter="data")
            app = os.path.join(root, "usr", "lib", "hikari-clash")
            code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True\n"
                    "import hikari_converter as h\n"
                    "for m in ('banner','i18n','boxutil','bugtest','httpcatch','mrs_codec','nodeclean','nodetest','routetest','sniffer','sub2yaml','sysinfo'):\n"
                    "    __import__(m)\n"
                    "assert h.find_template() and h.find_template().startswith(sys.argv[1]), h.find_template()\n"
                    "print('ok')")
            r = subprocess.run([sys.executable, "-I", "-c", code, app], capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"), r.stderr)


if __name__ == "__main__":
    unittest.main()
