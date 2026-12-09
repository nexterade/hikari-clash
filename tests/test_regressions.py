"""Regresi layar status: menu 3 (Check Status) dan Misc → Info Lingkungan tidak boleh crash (0.15.1: KeyError 'emojis')."""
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


class StatusScreens(unittest.TestCase):
    def setUp(self):
        self._saved = (h.BASE_DIR, h.SETTINGS_PATH, h.EMOJI_PATH, builtins.input)
        self._tmp = tempfile.TemporaryDirectory()
        h.BASE_DIR = os.path.join(self._tmp.name, "hasil")
        h.SETTINGS_PATH = os.path.join(self._tmp.name, "settings.json")
        h.EMOJI_PATH = os.path.join(self._tmp.name, "emoji.json")
        os.makedirs(h.BASE_DIR)
        builtins.input = lambda prompt="": ""

    def tearDown(self):
        h.BASE_DIR, h.SETTINGS_PATH, h.EMOJI_PATH, builtins.input = self._saved
        self._tmp.cleanup()

    def run_screen(self, fn):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn()
        return buf.getvalue()

    def test_check_status_shows_emoji_methods(self):
        out = self.run_screen(h.feature_check_status)
        self.assertIn("emoji node", out)
        self.assertIn(f"({len(h.DEFAULT_EMOJI_MAP)} metode)", out)

    def test_misc_info_shows_emoji_methods(self):
        out = self.run_screen(h.feature_misc_info)
        self.assertIn(f"({len(h.DEFAULT_EMOJI_MAP)} metode)", out)

    def test_check_status_with_old_emoji_format_does_not_crash(self):
        with open(h.EMOJI_PATH, "w", encoding="utf-8") as f:
            f.write('{"enabled": true, "emojis": ["🌠", "🌌"]}')
        out = self.run_screen(h.feature_check_status)
        self.assertIn("format lama", out)

    def test_ensure_emoji_file_writes_methods_format(self):
        h.ensure_emoji_file()
        import json
        with open(h.EMOJI_PATH, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["methods"], h.DEFAULT_EMOJI_MAP)
        self.assertNotIn("emojis", data)


if __name__ == "__main__":
    unittest.main()
