"""tailnet-zones build_model.py writes the whole report itself (B-35, INTERFACES §4.1 step 4a)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BUILD = os.path.join(REPO, "loops.d", "tailnet-zones", "build_model.py")

META = {
    "bands": [],
    "zones": [],
    "ip_names": {},
    "ip_hues": {},
    "actor_labels": {},
    "pin_annotations": {},
    "flow_annotations": {},
    "tailnet": "example.ts.net",
    "title": "zones",
    "lede": "",
    "deny_rows": [],
    "sections": [],
    "how_built": "",
    "notes": [],
}
POLICY = {
    "grants": [
        {"src": ["tag:dev"], "dst": ["tag:prod"], "ip": ["443"]},
        {"src": ["100.65.62.60"], "dst": ["100.98.191.112"], "ip": ["443"]},
    ],
}


class BuildModelContractTests(unittest.TestCase):
    def build(self, root, policy=POLICY, snapshot=None, source="snapshot", fetch_error="",
              prev=None, meta=META):
        out_dir = os.path.join(root, "out")
        os.makedirs(os.path.join(out_dir, "loop-data.commit"), exist_ok=True)
        paths = {}
        for name, doc in (("policy", policy), ("snapshot", snapshot or policy), ("meta", meta)):
            paths[name] = os.path.join(root, name + ".json")
            with open(paths[name], "w") as f:
                json.dump(doc, f)
        prev_path = os.path.join(root, "prev.json")
        if prev is not None:
            with open(prev_path, "w") as f:
                json.dump(prev, f)
        elif os.path.exists(prev_path):
            os.remove(prev_path)
        contract_path = os.path.join(out_dir, "contract.script.json")
        if os.path.exists(contract_path):
            os.remove(contract_path)
        proc = subprocess.run(
            [sys.executable, BUILD, "--policy", paths["policy"], "--snapshot", paths["snapshot"],
             "--meta", paths["meta"], "--source", source, "--fetch-error", fetch_error,
             "--prev", prev_path, "--out-model", os.path.join(out_dir, "zones-model.json"),
             "--commit-prev", os.path.join(out_dir, "loop-data.commit", "policy-prev.json")],
            capture_output=True, text=True, check=False,
            env=dict(os.environ, OUT_DIR=out_dir, RUN_ID="test-run", LOOPS_ROOT=REPO),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(contract_path) as f:
            contract = json.load(f)
        with open(os.path.join(out_dir, "loop-data.commit", "policy-prev.json")) as f:
            baseline = json.load(f)
        return proc.stdout, contract, baseline

    def digest_findings(self, stdout):
        rows = []
        for line in stdout.splitlines():
            if line.startswith(("WARN ", "ALERT ")):
                sev, rest = line.split(" ", 1)
                fid, title, detail = rest.split(" | ", 2)
                rows.append((fid, sev.lower(), title, detail))
        return sorted(rows)

    def test_contract_findings_and_counts_match_the_digest(self):
        with tempfile.TemporaryDirectory() as root:
            stdout, contract, _ = self.build(root)
            got = sorted(
                (f["finding_id"], f["severity"], f["title"], f["detail"])
                for f in contract["findings"]
            )
            self.assertEqual(got, self.digest_findings(stdout))
            self.assertIn("source:snapshot-fallback", [row[0] for row in got])
            counts_line = next(l for l in stdout.splitlines() if l.startswith("counts: "))
            counts = {k: int(v) for k, v in (p.split("=") for p in counts_line[8:].split())}
            self.assertEqual(json.loads(contract["metrics"]), counts)
            self.assertEqual(contract["status"], "warn")
            self.assertEqual(contract["status_reason"], "snapshot_fallback")
            self.assertIn("generated from snapshot", contract["headline"])
            self.assertIn("first run", contract["headline"])
            self.assertIn("mapping gap", contract["headline"])

    def test_live_source_with_gaps_is_mapping_gaps_and_changes_are_quoted(self):
        with tempfile.TemporaryDirectory() as root:
            _, _, baseline = self.build(root, source="live")
            smaller = {"grants": POLICY["grants"][1:]}
            _, contract, _ = self.build(root, policy=smaller, snapshot=smaller, source="live",
                                        prev=baseline)
            self.assertEqual(contract["status_reason"], "mapping_gaps")
            self.assertIn("policy changed: 0 added, 1 removed", contract["headline"])
            self.assertIn("  - ", contract["report_markdown"])

    def test_live_policy_differing_from_snapshot_is_records_stale(self):
        with tempfile.TemporaryDirectory() as root:
            _, contract, _ = self.build(root, source="live", snapshot={"grants": []})
            self.assertEqual(contract["status_reason"], "records_stale")
            self.assertIn("records:snapshot-stale", [f["finding_id"] for f in contract["findings"]])

    def test_fetch_failure_is_an_alert(self):
        with tempfile.TemporaryDirectory() as root:
            _, contract, _ = self.build(root, fetch_error="credential present but GET /acl gave: 401")
            self.assertEqual(contract["status"], "alert")
            self.assertEqual(contract["status_reason"], "fetch_failed")
            failed = [f for f in contract["findings"] if f["finding_id"] == "policy:fetch-failed"]
            self.assertEqual(failed[0]["severity"], "alert")
            self.assertIn("401", failed[0]["detail"])

    def test_clean_live_sync_is_ok_with_no_findings(self):
        with tempfile.TemporaryDirectory() as root:
            clean = {"grants": []}
            _, baseline_contract, baseline = self.build(root, policy=clean, source="live")
            _, contract, _ = self.build(root, policy=clean, source="live", prev=baseline)
            self.assertEqual(contract["findings"], [])
            self.assertEqual(contract["status"], "ok")
            self.assertEqual(contract["status_reason"], "clean_sync")
            self.assertEqual(contract["headline"], "in sync from live policy; policy unchanged")
            self.assertIn("first run", baseline_contract["headline"])


if __name__ == "__main__":
    unittest.main()
