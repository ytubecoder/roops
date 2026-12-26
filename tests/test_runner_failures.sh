#!/usr/bin/env bash
# tests/test_runner_failures.sh — B-36: a failed precheck keeps its error, says why, and
# pauses the loop only when the failure is terminal and the run was scheduled.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$HERE/runner_test_helpers.sh"
export LOOPS_INSTALL_BACKEND=systemd LOOPS_ALLOW_FAKE_ENGINE=1 LOOPS_ENGINE_OVERRIDE=fake

row() { python3 - "$1" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1] + "/state/loops.sqlite")
r = c.execute("select runner_status, headline, error_detail, coalesce(failure_kind,'') from runs order by rowid desc limit 1").fetchone()
print("|".join(str(x) for x in r))
PY
}

echo "== silent set -e failure names the line and will retry =="
ROOT="$(new_hermetic_root)"; cp "$REPO_ROOT/bin/loopctl" "$ROOT/bin/"
export LOOPS_SYSTEMD_UNIT_DIR="$ROOT/units"
DIR="$(make_loop "$ROOT" quiet agent)"
sed -i.bak 's/^schedule=manual/schedule=daily:09:00/' "$DIR/loop.conf"
make_precheck "$DIR" <<'PC'
#!/usr/bin/env bash
set -euo pipefail
KEY="$(grep nothing /dev/null | head -n1)"
echo never
PC
LOOPS_ROOT="$ROOT" bash "$RUNNER" quiet --trigger launchd >/dev/null 2>&1
assert_eq "runner exit" 0 $?
out="$(row "$ROOT")"
assert_contains "names the line" "$out" 'precheck failed: precheck stopped at line 3: KEY='
assert_contains "kind is retry" "$out" "|retry"
assert_not_contains "still enabled" "$(cat "$DIR/loop.conf")" "enabled=false"
rundir="$(ls -d "$ROOT"/state/runs/*-quiet-*)"
assert_file_exists "stderr kept" "$rundir/precheck.err"
assert_file_missing "helper file removed" "$rundir/.precheck.env.sh"

echo "== exit 78: supervised run records it, scheduled run pauses the loop =="
make_precheck "$DIR" <<'PC'
#!/usr/bin/env bash
set -euo pipefail
echo "fatal: needs a human"; exit 78
PC
LOOPS_ROOT="$ROOT" bash "$RUNNER" quiet --trigger manual >/dev/null 2>&1
assert_contains "terminal recorded" "$(row "$ROOT")" "fatal: needs a human|terminal"
assert_not_contains "manual run does not pause" "$(cat "$DIR/loop.conf")" "enabled=false"
LOOPS_ROOT="$ROOT" bash "$RUNNER" quiet --trigger launchd >/dev/null 2>&1
conf="$(cat "$DIR/loop.conf")"
assert_contains "paused" "$conf" "enabled=false"
assert_contains "by the harness" "$conf" "paused_by=harness"
assert_contains "with the reason" "$conf" 'paused_reason="terminated: fatal: needs a human"'

echo "== the trap does not leak into child scripts or handled failures =="
make_precheck "$DIR" <<'PC'
#!/usr/bin/env bash
set -euo pipefail
false || true
if grep -q x /dev/null; then :; fi
bash -c 'false; exit 0' 2>&1
exit 0
PC
LOOPS_ROOT="$ROOT" bash "$RUNNER" quiet --trigger manual >/dev/null 2>&1
assert_contains "clean skip" "$(row "$ROOT")" "skipped-precheck|precheck produced no output|None|"
rm -rf "$ROOT"

echo; echo "passed: $TR_PASSED, failed: $TR_FAILED"
[ "$TR_FAILED" = 0 ]
