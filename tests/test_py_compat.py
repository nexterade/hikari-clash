"""Semua modul harus bisa dikompilasi Python lama (OpenWrt 24.10 memakai Python 3.11; f-string bersarang 3.12+ gagal di sana)."""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _old_pythons():
    found = []
    for v in ("3.8", "3.9", "3.10", "3.11"):
        p = shutil.which("python" + v)
        if p:
            found.append(p)
    return found


class OldPython(unittest.TestCase):
    def test_modules_compile_on_old_python(self):
        olds = _old_pythons()
        if not olds:
            self.skipTest("tidak ada Python < 3.12 di mesin ini")
        files = sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "packaging", "openwrt", "*.py")))
        code = ("import sys\nfor f in sys.argv[1:]:\n    compile(open(f, encoding='utf-8').read(), f, 'exec')\n")
        for py in olds:
            r = subprocess.run([py, "-c", code] + files, capture_output=True, text=True, cwd=tempfile.gettempdir())
            self.assertEqual(r.returncode, 0, f"{py}: {r.stderr[-400:]}")

    def test_no_nested_same_quote_fstring_hint(self):
        """Cadangan bila Python lama tidak ada: f-string yang memanggil fungsi dengan f-string bersarang bertanda kutip sama."""
        import re
        bad = re.compile(r'''f"[^"\n]*\{[^}"\n]*\bf"''')
        for f in glob.glob(os.path.join(ROOT, "*.py")):
            for n, line in enumerate(open(f, encoding="utf-8"), 1):
                if line.lstrip().startswith("#"):
                    continue
                self.assertIsNone(bad.search(line), f"{os.path.basename(f)}:{n}")


if __name__ == "__main__":
    unittest.main()
