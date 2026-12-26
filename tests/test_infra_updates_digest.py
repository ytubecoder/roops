"""infra-updates digest.py: the hold is counted per version, and stalled auto-updates show."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DIGEST = Path(__file__).resolve().parent.parent / "loops.d" / "infra-updates" / "digest.py"
HOSTS = ("pve1", "firstparty", "thirdparty", "ntp", "media", "evilempire", "rustcombat")


class TestDigest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.seen = {}
        for host in HOSTS:
            self.write(f"{host}.txt", "LISTAGE 0\nKERNEL 6.1 6.1\nAUTOUPD 0\n")
        self.write("haos.txt", "### ha os info\nversion: 1\nversion_latest: 1\n")

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(text)

    def pve(self, version):
        self.write("pve1.txt", f"LISTAGE 0\nKERNEL 7 7\nAUTOUPD none\nUPG k|1|{version}|http://download.proxmox.com/x\n")

    def run_on(self, day):
        prev, new = os.path.join(self.dir, "prev"), os.path.join(self.dir, "new")
        with open(prev, "w") as f:
            json.dump(self.seen, f)
        r = subprocess.run(
            [sys.executable, str(DIGEST), self.dir, "--first-seen", prev, "--first-seen-out", new,
             "--now", f"{day}T00:00:00+00:00"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(new) as f:
            self.seen = json.load(f)
        return r.stdout

    def test_quiet_estate_prints_nothing(self):
        self.assertEqual(self.run_on("2026-12-01"), "")

    def test_a_new_version_restarts_the_hold(self):
        self.pve("2.0")
        self.assertIn("wait(7d) | seen 2026-11-14 | 0", self.run_on("2026-11-14"))
        self.assertIn("ready | seen 2026-11-14 | 7", self.run_on("2026-11-21"))
        self.pve("2.1")
        out = self.run_on("2026-12-22")
        self.assertIn("wait(7d) | seen 2026-12-22 | 0", out)
        self.assertIn("ready=0", out)

    def test_an_unreachable_day_keeps_the_date(self):
        self.pve("2.0")
        self.run_on("2026-12-01")
        self.write("pve1.txt", "UNREACHABLE no route\n")
        self.assertIn("unreachable=1", self.run_on("2026-12-05"))
        self.pve("2.0")
        self.assertIn("ready | seen 2026-12-01 | 7", self.run_on("2026-12-08"))

    def test_brew_formulas_age_separately(self):
        def brew(**v):
            self.write("brew.json", json.dumps({"formulae": [
                {"name": n, "installed_versions": ["1"], "current_version": c} for n, c in v.items()]}))
        brew(curl="2")
        self.run_on("2026-12-01")
        brew(curl="2", wget="5")
        out = self.run_on("2026-12-08")
        self.assertIn("READY: curl 1->2 (7d) / WAITING: wget 1->5 wait(7d)", out)

    def test_stalled_auto_updates(self):
        self.write("rustcombat.txt", "LISTAGE 0\nKERNEL 6.1 6.1\nAUTOUPD 7\n")
        out = self.run_on("2026-12-26")
        self.assertIn("- rustcombat: unattended-upgrades last finished 7 days ago", out)
        self.assertIn("auto_updates_stalled=1", out)


if __name__ == "__main__":
    unittest.main()
