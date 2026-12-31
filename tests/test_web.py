import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "web")]

import bridge  # noqa: E402

LINK = ("vless://00000000-0000-0000-0000-000000000000@example.com:443"
        "?security=tls&sni=example.com&type=ws&host=example.com&path=%2Fws#Sample")


class WebBridge(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "template", "config_v2.2.yaml"), encoding="utf-8") as f:
            self.tpl = f.read()

    def test_all_platforms(self):
        for platform in ("box", "nikki", "openclash"):
            r = bridge.convert(LINK + "\n" + LINK + "\nbad://x", self.tpl, platform, "bug.test", "h.test")
            self.assertEqual(r["count"], 2, platform)
            self.assertEqual(len(r["errors"]), 1)
            self.assertIn("bug.test", r["provider"])
            self.assertIn("h.test", r["provider"])
            self.assertIn("proxy-groups", r["config"])
            self.assertFalse([i for i in r["issues"] if i.startswith("ERR")])
