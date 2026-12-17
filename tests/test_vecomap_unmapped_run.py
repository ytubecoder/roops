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


if __name__ == "__main__":
    unittest.main()
