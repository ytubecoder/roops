#!/usr/bin/env bash
# gc-health-watch/precheck.sh — THIS SCRIPT IS THE JOB (type=watchdog,
# docs/INTERFACES.md §4.1). It reads one probe, decides pass/fail
# deterministically, and exits non-zero only when a real condition is present.
# The engine is never asked to judge whether the stack is healthy — that is
# already in the probe's findings list. It is only asked to write the alarm
# up when the script has already decided there is one.
#
# Why this loop exists: the X agent was logged out 13 of 31 August days and
# for a 53-hour stretch 2026-08-31 → 09-02; a deleted Chrome ownership marker
# then killed every write for 2026-09-02 with the session healthy. The agent
# itself wrote both conditions into its memory files every hour. Nobody read
# them.
set -euo pipefail

INPUTS="${OUT_DIR:?OUT_DIR required}/inputs"
mkdir -p "$INPUTS"

echo "# gc-health-watch precheck — $(date -u +%Y-%m-%dT%H:%M:%SZ)"

if ! "$LOOPS_ROOT/bin/probe" gc-health-read --out "$INPUTS/gc-health.json" 2>"$INPUTS/gc-health.err"; then
  echo "PROBE TRANSPORT FAILED — could not reach the probe host (llm)."
  echo "This is an input gap and not evidence of health. Do not report the"
  echo "stack as healthy on the strength of a failed probe."
  echo
  sed -n '1,20p' "$INPUTS/gc-health.err" 2>/dev/null || true
  python3 "$LOOPS_ROOT/bin/script_contract.py" write \
    --status-reason probe_transport_failed \
    --headline "Growth Console health not read: the probe host (llm) is unreachable" \
    --report "The gc-health-read probe could not reach the probe host (llm), so nothing was read this run. This is an input gap, not evidence of health: schedules, OpenTwins and Postiz are all dark until the probe channel is back." \
    --metrics-json '{"findings.alert": 0, "findings.warn": 1}' \
    --finding "probe:transport-failed|warn|Probe host unreachable|$(sed -n '1,3p' "$INPUTS/gc-health.err" 2>/dev/null | tr '\n|' '  ' | cut -c1-300)" || true
  exit 1
fi

python3 - "$INPUTS/gc-health.json" <<'PY'
import json, os, sys

sys.path.insert(0, os.path.join(os.environ["LOOPS_ROOT"], "bin"))
import script_contract as sc

with open(sys.argv[1]) as fh:
    d = json.load(fh)

print(f"probe generated {d.get('generated_at') or '?'}")
print()

sections = d.get("sections") or {}


def section_error(block):
    if isinstance(block, dict):
        return block.get("error")
    return None


sch = sections.get("schedules") if isinstance(sections.get("schedules"), dict) else {}
rows = sch.get("rows") or []
rows_all = rows
excluded = sch.get("excluded") or []
print(f"## schedules ({len(rows)} rows examined · {len(excluded)} excluded by policy)")
err = section_error(sch)
if err:
    print(f"  ERROR: {err}")
else:
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "")
        name = str(row.get("name") or "")
        last_ok = row.get("last_ok") or "-"
        line = f"  {status:<10} {name:<36} last ok {last_ok}"
        if status == "overdue":
            line += f"  expected {row.get('schedule') or '-'}"
        print(line)
    parts = []
    for item in excluded:
        if isinstance(item, dict):
            n = item.get("name") or ""
            r = item.get("reason") or ""
            parts.append(f"{n} ({r})" if r else n)
        else:
            parts.append(str(item))
    if parts:
        print("  excluded: " + "; ".join(parts))
print()

ot = sections.get("opentwins") if isinstance(sections.get("opentwins"), dict) else {}
print("## opentwins")
err = section_error(ot)
if err:
    print(f"  ERROR: {err}")
else:
    ses = ot.get("session") if isinstance(ot.get("session"), dict) else {}
    if ses:
        print(
            f"  session: {ses.get('state')} since {ses.get('since')} UTC "
            f"(as of {ses.get('as_of')} UTC, {ses.get('consecutive')} consecutive)"
        )
    for day in ot.get("launches") or []:
        if not isinstance(day, dict):
            continue
        print(
            f"  launches {day.get('day')} UTC: runs {day.get('runs')} · "
            f"launched {day.get('launched')} · quit {day.get('quit')} · "
            f"deferred {day.get('deferred')} · cdp-errors {day.get('cdp_errors')}"
        )
    tasks = ot.get("tasks") if isinstance(ot.get("tasks"), dict) else {}
    if tasks:
        counts = tasks.get("counts") if isinstance(tasks.get("counts"), dict) else {}
        print(
            f"  tasks {tasks.get('for_date')}: done {counts.get('done', 0)} · "
            f"failed {counts.get('failed', 0)} · pending {counts.get('pending', 0)} · "
            f"typedLen:0 in {tasks.get('typed_len_zero', 0)}"
        )
print()

pz = sections.get("postiz") if isinstance(sections.get("postiz"), dict) else {}
print("## postiz")
err = section_error(pz)
if err:
    print(f"  ERROR: {err}")
else:
    bits = []
    for integ in pz.get("integrations") or []:
        if not isinstance(integ, dict):
            continue
        ident = integ.get("identifier") or "?"
        bits.append(f"{ident} {'disabled' if integ.get('disabled') else 'ok'}")
    print("  integrations: " + (" · ".join(bits) if bits else "(none)"))
    posts = pz.get("posts") if isinstance(pz.get("posts"), dict) else {}
    total = posts.get("total", 0)
    extra = " (queue empty)" if not total else ""
    print(f"  posts last {posts.get('window_days', 14)}d: {total} total{extra}")
print()

findings = d.get("findings") or []
print(f"## findings ({len(findings)})")
for f in findings:
    if not isinstance(f, dict):
        continue
    sev = str(f.get("severity") or "").upper()
    fid = f.get("id") or ""
    detail = f.get("detail") or ""
    print(f"[{sev}] {fid} — {detail}")

findings = [f for f in findings if isinstance(f, dict) and f.get("id")]
if not findings:
    raise SystemExit(0)

# The alarm is decided above, so this script also writes it up and the runner
# skips the engine (INTERFACES §4.1 step 4a). One entry per finding family:
# (id test, title, what the human does). prompt.md is the fallback for a run
# with no contract file and states these same rules. This loop never acts.
FAMILIES = [
    (lambda i: i.startswith("gc:") and i.endswith(":error"), "{name} is in error",
     "Restarting the scraper or fixing the selector is a same-day human chore."),
    (lambda i: i.startswith("gc:") and i.endswith(":overdue"), "{name} is overdue",
     "The routine has not succeeded on its expected schedule; check why it stopped."),
    (lambda i: i == "opentwins:twitter:logged-out", "X agent is logged out",
     "Re-login is human-only: run x-ads-tools/ot-chrome-start.sh on the ot-twitter Chrome. "
     "Never launch raw Chrome on the ot-twitter profile; that destroys the cookie jar."),
    (lambda i: i == "opentwins:twitter:locked", "X account is locked",
     "Unlocking needs email verification in a real browser."),
    (lambda i: i == "opentwins:twitter:launch-cycle-stalled", "X agent Chrome launch cycle stalled",
     "The daemon is attached to a stale window it does not own, so every write fails "
     "silently. Usually a deleted ~/.opentwins/locks/chrome-ot-twitter.pid. Repair: "
     "OT_OWNER=<owner> x-ads-tools/ot-chrome-start.sh --finish."),
    (lambda i: i == "opentwins:twitter:cdp-errors", "X agent browser errors piled up",
     "Navigate or evaluate calls failed on the judged day. This is not a logout."),
    (lambda i: i == "opentwins:twitter:writes-failing", "X agent writes are failing",
     "No task finished and several failed; often the launch-cycle stall."),
    (lambda i: i == "opentwins:twitter:paste-failures", "X agent paste failures",
     "A known per-surface bug (typedLen:0); informational unless it spreads."),
    (lambda i: i.startswith("postiz:") and i.endswith(":disabled"), "Postiz {name} is disabled",
     "Reconnect is human-only, in the Postiz UI."),
    (lambda i: i.startswith("postiz:") and i.endswith(":post-error"), "Postiz {name} has posts in error",
     "Open the listed posts in Postiz and republish or delete them."),
    (lambda i: i.startswith("postiz:") and i.endswith(":post-missed"), "Postiz {name} missed its publish time",
     "Queued posts are past due; check the Postiz worker."),
    (lambda i: i.startswith("probe:") and i.endswith("-read-failed"), "{name} could not be read",
     "That channel is dark this run. It is an input gap, not evidence of health."),
]


def describe(fid):
    parts = fid.split(":")
    name = parts[1] if len(parts) > 1 else fid
    if fid.startswith("probe:"):
        name = name.replace("-read-failed", "")
    name = name.replace("-", " ")
    for test, title, action in FAMILIES:
        if test(fid):
            title = title.format(name=name)
            return title[0].upper() + title[1:], action
    return fid, "Unrecognised condition; read the detail."


out, alerts, warns = [], [], []
for f in findings:
    severity = str(f.get("severity") or "").lower()
    if severity not in sc.SEVERITIES:
        severity = "warn"
    title, action = describe(f["id"])
    detail = str(f.get("detail") or "").strip()
    if detail and detail[-1] not in ".!?":
        detail += "."
    out.append(sc.finding(f["id"], title, severity, f"{detail} {action}".strip()))
    (alerts if severity == "alert" else warns).append(title)

counts = [(len(alerts), "alert"), (len(warns), "warning")]
tally = " and ".join(f"{n} {word}{'s' if n != 1 else ''}" for n, word in counts if n)
# Headline: the agent/Postiz/probe conditions by name (alerts first), then the
# routine rows as counts, so the worst single condition leads.
ranked = sorted(out, key=lambda item: item["severity"] != "alert")
named = [item["title"] for item in ranked if not item["finding_id"].startswith("gc:")]
in_error = sum(item["finding_id"].endswith(":error") for item in out if item["finding_id"].startswith("gc:"))
overdue = sum(item["finding_id"].endswith(":overdue") for item in out if item["finding_id"].startswith("gc:"))
parts = named[:2]
if len(named) > 2:
    parts.append(f"{len(named) - 2} more")
if in_error:
    parts.append(f"{in_error} routine{'s' if in_error != 1 else ''} in error")
if overdue:
    parts.append(f"{overdue} routine{'s' if overdue != 1 else ''} overdue")
headline = "; ".join(parts)
report = [f"Growth Console stack: {tally}. This loop alerts and never acts."]
for label, severity in (("Alerts", "alert"), ("Warnings", "warn")):
    rows = [item for item in out if item["severity"] == severity]
    if rows:
        report.append("")
        report.append(f"**{label}**")
        report += [f"- {item['title']} — {item['detail']}" for item in rows]

ses = ot.get("session") if isinstance(ot.get("session"), dict) else {}
launch_days = sorted(
    (day for day in ot.get("launches") or [] if isinstance(day, dict)),
    key=lambda day: str(day.get("day") or ""),
)
posts = pz.get("posts") if isinstance(pz.get("posts"), dict) else {}
sc.write(
    status=sc.status_from_findings(out),
    status_reason="conditions_present",
    headline=headline,
    report_markdown="\n".join(report),
    metrics={
        "findings.alert": len(alerts),
        "findings.warn": len(warns),
        "schedules.error_rows": sum(
            1 for row in rows_all if isinstance(row, dict) and row.get("status") == "error"),
        "schedules.overdue_rows": sum(
            1 for row in rows_all if isinstance(row, dict) and row.get("status") == "overdue"),
        "opentwins.session": 1 if ses.get("state") in ("logged_out", "locked") else 0,
        "opentwins.launched_latest_day": int((launch_days[-1].get("launched") if launch_days else 0) or 0),
        "postiz.error_posts": len(posts.get("error") or []),
        "postiz.missed_posts": len(posts.get("missed") or []),
    },
    findings=out,
)
raise SystemExit(1)
PY
