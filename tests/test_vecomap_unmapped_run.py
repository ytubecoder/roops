"""vecomap-unmapped run.py: stay inside the 300 s precheck cap and keep progress."""
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

RUN_PY = Path(__file__).resolve().parent.parent / "loops.d" / "vecomap-unmapped" / "run.py"
spec = importlib.util.spec_from_file_location("vecomap_unmapped_run", RUN_PY)
run_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_mod)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


class RunBudgetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state = root / "state" / "vecomap-unmapped" / "attempted.json"
        env = {
            "LOOPS_ROOT": str(root),
            "OUT_DIR": str(root / "out"),
            "VECOMAP_ROOT": str(root / "repo"),
            "TRACER_CACHE": str(root / "cache"),
            "VECOMAP_ADMIN_SECRET": "x",
            "VECOMAP_API_BASE": "https://example.test",
            "VECOMAP_DRY_RUN": "1",
        }
        self.clock = Clock()
        areas = {"areas": [{"key": f"key{i}"} for i in range(10)]}
        for patcher in (
            mock.patch.dict(os.environ, env),
            mock.patch.object(run_mod.time, "monotonic", self.clock.monotonic),
            mock.patch.object(run_mod, "refresh_checkout", return_value=None),
            mock.patch.object(run_mod, "fetch_unmapped", return_value=(None, areas)),
            mock.patch.object(run_mod, "resolve_key", return_value=(True, "x.png", "cached")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def row(self, key):
        return {"key": key, "status": "ok", "confidence": "low", "message": "ok"}

    def test_setup_time_counts_against_the_budget(self):
        def slow_osm(*_a):
            self.clock.t += 90
            return "osm refresh failed"

        def trace(_py, _dir, _cache, key, *_rest):
            self.clock.t += 30
            return self.row(key)

        with mock.patch.object(run_mod, "refresh_osm", side_effect=slow_osm), mock.patch.object(
            run_mod, "trace_key", side_effect=trace
        ):
            self.assertEqual(run_mod.run(), 0)
        self.assertLess(self.clock.t - 1000.0, 250)

    def test_progress_survives_a_kill_in_the_middle(self):
        def trace(_py, _dir, _cache, key, *_rest):
            if key == "key2":
                raise KeyboardInterrupt
            return self.row(key)

        with mock.patch.object(run_mod, "refresh_osm", return_value=""), mock.patch.object(
            run_mod, "trace_key", side_effect=trace
        ):
            with self.assertRaises(KeyboardInterrupt):
                run_mod.run()
        self.assertEqual(sorted(json.loads(self.state.read_text())), ["key0", "key1"])


class ChooseWorkTest(unittest.TestCase):
    def test_new_keys_come_first_newest_first_then_the_oldest_retries(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        areas = [
            {"key": "a-retry-recent", "firstSeenAt": "2026-09-01T00:00:00Z"},
            {"key": "b-retry-old", "firstSeenAt": "2026-09-01T00:00:00Z"},
            {"key": "c-new-old", "firstSeenAt": "2026-11-01T00:00:00Z"},
            {"key": "d-new-latest", "firstSeenAt": "2026-12-16T06:33:00Z"},
        ]
        state = {
            "a-retry-recent": {"tracedAt": "2026-11-10T00:00:00Z", "tracerVersion": "1", "confidence": "low"},
            "b-retry-old": {"tracedAt": "2026-10-10T00:00:00Z", "tracerVersion": "1", "confidence": "low"},
        }
        self.assertEqual(
            run_mod.choose_work(areas, set(), state, "1", now, 10),
            ["d-new-latest", "c-new-old", "b-retry-old", "a-retry-recent"],
        )


class OsmBackoffTest(unittest.TestCase):
    def test_a_failed_refresh_is_not_retried_for_days(self):
        with tempfile.TemporaryDirectory() as cache:
            now = datetime(2026, 12, 17, tzinfo=timezone.utc)
            with mock.patch.object(run_mod, "run_cmd", return_value=(124, "", "timeout")) as cmd:
                run_mod.refresh_osm("py", "dir", cache, now)
                run_mod.refresh_osm("py", "dir", cache, now + timedelta(hours=12))
                self.assertEqual(cmd.call_count, 1)
                run_mod.refresh_osm("py", "dir", cache, now + timedelta(days=8))
                self.assertEqual(cmd.call_count, 2)


class ScriptContractTest(unittest.TestCase):
    """run.py writes the whole report itself (INTERFACES §4.1 step 4a)."""

    SUMMARY = {
        "traced": 5,
        "pushed_branch": "tracer/20261219-2340",
        "pushed": True,
        "dry_run": False,
        "confident": ["b54mayn5", "ye5u2bsv"],
        "low": ["5dpwyuea"],
        "failed": ["3dncv4t3"],
        "superseded": ["oldkey01"],
        "aging": ["2juf42jp", "2m5c2exk"],
        "per_key": [
            {"key": "b54mayn5", "status": "ok", "confidence": "high", "message": "ok"},
            {"key": "ye5u2bsv", "status": "ok", "confidence": "medium", "message": "ok"},
            {"key": "5dpwyuea", "status": "ok", "confidence": "low", "message": "ok"},
            {"key": "3dncv4t3", "status": "too_few_anchors", "confidence": None,
             "message": "0 anchors (need 4)"},
        ],
    }

    def test_every_condition_becomes_its_finding(self):
        contract = run_mod.build_contract(self.SUMMARY)
        by_id = {f["finding_id"]: f for f in contract["findings"]}
        self.assertEqual(
            sorted(by_id),
            ["candidate-superseded:oldkey01", "provisional-aging:2juf42jp",
             "provisional-aging:2m5c2exk", "tracer-failed:3dncv4t3", "tracer-low:5dpwyuea",
             "unmapped:b54mayn5", "unmapped:ye5u2bsv"],
        )
        self.assertEqual(by_id["unmapped:b54mayn5"]["severity"], "info")
        self.assertIn("pushed on tracer/20261219-2340, confidence high",
                      by_id["unmapped:b54mayn5"]["detail"])
        self.assertEqual(by_id["tracer-failed:3dncv4t3"]["severity"], "warn")
        self.assertIn("0 anchors (need 4)", by_id["tracer-failed:3dncv4t3"]["detail"])
        self.assertIn("https://tinyurl.com/5dpwyuea", by_id["tracer-low:5dpwyuea"]["detail"])
        self.assertEqual(by_id["provisional-aging:2juf42jp"]["severity"], "warn")
        self.assertEqual(by_id["candidate-superseded:oldkey01"]["severity"], "info")

    def test_status_reason_headline_metrics_and_five_line_report(self):
        contract = run_mod.build_contract(self.SUMMARY)
        self.assertEqual(contract["status"], "warn")
        self.assertEqual(contract["status_reason"], "tracer/20261219-2340")
        self.assertEqual(
            contract["headline"],
            "pushed tracer/20261219-2340 with 2 estimates; 1 tracer failure; "
            "1 low-confidence; 1 superseded; 2 aging provisionals",
        )
        self.assertEqual(
            contract["metrics"],
            {"traced": 5, "confident": 2, "pushed": 1, "low": 1, "failed": 1, "aging": 2,
             "superseded": 1},
        )
        self.assertEqual(len(contract["report_markdown"].splitlines()), 5)

    def test_quiet_run_is_ok_with_no_findings(self):
        quiet = {"traced": 0, "pushed_branch": None, "pushed": False, "confident": [],
                 "low": [], "failed": [], "superseded": [], "aging": [], "per_key": []}
        contract = run_mod.build_contract(quiet)
        self.assertEqual(contract["status"], "ok")
        self.assertEqual(contract["status_reason"], "no_branch")
        self.assertEqual(contract["headline"], "nothing new to trace")
        self.assertEqual(contract["findings"], [])

    def test_info_only_run_is_ok_and_dry_run_says_so(self):
        summary = dict(self.SUMMARY, failed=[], aging=[], dry_run=True, pushed=False)
        contract = run_mod.build_contract(summary)
        self.assertEqual(contract["status"], "ok")
        detail = {f["finding_id"]: f["detail"] for f in contract["findings"]}
        self.assertIn("not pushed (dry-run)", detail["unmapped:b54mayn5"])

    def test_run_writes_the_contract_file_the_runner_promotes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.dict(os.environ, {"OUT_DIR": tmp.name, "RUN_ID": "run-123"}):
            path = run_mod.sc.write(**run_mod.build_contract(self.SUMMARY))
        contract = json.loads(Path(path).read_text())
        self.assertEqual(contract["run_id"], "run-123")
        self.assertEqual(json.loads(contract["metrics"])["aging"], 2)
        self.assertEqual(len(contract["findings"]), 7)


if __name__ == "__main__":
    unittest.main()
