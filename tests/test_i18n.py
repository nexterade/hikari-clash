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


if __name__ == "__main__":
    unittest.main()
