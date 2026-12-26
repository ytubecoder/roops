"""bin/failure.py: the reason line, retry vs terminal, and the pause surfaces (INTERFACES §4.7)."""

import importlib.util
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bin"))
import db  # noqa: E402
import failure  # noqa: E402
import loopconf  # noqa: E402

_spec = importlib.util.spec_from_file_location("b36_generate", REPO / "dashboard" / "generate.py")
generate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate)


class TestReason(unittest.TestCase):
    def test_script_message_beats_the_traceback_after_it(self):
        err = "GraphQL: Could not resolve to a Repository\nTraceback (most recent call last):\nValueError: x\n"
        self.assertEqual(failure.reason(err, "", 1), "GraphQL: Could not resolve to a Repository")

    def test_fatal_on_stdout_beats_noise_on_stderr(self):
        self.assertEqual(failure.reason("warming up\n", "fatal: needs a human\n", 1), "fatal: needs a human")

    def test_traceback_last_line(self):
        err = "Traceback (most recent call last):\n  File x\nKeyError: 'a'\nprecheck stopped at line 3: python3 x\n"
        self.assertEqual(failure.reason(err, "", 1), "KeyError: 'a'")

    def test_silent_script_reports_the_line(self):
        self.assertEqual(
            failure.reason("precheck stopped at line 25: KEY=$(grep x f)\n", "", 1),
            "precheck stopped at line 25: KEY=$(grep x f)",
        )

    def test_never_empty_and_timeout(self):
        self.assertEqual(failure.reason("", "", 4), "exit 4 with no error output")
        self.assertEqual(failure.reason("x", "", 143, True, 300), "timed out after 300s")

    def test_redacted_and_capped(self):
        got = failure.reason("error: GITHUB_TOKEN=" + "abc123def456 " + "x" * 900, "", 1)
        self.assertNotIn("abc123def456", got)
        self.assertLessEqual(len(got), failure.REASON_MAX)


class TestClassify(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        conn = db.connect(self.root)
        db.init_db(conn)
        conn.close()

    def add(self, run_id, started, status="precheck-failed", detail="boom 1"):
        conn = sqlite3.connect(db.db_path(self.root))
        with conn:
            conn.execute(
                "INSERT INTO runs(run_id, loop_name, started_at, runner_status, error_detail) VALUES (?,?,?,?,?)",
                (run_id, "a", started, status, detail),
            )
        conn.close()

    def kind(self, status="precheck-failed", code=1, detail="boom 9", auto=True):
        return failure.classify(self.root, "a", "now", status, code, detail, auto)

    def week(self, **kw):
        for day in range(1, 8):
            self.add(f"r{day}", f"2026-12-0{day}T00:00:00Z", **kw)
        self.add("now", "2026-12-08T00:00:00Z", status="started", detail=None)

    def test_success_has_no_kind(self):
        self.assertIsNone(self.kind(status="completed", code=0))

    def test_exit_78_is_terminal(self):
        self.assertEqual(self.kind(code=78), "terminal")

    def test_first_failure_retries(self):
        self.add("now", "2026-12-08T00:00:00Z", status="started")
        self.assertEqual(self.kind(), "retry")

    def test_same_failure_for_a_week_is_terminal(self):
        self.week()
        self.assertEqual(self.kind(), "terminal")

    def test_many_failures_in_a_short_time_retry(self):
        for m in range(10, 50):
            self.add(f"r{m}", f"2026-12-07T00:{m}:00Z")
        self.add("now", "2026-12-08T00:00:00Z", status="started")
        self.assertEqual(self.kind(), "retry")

    def test_a_success_or_another_error_breaks_the_streak(self):
        self.week()
        self.add("ok", "2026-12-06T12:00:00Z", status="completed", detail=None)
        self.assertEqual(self.kind(), "retry")
        self.assertEqual(self.kind(detail="another error"), "retry")

    def test_shared_outages_never_become_terminal(self):
        self.week(detail="probe transport failed: x")
        self.assertEqual(self.kind(detail="probe transport failed: x"), "retry")
        for status in ("auth-failed", "engine-failed", "engine-timeout", "harness-error"):
            self.assertEqual(self.kind(status=status), "retry")

    def test_auto_pause_false_never_terminal(self):
        self.assertEqual(self.kind(code=78, auto=False), "retry")

    def test_old_database_gains_the_column(self):
        conn = sqlite3.connect(db.db_path(self.root))
        with conn:
            conn.execute("ALTER TABLE runs DROP COLUMN failure_kind")
        conn.close()
        conn = db.connect(self.root)
        db.init_db(conn)
        db.init_db(conn)
        self.assertIn("failure_kind", {r[1] for r in conn.execute("PRAGMA table_info(runs)")})
        conn.close()


class TestPauseWords(unittest.TestCase):
    def test_states(self):
        self.assertIsNone(generate.pause_state({"enabled": True}))
        self.assertEqual(generate.pause_state({"enabled": False}), "unknown")
        self.assertEqual(generate.pause_state({"enabled": False, "paused_by": "user"}), "user")

    def test_paused_stamp_is_not_no_data(self):
        html = generate._stamp_html("grey", "paused")
        self.assertIn("paused", html)
        self.assertNotIn("no data", html)

    def test_outlook(self):
        run = {"runner_status": "precheck-failed", "failure_kind": "retry"}
        daily = {"schedule": "daily:09:00"}
        self.assertEqual(generate.failure_outlook(run, daily, "in 3h"), "will retry in 3h")
        self.assertIn("needs a person", generate.failure_outlook(dict(run, failure_kind="terminal"), daily, "x"))
        self.assertIn("paused", generate.failure_outlook(run, dict(daily, enabled=False), "x"))
        self.assertEqual(generate.failure_outlook({"runner_status": "completed"}, daily, "x"), "")


class TestPauseCommand(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(f"{self.root}/loops.d/a")
        os.makedirs(f"{self.root}/units")
        shutil.copytree(REPO / "bin", f"{self.root}/bin", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "dashboard", f"{self.root}/dashboard", ignore=shutil.ignore_patterns("*.html", "__pycache__"))
        self.conf = f"{self.root}/loops.d/a/loop.conf"
        with open(self.conf, "w") as f:
            f.write('name=a1\ndescription="d"\ntype=agent\nengine=codex\nschedule=daily:09:00\n# keep\nenabled=true\n')
        self.before = Path(self.conf).read_text()

    def ctl(self, *argv):
        env = dict(os.environ, LOOPS_ROOT=self.root, LOOPS_INSTALL_BACKEND="systemd",
                   LOOPS_SYSTEMD_UNIT_DIR=f"{self.root}/units")
        r = subprocess.run([sys.executable, f"{self.root}/bin/loopctl", *argv], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_reason_round_trips_and_resume_restores_the_file(self):
        self.ctl("pause", "a", "--reason", 'project "x"\nsuspended \\')
        conf, errors = loopconf.parse(self.conf)
        self.assertEqual(errors, [])
        self.assertEqual((conf["enabled"], conf["paused_by"]), (False, "user"))
        self.assertEqual(conf["paused_reason"], 'project "x" suspended /')
        self.assertIn("paused by you", self.ctl("status"))
        self.ctl("resume", "a")
        self.assertEqual(Path(self.conf).read_text(), self.before)

    def attention(self, by):
        conn = db.connect(self.root)
        db.init_db(conn)
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs(run_id, loop_name, started_at, finished_at, runner_status, effective_status) "
                "VALUES ('r','a','2026-01-01T00:00:00Z','2026-01-01T00:00:01Z','precheck-failed','alert')")
        conn.close()
        self.ctl("pause", "a", "--by", by, "--reason", "why")
        return self.ctl("status").splitlines()[0]

    def test_user_pause_is_settled_harness_pause_still_nags(self):
        self.assertIn("alert 0 · paused 1 · needs_attention 0", self.attention("user"))
        self.assertIn("alert 1 · paused 1 · needs_attention 1", self.attention("harness"))


if __name__ == "__main__":
    unittest.main()
