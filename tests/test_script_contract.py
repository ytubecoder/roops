"""bin/script_contract.py and the script-authored prechecks that have no test file of
their own: drip-scheduler, dapodcast-mamori, hello-loop (B-35, INTERFACES §4.1 step 4a)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO, "bin"))
import script_contract as sc  # noqa: E402
import validate_contract  # noqa: E402,F401  (same schema the runner validates against)

SCHEMA = os.path.join(REPO, "contract", "contract.schema.json")


def assert_valid(test, path, run_id="test-run"):
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO, "bin", "validate_contract.py"), "--schema", SCHEMA,
         "--file", path, "--expect-run-id", run_id],
        capture_output=True, text=True, check=False,
    )
    test.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


def read_contract(out_dir):
    with open(os.path.join(out_dir, sc.FILENAME)) as f:
        return json.load(f)


class WriterTests(unittest.TestCase):
    def test_write_produces_a_schema_valid_contract(self):
        with tempfile.TemporaryDirectory() as out:
            path = sc.write("warn", "reason", "head\nline", "report", {"n": 1},
                            [sc.finding("a:b", "t", "warn", "d")], run_id="test-run", out_dir=out)
            assert_valid(self, path)
            contract = read_contract(out)
            self.assertEqual(contract["headline"], "head line")
            self.assertEqual(json.loads(contract["metrics"]), {"n": 1})

    def test_no_run_id_writes_nothing(self):
        with tempfile.TemporaryDirectory() as out:
            env = {k: v for k, v in os.environ.items() if k != "RUN_ID"}
            proc = subprocess.run(
                [sys.executable, os.path.join(REPO, "bin", "script_contract.py"), "write",
                 "--status-reason", "r", "--headline", "h", "--out-dir", out],
                capture_output=True, text=True, env=env, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(os.listdir(out), [])

    def test_bad_input_is_refused(self):
        with self.assertRaises(ValueError):
            sc.finding("", "t", "warn")
        with self.assertRaises(ValueError):
            sc.finding("a:b", "t", "high")
        with self.assertRaises(ValueError):
            sc.build("green", "r", "h", "", run_id="x")
        with self.assertRaises(ValueError):
            sc.build("ok", "r", "h", "", findings=[sc.finding("a", "t", "info"),
                                                  sc.finding("a", "t", "info")], run_id="x")

    def test_status_from_findings(self):
        self.assertEqual(sc.status_from_findings([]), "ok")
        self.assertEqual(sc.status_from_findings([sc.finding("a", "t", "info")]), "ok")
        self.assertEqual(
            sc.status_from_findings([sc.finding("a", "t", "warn"), sc.finding("b", "t", "alert")]),
            "alert",
        )

    def test_adopt_redacts_strings_and_keeps_metrics_parseable(self):
        with tempfile.TemporaryDirectory() as out:
            src = sc.write("ok", "r", "h", "key ghp_abcdefghijklmnopqrstuvwxyz0123",
                           {"note": "password: hunter2", "n": 3}, run_id="test-run", out_dir=out)
            dst = os.path.join(out, "contract.json.tmp")
            sc.adopt(src, dst)
            assert_valid(self, dst)
            with open(dst) as f:
                text = f.read()
            self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz0123", text)
            self.assertNotIn("hunter2", text)
            self.assertEqual(json.loads(json.loads(text)["metrics"])["n"], 3)

    def test_adopt_copies_an_unparseable_file_for_validation_to_reject(self):
        with tempfile.TemporaryDirectory() as out:
            src, dst = os.path.join(out, "in"), os.path.join(out, "out")
            with open(src, "w") as f:
                f.write("not json")
            sc.adopt(src, dst)
            with open(dst) as f:
                self.assertEqual(f.read(), "not json")


def run_precheck(loop, root, env_extra=None, cwd=None):
    out_dir = os.path.join(root, "out")
    os.makedirs(out_dir, exist_ok=True)
    env = dict(os.environ, OUT_DIR=out_dir, RUN_ID="test-run", LOOPS_ROOT=root, HOME=root)
    env.pop("LOOPS_PROBE_HOST", None)
    env.pop("LOOPS_PROBE_KEY", None)
    env.update(env_extra or {})
    proc = subprocess.run(
        ["bash", os.path.join(REPO, "loops.d", loop, "precheck.sh")],
        capture_output=True, text=True, env=env, check=False,
        cwd=cwd or os.path.join(REPO, "loops.d", loop),
    )
    return proc, out_dir


def copy_bin(root, names):
    os.makedirs(os.path.join(root, "bin"), exist_ok=True)
    for name in names:
        shutil.copy(os.path.join(REPO, "bin", name), os.path.join(root, "bin", name))
    return root


def write_exec(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, 0o755)


class HelloLoopTests(unittest.TestCase):
    def run_world(self, files):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        copy_bin(root, ("script_contract.py", "redact.py"))
        loop = os.path.join(root, "loop")
        if files is not None:
            os.makedirs(os.path.join(loop, "world"))
            for name, body in files.items():
                with open(os.path.join(loop, "world", name), "w") as f:
                    f.write(body)
        else:
            os.makedirs(loop)
        proc, out_dir = run_precheck("hello-loop", root, cwd=loop)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        assert_valid(self, os.path.join(out_dir, sc.FILENAME))
        return proc.stdout, read_contract(out_dir)

    def test_each_todo_file_is_one_stable_finding(self):
        stdout, contract = self.run_world(
            {"alpha.md": "TODO: fix | the pipe\n", "beta.md": "ok\n", "gamma.md": "TODO: later\n"}
        )
        self.assertIn("world.todo_files: 2", stdout)
        self.assertEqual([f["finding_id"] for f in contract["findings"]],
                         ["alpha:has-todo", "gamma:has-todo"])
        self.assertEqual(contract["status"], "warn")
        self.assertEqual(contract["status_reason"], "todo_files_present")
        self.assertEqual(contract["headline"], "2 of 3 world files have an open TODO")
        self.assertEqual(json.loads(contract["metrics"]), {"world.files": 3, "world.todo_files": 2})
        self.assertIn("TODO: fix", contract["findings"][0]["detail"])

    def test_every_file_stale_is_alert_and_clean_world_is_ok(self):
        _, stale = self.run_world({"a.md": "TODO: x\n"})
        self.assertEqual(stale["status"], "alert")
        _, clean = self.run_world({"a.md": "fine\n"})
        self.assertEqual((clean["status"], clean["status_reason"], clean["findings"]),
                         ("ok", "world_clean", []))

    def test_missing_world_is_an_alert(self):
        _, contract = self.run_world(None)
        self.assertEqual((contract["status"], contract["status_reason"]), ("alert", "world_missing"))


PROBE_BIN = ("probe", "probe_core.py", "loopconf.py", "requirements.py", "schedule.py",
             "script_contract.py", "redact.py")


class DripSchedulerTests(unittest.TestCase):
    def tick(self, payload, env_extra=None):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        copy_bin(root, PROBE_BIN)
        os.chmod(os.path.join(root, "bin", "probe"), 0o755)
        body = payload if isinstance(payload, str) else json.dumps(payload)
        write_exec(
            os.path.join(root, "probes", "drip-tick"),
            "#!/usr/bin/env bash\n# probe: drip-tick\n# probe-writes: none\n"
            "# probe-output: json\n# probe-reads: fixture\n"
            'if [ "${1:-}" = "--check" ]; then echo "ok drip-tick"; exit 0; fi\n'
            f"cat <<'JSON'\n{body}\nJSON\n",
        )
        proc, out_dir = run_precheck("drip-scheduler", root, env_extra)
        return proc, out_dir

    def test_quiet_tick_is_silent_green_with_no_contract(self):
        proc, out_dir = self.tick({"ok": True, "sent": 2, "failed": 0, "turned_off": []})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(out_dir, sc.FILENAME)))

    def test_each_problem_is_its_fixed_finding(self):
        proc, out_dir = self.tick({
            "ok": False, "error": "smtp refused for someone@example.test", "sent": 1, "failed": 2,
            "turned_off": ["no-repo"],
        })
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        assert_valid(self, os.path.join(out_dir, sc.FILENAME))
        contract = read_contract(out_dir)
        by_id = {f["finding_id"]: f for f in contract["findings"]}
        self.assertEqual(sorted(by_id),
                         ["drip-send-failures", "drip-tick-error", "drip-turned-off-no-repo"])
        self.assertEqual(by_id["drip-tick-error"]["severity"], "alert")
        self.assertEqual(by_id["drip-send-failures"]["severity"], "warn")
        self.assertEqual(by_id["drip-turned-off-no-repo"]["severity"], "alert")
        self.assertIn("operator's decision", by_id["drip-turned-off-no-repo"]["detail"])
        self.assertEqual(contract["status"], "alert")
        self.assertNotIn("@example.test", json.dumps(contract))

    def test_unreadable_tick_output_is_a_tick_error(self):
        proc, out_dir = self.tick("this is not json")
        self.assertEqual(proc.returncode, 1)
        contract = read_contract(out_dir)
        self.assertEqual([f["finding_id"] for f in contract["findings"]], ["drip-tick-error"])

    def test_transport_failure_is_a_warn_finding(self):
        root_ssh = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root_ssh)
        fake = os.path.join(root_ssh, "fake-ssh")
        write_exec(fake, "#!/bin/sh\necho ssh-failed >&2\nexit 255\n")
        proc, out_dir = self.tick({"ok": True}, {"LOOPS_PROBE_HOST": "x", "LOOPS_SSH": fake})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        assert_valid(self, os.path.join(out_dir, sc.FILENAME))
        contract = read_contract(out_dir)
        self.assertEqual([(f["finding_id"], f["severity"]) for f in contract["findings"]],
                         [("drip-transport", "warn")])
        self.assertIn("No drip email was sent", contract["report_markdown"])


class DapodcastMamoriTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        copy_bin(self.root, ("script_contract.py", "redact.py"))
        self.origin = os.path.join(self.root, "origin.git")
        self.clone = os.path.join(self.root, "clone")
        self.git("init", "-q", "--bare", "-b", "main", self.origin, cwd=self.root)
        self.git("clone", "-q", self.origin, self.clone, cwd=self.root)
        os.makedirs(os.path.join(self.clone, "tools"))
        self.tool("unchanged")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "seed")
        self.git("push", "-q", "origin", "HEAD:main")
        self.bin = os.path.join(self.root, "fakebin")
        write_exec(
            os.path.join(self.bin, "node"),
            '#!/bin/sh\nif [ "$1" = "-e" ]; then echo "3 notes, review revision 7"; exit 0; fi\n'
            'exec sh "$1"\n',
        )

    def git(self, *args, cwd=None):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
            cwd=cwd or self.clone, check=True, capture_output=True,
        )

    def tool(self, body):
        with open(os.path.join(self.clone, "tools", "backup-production.mjs"), "w") as f:
            f.write(body if "\n" in body else f"echo {body}\n")

    def run_backup(self, env_extra=None):
        env = {"DAPODCAST_BACKUP_ROOT": self.clone,
               "PATH": self.bin + os.pathsep + os.environ["PATH"]}
        env.update(env_extra or {})
        return run_precheck("dapodcast-mamori", self.root, env)

    def test_unchanged_backup_is_silent_green_with_no_contract(self):
        proc, out_dir = self.run_backup()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "backup unchanged")
        self.assertFalse(os.path.exists(os.path.join(out_dir, sc.FILENAME)))

    def test_changed_backup_is_committed_and_pushed(self):
        self.tool("mkdir -p backups/production\n"
                  "echo '{}' > backups/production/review-state.json\necho changed\n")
        self.git("commit", "-qam", "change")
        self.git("push", "-q", "origin", "HEAD:main")
        proc, out_dir = self.run_backup({
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test",
        })
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "backup committed: 3 notes, review revision 7")
        self.assertFalse(os.path.exists(os.path.join(out_dir, sc.FILENAME)))
        log = subprocess.run(["git", "log", "-1", "--format=%s", "main"], cwd=self.origin,
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(log, "Backup production review state: 3 notes, review revision 7")

    def test_unreachable_production_names_the_step_and_quotes_the_error(self):
        self.tool("echo 'fetch failed: ECONNREFUSED 127.0.0.1:8934' >&2\nexit 1\n")
        self.git("commit", "-qam", "break")
        self.git("push", "-q", "origin", "HEAD:main")
        proc, out_dir = self.run_backup()
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("fatal: reading the production state failed", proc.stdout)
        assert_valid(self, os.path.join(out_dir, sc.FILENAME))
        contract = read_contract(out_dir)
        self.assertEqual(contract["status_reason"], "backup_failed")
        self.assertEqual([(f["finding_id"], f["severity"]) for f in contract["findings"]],
                         [("backup-failed:production", "warn")])
        detail = contract["findings"][0]["detail"]
        self.assertIn("production API is unreachable", detail)
        self.assertIn("ECONNREFUSED", detail)

    def test_missing_clone_is_reported(self):
        proc, out_dir = self.run_backup({"DAPODCAST_BACKUP_ROOT": os.path.join(self.root, "nope")})
        self.assertEqual(proc.returncode, 1)
        contract = read_contract(out_dir)
        self.assertIn("opening the backup clone", contract["headline"])
        self.assertIn("is missing", contract["findings"][0]["detail"])


if __name__ == "__main__":
    unittest.main()
