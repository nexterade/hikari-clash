"""Tes v0.17: input URI dari riwayat paste dan file .txt di menu URI ➜ Clash."""
import base64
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

V = "vless://11111111-2222-3333-4444-555555555555@{0}:443?security=tls&type=ws&host={0}&path=%2Fws&sni={0}#{1}"
A, B, C3 = V.format("a.example", "Alpha"), V.format("b.example", "Bravo"), V.format("c.example", "Charlie")


class Base(unittest.TestCase):
    def setUp(self):
        self._saved = (h.BASE_DIR, h.SETTINGS_PATH, builtins.input, h.time.sleep)
        self._tmp = tempfile.TemporaryDirectory()
        h.BASE_DIR = os.path.join(self._tmp.name, "hasil")
        h.SETTINGS_PATH = os.path.join(self._tmp.name, "settings.json")
        os.makedirs(h.BASE_DIR)
        h.time.sleep = lambda *_: None

    def tearDown(self):
        h.BASE_DIR, h.SETTINGS_PATH, builtins.input, h.time.sleep = self._saved
        self._tmp.cleanup()

    def write(self, name, text):
        p = os.path.join(self._tmp.name, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_fn(self, fn, inputs):
        it = iter(inputs)

        def fake_input(prompt=""):
            try:
                return next(it)
            except StopIteration:
                raise EOFError
        builtins.input = fake_input
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            result = fn()
        return result, buf.getvalue()


class History(Base):
    def test_save_creates_txt_with_only_links(self):
        p = h.uri_history_save([A, "", "catatan bukan link", B])
        self.assertEqual(h.read_text(p), A + "\n" + B + "\n")
        self.assertEqual(len(h.uri_history_list()), 1)

    def test_save_without_links_does_nothing(self):
        self.assertIsNone(h.uri_history_save(["", "abc"]))
        self.assertEqual(h.uri_history_list(), [])

    def test_same_content_is_deduped_and_moves_to_newest(self):
        p1 = h.uri_history_save([A])
        p2 = h.uri_history_save([B])
        self.assertEqual(h.uri_history_list()[0][0], p2)
        self.assertEqual(h.uri_history_save([A]), p1)
        self.assertEqual(len(h.uri_history_list()), 2)
        self.assertEqual(h.uri_history_list()[0][0], p1)

    def test_history_is_pruned_to_max(self):
        for i in range(h.MAX_URI_HISTORY + 5):
            h.uri_history_save([V.format(f"n{i}.example", f"N{i}")])
        items = h.uri_history_list()
        self.assertEqual(len(items), h.MAX_URI_HISTORY)
        self.assertIn("n%d.example" % (h.MAX_URI_HISTORY + 4), h.read_text(items[0][0]))

    def test_unwritable_dir_does_not_crash(self):
        open(os.path.join(h.BASE_DIR, h.URI_HISTORY_DIR), "w").close()       # file menghalangi folder
        self.assertIsNone(h.uri_history_save([A]))


class ReadFile(Base):
    def test_lines_comments_and_foreign_lines(self):
        p = self.write("x.txt", f"# daftar\n\n{A}\ncatatan\n  {B}  \n")
        self.assertEqual(h.read_uri_file(p), ([A, B], 1))

    def test_quotes_tilde_and_bom(self):
        p = self.write("bom.txt", "﻿" + A + "\n")
        self.assertEqual(h.read_uri_file(f"'{p}'")[0], [A])

    def test_base64_subscription_blob(self):
        blob = base64.b64encode((A + "\n" + B + "\n").encode()).decode()
        p = self.write("sub.txt", blob)
        self.assertEqual(h.read_uri_file(p)[0], [A, B])

    def test_missing_and_too_big(self):
        with self.assertRaises(FileNotFoundError):
            h.read_uri_file(os.path.join(self._tmp.name, "tidak-ada.txt"))
        p = self.write("big.txt", A)
        old = h.MAX_URI_FILE
        h.MAX_URI_FILE = 5
        try:
            with self.assertRaises(ValueError):
                h.read_uri_file(p)
        finally:
            h.MAX_URI_FILE = old


class Collect(Base):
    def collect(self, inputs):
        return self.run_fn(lambda: h._collect_uri_lines(["Paste."]), inputs)

    def test_plain_paste_still_works(self):
        lines, out = self.collect([A, B, ""])
        self.assertEqual(lines, [A, B])
        self.assertIn("terakhir", out)                       # petunjuk ditampilkan

    def test_batal(self):
        self.assertIsNone(self.collect([A, "batal"])[0])

    def test_terakhir_loads_newest_history(self):
        h.uri_history_save([A])
        h.uri_history_save([B, C3])
        lines, _ = self.collect(["terakhir", ""])
        self.assertEqual(lines, [B, C3])

    def test_terakhir_without_history_warns_and_keeps_reading(self):
        lines, out = self.collect(["terakhir", A, ""])
        self.assertEqual(lines, [A])
        self.assertIn("Belum ada riwayat", out)

    def test_riwayat_picks_by_number(self):
        h.uri_history_save([A])
        h.uri_history_save([B])
        lines, out = self.collect(["riwayat", "2", ""])          # nomor 2 = yang lebih lama
        self.assertEqual(lines, [A])
        self.assertIn("1 link", out)
        self.assertIn("Alpha", out)

    def test_riwayat_cancel_with_enter(self):
        h.uri_history_save([A])
        lines, _ = self.collect(["riwayat", "", B, ""])
        self.assertEqual(lines, [B])

    def test_file_path_is_expanded_inline_and_combined(self):
        p = self.write("daftar.txt", f"{A}\n{B}\n")
        lines, out = self.collect([C3, p, ""])
        self.assertEqual(lines, [C3, A, B])
        self.assertIn("2 link dari daftar.txt", out)

    def test_missing_txt_path_reports_error(self):
        lines, out = self.collect([os.path.join(self._tmp.name, "hilang.txt"), A, ""])
        self.assertEqual(lines, [A])
        self.assertIn("Gagal baca file", out)

    def test_txt_without_links_warns(self):
        p = self.write("kosong.txt", "halo\ndunia\n")
        lines, out = self.collect([p, ""])
        self.assertEqual(lines, [])
        self.assertIn("Tidak ada link", out)

    def test_uri_with_txt_in_it_is_not_treated_as_path(self):
        u = V.format("a.example", "file.txt")                  # nama node berakhiran .txt
        self.assertEqual(self.collect([u, ""])[0], [u])


class Flow(Base):
    def test_convert_saves_history_and_reuses_it(self):
        captured = []
        old = h._generate_and_report
        h._generate_and_report = lambda proxies, n_emoji: captured.append([p["name"] for p in proxies])
        try:
            self.run_fn(h.feature_convert_to_clash, [A, B, "", "l"])
            self.assertEqual(len(h.uri_history_list()), 1)
            self.run_fn(h.feature_convert_to_clash, ["terakhir", "", "l"])               # tanpa paste ulang
            self.run_fn(h.feature_convert_to_clash, [self.write("u.txt", C3 + "\n"), "", "l"])
        finally:
            h._generate_and_report = old
        self.assertEqual(len(captured), 3)
        self.assertEqual(len(captured[0]), 2)
        self.assertEqual(captured[1], captured[0])
        self.assertEqual(len(captured[2]), 1)
        self.assertEqual(len(h.uri_history_list()), 2)                                   # A+B (dedupe) dan C

    def test_final_list_after_delete_is_saved(self):
        old = h._generate_and_report
        h._generate_and_report = lambda *a, **k: None
        try:
            self.run_fn(h.feature_convert_to_clash, [A, B, "", "h", "1", "l"])
        finally:
            h._generate_and_report = old
        bodies = sorted(h.read_text(p) for p, _ in h.uri_history_list())
        self.assertEqual(bodies, sorted([A + "\n" + B + "\n", B + "\n"]))


if __name__ == "__main__":
    unittest.main()
