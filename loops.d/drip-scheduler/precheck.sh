#!/usr/bin/env bash
# drip-scheduler/precheck.sh — THIS SCRIPT IS THE JOB (type=watchdog, INTERFACES §4.1).
#
# Exit 0 = quiet tick (nothing failed, nothing turned off): green heartbeat, no engine.
# Exit 1 = a problem: a failed send, a campaign turned off automatically, a tick
#          error, or the probe channel unreachable. This script writes the finding
#          itself (INTERFACES §4.1 step 4a), so the engine is not invoked; prompt.md
#          is the fallback for a run with no contract file.
set -euo pipefail
INPUTS="${OUT_DIR:?OUT_DIR required (set by the runner)}/inputs"
mkdir -p "$INPUTS"

echo "# drip-scheduler precheck — $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo

if ! "$LOOPS_ROOT/bin/probe" drip-tick --out "$INPUTS/tick.json" 2>"$INPUTS/tick.err"; then
  echo "PROBE TRANSPORT FAILED — could not run drip-tick on llm."
  echo "No drip email was sent this tick, and no reply/bounce was reconciled."
  echo
  sed -n '1,20p' "$INPUTS/tick.err" 2>/dev/null || true
  python3 "$LOOPS_ROOT/bin/script_contract.py" write \
    --status-reason probe_transport_failed \
    --headline "Drip tick did not run: llm is unreachable" \
    --report "The drip-tick probe could not reach llm. No drip email was sent this tick and no reply or bounce was reconciled. The next tick retries on its own." \
    --finding "drip-transport|warn|Probe channel to llm failed|No drip email was sent and nothing was reconciled this tick. $(sed -n '1,3p' "$INPUTS/tick.err" 2>/dev/null | tr '\n|' '  ' | cut -c1-300)" || true
  exit 1
fi

python3 - "$INPUTS/tick.json" <<'PY'
import json, os, re, sys

sys.path.insert(0, os.path.join(os.environ["LOOPS_ROOT"], "bin"))
import script_contract as sc


def no_addresses(text):
    """Findings never carry an email address."""
    return re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<address>", " ".join(str(text).split()))[:400]


def write_up(findings):
    titles = [f["title"] for f in findings]
    sc.write(
        status=sc.status_from_findings(findings),
        status_reason="drip_problem",
        headline="; ".join(titles),
        report_markdown="\n".join(
            ["Sending, reconciling and any automatic switch-off already happened in the tick."]
            + [f"- {f['title']}: {f['detail']}" for f in findings]
        ),
        metrics={"problems": len(findings)},
        findings=findings,
    )


try:
    d = json.load(open(sys.argv[1]))
except Exception as exc:  # noqa: BLE001
    print(f"TICK OUTPUT UNREADABLE: {exc}")
    write_up([sc.finding("drip-tick-error", "Drip tick errored", "alert",
                         no_addresses(f"The tick output could not be read: {exc}"))])
    raise SystemExit(1)
if d.get("skipped") == "locked":
    print("tick skipped: a previous tick still holds the lock (still sending).")
    raise SystemExit(0)
sent = d.get("sent", 0)
failed = d.get("failed", 0)
off = d.get("turned_off") or []
print(f"sending: {d.get('sending', 'enabled')} · sent {sent} · failed {failed} · "
      f"held for canary {d.get('held_for_canary', 0)} · due remaining {d.get('due_remaining', 0)} · "
      f"export age {d.get('export_age_h')}h")
problems = []
findings = []
if not d.get("ok", True) or d.get("error"):
    error = d.get("error") or d.get("stderr_tail") or "tick exit " + str(d.get("tick_exit"))
    problems.append(f"tick error: {error}")
    findings.append(sc.finding("drip-tick-error", "Drip tick errored", "alert", no_addresses(error)))
if failed:
    problems.append(f"{failed} send(s) failed this tick — see the GC Drips tab activity log")
    findings.append(sc.finding(
        "drip-send-failures", f"{failed} drip send{'s' if failed != 1 else ''} failed", "warn",
        f"{failed} send{'s' if failed != 1 else ''} failed this tick; {sent} sent. "
        "The GC Drips tab activity log has the per-email errors."))
for c in off:
    problems.append(f"campaign turned OFF automatically: {c} — see GC /drips for the reason; turning it back on is the operator's call")
    findings.append(sc.finding(
        f"drip-turned-off-{c}", f"Campaign {c} turned off automatically", "alert",
        f"Campaign {c} was switched off by the tick (canary bounce or bounce rate); nothing more "
        "from it will send. GC /drips shows the reason. Turning it back on is the operator's "
        "decision."))
if problems:
    print()
    for p in problems:
        print("PROBLEM:", p)
    print()
    print(json.dumps(d, indent=1, sort_keys=True))
    write_up(findings)
    raise SystemExit(1)
raise SystemExit(0)
PY
