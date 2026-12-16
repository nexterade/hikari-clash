"""Bahasa antarmuka: kunci id/en harus sama, fallback aman, pilihan bahasa tersimpan (0.24.0)."""
import builtins
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n                    # noqa: E402
import hikari_converter as h   # noqa: E402

PH = re.compile(r"\{(\w+)\}")


class Catalog(unittest.TestCase):
    def test_same_keys_in_both_languages(self):
        a, b = set(i18n.MESSAGES["id"]), set(i18n.MESSAGES["en"])
        self.assertEqual(a - b, set(), "kunci ada di id tapi belum di en")
        self.assertEqual(b - a, set(), "kunci ada di en tapi belum di id")

    def test_same_placeholders(self):
        for k, idv in i18n.MESSAGES["id"].items():
            self.assertEqual(sorted(PH.findall(idv)), sorted(PH.findall(i18n.MESSAGES["en"][k])), k)

    def test_no_empty_texts(self):
        for lang, d in i18n.MESSAGES.items():
            for k, v in d.items():
                self.assertTrue(v.strip(), f"{lang}:{k} kosong")


class Lookup(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.pop("HIKARI_LANG", None)
        i18n.set_lang("id")

    def tearDown(self):
        i18n.set_lang("id")
        os.environ.pop("HIKARI_LANG", None)
        if self._env is not None:
            os.environ["HIKARI_LANG"] = self._env

    def test_default_is_indonesian_and_switch_works(self):
        self.assertEqual(i18n.t("menu.invalid"), "Pilihan tidak valid.")
        i18n.set_lang("en")
        self.assertEqual(i18n.t("menu.invalid"), "Invalid choice.")

    def test_unknown_key_returns_key_and_missing_en_falls_back_to_id(self):
        self.assertEqual(i18n.t("tidak.ada"), "tidak.ada")
        i18n.MESSAGES["id"]["_tmp"] = "hanya id"
        try:
            i18n.set_lang("en")
            self.assertEqual(i18n.t("_tmp"), "hanya id")
        finally:
            del i18n.MESSAGES["id"]["_tmp"]

    def test_format_and_bad_format_never_crash(self):
        self.assertIn("XYZ", i18n.t("lang.current", name="XYZ"))
        self.assertTrue(i18n.t("lang.current"))           # argumen kurang -> teks mentah, bukan KeyError

    def test_normalize(self):
        self.assertEqual(i18n.normalize("EN"), "en")
        self.assertEqual(i18n.normalize("en_US.UTF-8"), "en")
        self.assertEqual(i18n.normalize(" id "), "id")
        self.assertIsNone(i18n.normalize("fr"))
        self.assertIsNone(i18n.normalize(None))
        self.assertIsNone(i18n.normalize(5))
        i18n.set_lang("zz")
        self.assertEqual(i18n.get_lang(), "id")           # kode tak valid diabaikan

    def test_init_priority_env_over_saved_over_default(self):
        self.assertEqual(i18n.init(None), "id")
        self.assertEqual(i18n.init("en"), "en")
        os.environ["HIKARI_LANG"] = "id"
        self.assertEqual(i18n.init("en"), "id")
        os.environ["HIKARI_LANG"] = "xx"                  # env tak valid -> pakai tersimpan
        self.assertEqual(i18n.init("en"), "en")


class Settings(unittest.TestCase):
    def setUp(self):
        self._saved = (h.SETTINGS_PATH, builtins.input)
        self._tmp = tempfile.TemporaryDirectory()
        h.SETTINGS_PATH = os.path.join(self._tmp.name, "settings.json")
        self._env = os.environ.pop("HIKARI_LANG", None)
        i18n.set_lang("id")

    def tearDown(self):
        h.SETTINGS_PATH, builtins.input = self._saved
        i18n.set_lang("id")
        if self._env is not None:
            os.environ["HIKARI_LANG"] = self._env
        self._tmp.cleanup()

    def _pick(self, answer):
        builtins.input = lambda *_: answer
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_language_menu()
        return out.getvalue()

    def test_load_settings_lang_default_and_invalid(self):
        self.assertEqual(h.load_settings()["lang"], "")
        with open(h.SETTINGS_PATH, "w") as f:
            json.dump({"lang": "klingon"}, f)
        self.assertEqual(h.load_settings()["lang"], "")

    def test_language_menu_saves_and_switches(self):
        self._pick("2")
        self.assertEqual(i18n.get_lang(), "en")
        self.assertEqual(h.load_settings()["lang"], "en")
        self._pick("1")
        self.assertEqual(i18n.get_lang(), "id")
        self.assertEqual(h.load_settings()["lang"], "id")

    def test_language_menu_keeps_other_settings_keys(self):
        with open(h.SETTINGS_PATH, "w") as f:
            json.dump({"info": {"x": 1}, "isp": "none"}, f)
        self._pick("2")
        with open(h.SETTINGS_PATH) as f:
            data = json.load(f)
        self.assertEqual(data["info"], {"x": 1})
        self.assertEqual(data["lang"], "en")

    def test_env_wins_but_choice_is_saved(self):
        os.environ["HIKARI_LANG"] = "id"
        try:
            out = self._pick("2")
        finally:
            del os.environ["HIKARI_LANG"]
        self.assertEqual(i18n.get_lang(), "id")           # env menang untuk sesi ini
        self.assertEqual(h.load_settings()["lang"], "en")  # tapi pilihan tersimpan
        self.assertIn("HIKARI_LANG=id", out)

    def test_common_prompts_follow_language(self):
        i18n.set_lang("en")
        answers = iter(["zzz", "1"])
        builtins.input = lambda *_: next(answers)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(h.ask_choice("? ", ["1", "2"]), "1")
        self.assertIn("is not valid", out.getvalue())


class Tahap2(unittest.TestCase):
    """Layar Convert / Edit Configuration / Check Status (0.25.0)."""

    def tearDown(self):
        i18n.set_lang("id")

    def test_every_source_key_exists(self):
        with open(os.path.join(ROOT, "hikari_converter.py"), encoding="utf-8") as fh:
            src = fh.read()
        used = set(re.findall(r"_t\(\s*['\"]([a-z0-9_.\-]+[a-z0-9_\-])['\"]", src))
        used = {k for k in used if not k.endswith("_")}          # awalan dinamis, mis. "bg.lazy_" + mode
        missing = sorted(k for k in used if k not in i18n.MESSAGES["id"])
        self.assertEqual(missing, [], "kunci dipakai di kode tapi belum ada di katalog")

    def test_data_tables_have_translations(self):
        for k in h.DEFAULT_EMOJI_MAP:
            self.assertIn("em.l." + k, i18n.MESSAGES["en"], k)
        for key, _, _ in h.DNS_FIELDS:
            for suf in ("d", "h"):
                self.assertIn(f"dnsf.{key}.{suf}", i18n.MESSAGES["en"], key)
        for pid in h.ISP_PROFILES:
            self.assertIn("isp.label." + pid, i18n.MESSAGES["en"], pid)
        for f, _label, _h in h.BUG_FIELD_MENU:
            self.assertIn("bg.h." + f, i18n.MESSAGES["en"], f)
        for k in ("fast", "full"):
            self.assertIn("bg.lazy_" + k, i18n.MESSAGES["en"], k)
        for pid in h.PLATFORMS:
            self.assertIn("sg.hint." + pid, i18n.MESSAGES["en"], pid)
        import boxutil
        for k in boxutil.TOOL_CMDS:
            self.assertIn("bx.tool." + k, i18n.MESSAGES["en"], k)

    def test_misc_and_box_screens_in_english(self):
        i18n.set_lang("en")
        builtins.input = lambda *_: "0"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_misc_menu()
        text = out.getvalue()
        self.assertIn("Environment Info", text)
        self.assertIn("Node Cleanup", text)
        self.assertNotIn("Bersih-bersih Node", text)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_misc_clean()
        self.assertIn("Clean now", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_misc_info()
        self.assertIn("Script folder", out.getvalue())

    def test_isp_label_follows_language(self):
        i18n.set_lang("id")
        self.assertEqual(h._isp_label("none"), "Umum (tanpa DNS ISP)")
        i18n.set_lang("en")
        self.assertEqual(h._isp_label("none"), "General (no ISP DNS)")

    def test_edit_config_screen_in_english(self):
        i18n.set_lang("en")
        answers = iter(["0"])
        builtins.input = lambda *_: next(answers)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_edit_config()
        text = out.getvalue()
        self.assertIn("Change Template File", text)
        self.assertIn("Back to Main Menu", text)
        self.assertNotIn("Ganti File Template", text)

    def test_route_and_sniffer_screens_in_english(self):
        i18n.set_lang("en")
        builtins.input = lambda *_: "0"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            h.feature_misc_sniffer()
        text = out.getvalue()
        self.assertIn("Path Catcher", text)
        self.assertIn("(no nodes, everything DIRECT)", text)
        self.assertNotIn("Penangkap Path", text)

    def test_bugtest_pick_fields_in_english(self):
        i18n.set_lang("en")
        builtins.input = lambda *_: "0"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(h._bug_pick_fields())
        text = out.getvalue()
        self.assertIn("What to test", text)
        self.assertIn("replacement server domain/IP", text)

    def test_cancel_words_accepted_in_both_languages(self):
        for word in ("batal", "cancel"):
            builtins.input = lambda *_, w=word: w
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(h._collect_uri_lines(["x"]))


if __name__ == "__main__":
    unittest.main()
