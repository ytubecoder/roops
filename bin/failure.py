#!/usr/bin/env python3
"""bin/failure.py — why a run failed, and whether the loop will try again (INTERFACES §4.7).

Two jobs, both called by the runner:

  reason    One line saying why a precheck failed, picked from its stderr/stdout.
  classify  `retry` (the next scheduled firing tries again) or `terminal` (it will
            not help to try again; the runner pauses the loop with the reason).

A failure is terminal when the precheck says so (exit 78) or when the same precheck
failure has repeated at least REPEAT_MIN_RUNS times over at least REPEAT_MIN_DAYS days.
Engine, login and probe-transport failures are shared by many loops and clear on their
own, so they are always `retry`: one outage must never pause the fleet.
"""

import argparse
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from redact import redact

EXIT_TEMPORARY = 75  # EX_TEMPFAIL — also bin/probe's transport-failure code
EXIT_TERMINAL = 78  # EX_CONFIG — "a person has to fix this"
REPEAT_MIN_RUNS = 5
REPEAT_MIN_DAYS = 7
REASON_MAX = 300

FAILURE_STATUSES = {
    "precheck-failed",
    "engine-failed",
    "engine-timeout",
    "auth-failed",
    "tool-denied",
    "contract-violation",
    "harness-error",
}

# Written by the runner's ERR trap (run-loop.sh step 4): where a `set -e` script stopped.
TRAP_PREFIX = "precheck stopped at "
_SAYS_WHY = re.compile(
    r"^\s*(?:\S+: )?(?:fatal|error|refused|input gap|probe transport failed|probe drift"
    r"|probe timed out|graphql|gh|curl|ssh)\b[^:]{0,60}:",
    re.IGNORECASE,
)


def _lines(text):
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def reason(stderr, stdout, exit_code, timed_out=False, timeout_s=None):
    """One redacted line, never empty. A script that says why wins over a bare traceback,
    which wins over the line number the script stopped at."""
    if timed_out:
        limit = f" after {timeout_s}s" if timeout_s else ""
        return f"timed out{limit}"
    err, out = _lines(stderr), _lines(stdout)
    traps = [line for line in err if line.startswith(TRAP_PREFIX)]
    err = [line for line in err if not line.startswith(TRAP_PREFIX)]
    said = [line for line in err if _SAYS_WHY.match(line)] or [
        line for line in out if _SAYS_WHY.match(line)
    ]
    if said:
        text = said[0]
    elif err:
        text = err[-1]
    elif traps:
        text = traps[0]
    elif out:
        text = out[-1]
    else:
        text = f"exit {exit_code} with no error output"
    return redact(text)[:REASON_MAX]


def _normalise(detail):
    """Run ids, counts and timestamps differ between repeats of one failure."""
    return re.sub(r"\b[0-9a-f]{6,}\b|\d+", "#", detail or "")


def _parse_ts(ts):
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _streak(conn, loop, run_id, detail):
    """(count, days) of this failure repeating without a different outcome in between,
    counting the current run."""
    current = conn.execute(
        "SELECT started_at FROM runs WHERE run_id=?", (run_id,)
    ).fetchone()
    newest = _parse_ts(current[0]) if current else None
    if newest is None:
        return 1, 0.0
    want, count, oldest = _normalise(detail), 1, newest
    rows = conn.execute(
        "SELECT runner_status, error_detail, started_at FROM runs "
        "WHERE loop_name=? AND run_id<>? AND started_at<=? "
        "ORDER BY started_at DESC, rowid DESC",
        (loop, run_id, current[0]),
    )
    for status, prior_detail, started_at in rows:
        if status == "skipped-overlap":
            continue
        if status != "precheck-failed" or _normalise(prior_detail) != want:
            break
        count += 1
        oldest = _parse_ts(started_at) or oldest
    return count, (newest - oldest).total_seconds() / 86400


def classify(root, loop, run_id, runner_status, exit_code, detail, auto_pause=True):
    """`retry` | `terminal` for a failed run, None for any other status."""
    if runner_status not in FAILURE_STATUSES:
        return None
    if runner_status != "precheck-failed" or not auto_pause:
        return "retry"
    if exit_code == EXIT_TERMINAL:
        return "terminal"
    if exit_code == EXIT_TEMPORARY or "probe transport failed" in (detail or ""):
        return "retry"
    path = os.path.join(root, "state", "loops.sqlite")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        try:
            count, days = _streak(conn, loop, run_id, detail)
        finally:
            conn.close()
    except sqlite3.Error:
        return "retry"
    if count >= REPEAT_MIN_RUNS and days >= REPEAT_MIN_DAYS:
        return "terminal"
    return "retry"


def _read(path):
    try:
        with open(path, "r", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def main(argv=None):
    parser = argparse.ArgumentParser(prog="failure.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reason")
    r.add_argument("--stderr-file", required=True)
    r.add_argument("--stdout-file", required=True)
    r.add_argument("--exit-code", type=int, required=True)
    r.add_argument("--timed-out", type=int, default=0)
    r.add_argument("--timeout-s", type=int, default=None)
    c = sub.add_parser("classify")
    c.add_argument("--root", required=True)
    c.add_argument("--loop", required=True)
    c.add_argument("--run-id", required=True)
    c.add_argument("--runner-status", required=True)
    c.add_argument("--exit-code", type=int, default=None)
    c.add_argument("--detail", default="")
    c.add_argument("--auto-pause", choices=["true", "false"], default="true")
    args = parser.parse_args(argv)

    if args.cmd == "reason":
        print(
            reason(
                _read(args.stderr_file),
                _read(args.stdout_file),
                args.exit_code,
                bool(args.timed_out),
                args.timeout_s,
            )
        )
    else:
        kind = classify(
            args.root,
            args.loop,
            args.run_id,
            args.runner_status,
            args.exit_code,
            args.detail,
            args.auto_pause == "true",
        )
        print(kind or "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
