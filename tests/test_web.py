import io
import json
import os
import sys
import unittest
import zipfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "web")]

import bridge  # noqa: E402

LINK = ("vless://00000000-0000-0000-0000-000000000000@example.com:443"
        "?security=tls&sni=example.com&type=ws&host=example.com&path=%2Fws#Sample")


class WebBridge(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "template", "config_v2.2.yaml"), encoding="utf-8") as f:
            self.tpl = f.read()

    def test_modes_on_all_platforms(self):
        for platform in ("box", "nikki", "openclash"):
            for mode, count in (("lean", 2), ("merged", 1), ("full", 2)):
                r = bridge.convert(LINK, self.tpl, platform, json.dumps({"providers": mode, "sni": "bug.test"}))
                self.assertEqual(len(r["files"]), count, (platform, mode))
                self.assertIn("bug.test", "".join(r["files"].values()))
                self.assertFalse([i for i in r["issues"] if i.startswith("ERR")], (platform, mode, r["issues"]))

    def test_rules_port_and_zip(self):
        r = bridge.convert(LINK, self.tpl, "box", json.dumps({"rules": "none", "mixed-port": "7000"}))
        cfg = yaml.safe_load(r["files"]["config.yaml"])
        self.assertNotIn("rule-providers", cfg)
        self.assertEqual(cfg["mixed-port"], 7000)
        data = bridge.make_zip(json.dumps(r["files"]))
        self.assertIn("proxy/other/active.yaml", zipfile.ZipFile(io.BytesIO(data)).namelist())
