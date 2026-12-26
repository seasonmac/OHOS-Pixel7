"""Offline lifecycle and permission checks for the foreground-only GNSS HAP."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
GNSS = TOOLS / "gnss"


class GnssHap(unittest.TestCase):
    def test_foreground_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / "main"
            shutil.copytree(TOOLS / "devprobe/app/entry/src/main", main)
            subprocess.run([sys.executable, GNSS / "prepare_hap.py", main], check=True)
            permissions = json.loads((main / "module.json5").read_text())["module"]["requestPermissions"]
            self.assertEqual([p["name"] for p in permissions],
                             ["ohos.permission.APPROXIMATELY_LOCATION", "ohos.permission.LOCATION"])
            for p in permissions:
                self.assertEqual(p["usedScene"], {"abilities": ["EntryAbility"], "when": "inuse"})
            page = (main / "ets/pages/Index.ets").read_text()
            self.assertEqual(page, (GNSS / "Gnss.ets").read_text())
            self.assertNotRegex(page, r"\b(latitude|longitude|satelliteIds|nmea)\b")

    def test_foreground_lifecycle(self):
        if not shutil.which("node") or subprocess.call([
            "node", "-e", "process.exit(require('node:module').stripTypeScriptTypes ? 0 : 1)"
        ]):
            self.skipTest("Node with TypeScript stripping (22.13+) required")
        subprocess.run(["node", GNSS / "test_hap.cjs"], check=True)
