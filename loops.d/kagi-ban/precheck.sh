#!/usr/bin/env bash
# kagi-ban precheck — trusted deterministic gathering (script→agent pattern).
# Runs the Automic Vault scanner READ-ONLY via bin/probe av-scan, diffs against
# the committed baseline, emits a digest for the engine. All counts are
# computed HERE (model-emitted metrics get believed — house gotcha).
set -euo pipefail

probe_rc=0
"$LOOPS_ROOT/bin/probe" av-scan --out "$OUT_DIR/scan.json" || probe_rc=$?
if [ "$probe_rc" -eq 75 ]; then
  echo "ERROR: av-scan probe transport failed (llm unreachable)" >&2
  exit 1
elif [ "$probe_rc" -ne 0 ]; then
  exit 1
fi

mkdir -p "$OUT_DIR/loop-data.commit"

python3 - "$OUT_DIR/scan.json" "$LOOPS_ROOT/state/loop-data/kagi-ban/scan-prev.json" \
  "$OUT_DIR/loop-data.commit/scan-prev.json" <<'PY'
import hashlib
import json
import os
import shutil
import sys

scan_path, prev_path, commit_path = sys.argv[1:4]
sys.path.insert(0, os.path.join(os.environ["LOOPS_ROOT"], "bin"))
import script_contract as sc

def load_scan(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        print(f"ERROR: current scan JSON unparseable: {exc}", file=sys.stderr)
        sys.exit(1)

def current_findings(doc):
    return doc.get("findings") or []

def previous_findings(path):
    try:
        with open(path) as f:
            return json.load(f).get("findings") or []
    except (OSError, ValueError):
        return []

def keys(findings):
    """finding key: av:<source>:<sha8 of sorted affected paths> (no line
    numbers — volatile identity is forbidden, LOOP_AUTHORING §2)."""
    out = {}
    for item in findings:
        paths = sorted(a.get("path") or "" for a in item.get("affected") or [])
        digest = hashlib.sha256("|".join(paths).encode()).hexdigest()[:8]
        key = f"av:{item.get('source')}:{digest}"
        out[key] = {"source": item.get("source"), "severity": item.get("severity"),
                    "paths": paths}
    return out

scan_doc = load_scan(scan_path)
av_version = scan_doc.get("probe_av_version") or "unknown"
current = keys(current_findings(scan_doc))
previous = keys(previous_findings(prev_path))
new = sorted(set(current) - set(previous))
resolved = sorted(set(previous) - set(current))
ongoing = sorted(set(current) & set(previous))
sev_high = sum(1 for v in current.values() if v["severity"] in ("high", "critical"))
sev_med = sum(1 for v in current.values() if v["severity"] == "medium")
first_run = not previous

print(f"av_version: {av_version}")
print(f"counts: total={len(current)} high={sev_high} medium={sev_med} "
      f"new={len(new)} resolved={len(resolved)} ongoing={len(ongoing)} "
      f"first_run={'yes' if first_run else 'no'}")
print()
print("CURRENT EXPOSURES (finding_id | severity | source | paths) — the engine")
print("re-emits EVERY line below as a finding with exactly this finding_id:")
for key in sorted(current):
    item = current[key]
    label = "NEW" if key in new else "ONGOING"
    print(f"{label} {key} | {item['severity']} | {item['source']} | {';'.join(item['paths'])}")
for key in resolved:
    item = previous[key]
    print(f"RESOLVED {key} | was {item['severity']} | {item['source']}")

shutil.copyfile(scan_path, commit_path)

# The whole report is known here, so this script writes the contract and the
# runner skips the engine (INTERFACES §4.1 step 4a). prompt.md is the fallback
# for a run with no contract file and states these same rules.
SEVERITY = {"high": "alert", "critical": "alert", "medium": "warn"}
PATHS_SHOWN = 6

def path_list(paths):
    shown = "; ".join(paths[:PATHS_SHOWN])
    extra = len(paths) - PATHS_SHOWN
    return shown + (f"; and {extra} more" if extra > 0 else "")

def title_of(item):
    extra = len(item["paths"]) - 1
    more = f" (+{extra} more)" if extra > 0 else ""
    return f"{item['source']} — {item['paths'][0] if item['paths'] else 'no path'}{more}"

findings = []
for key in sorted(current):
    item = current[key]
    label = "NEW" if key in new else "ONGOING"
    appeared = " — appeared since the previous scan" if key in new and not first_run else ""
    findings.append(sc.finding(
        key, title_of(item), SEVERITY.get(item["severity"], "info"),
        f"{label} ({item['severity']}){appeared}: {path_list(item['paths'])}"))

if not current:
    headline = "no exposures" + (f"; {len(resolved)} resolved" if resolved else "")
    reason = "clean"
elif first_run:
    headline = f"{len(current)} exposures ({sev_high} high); first scan, baseline set"
    reason = "exposures_present"
else:
    headline = f"{len(current)} exposures ({sev_high} high); {len(new)} new, {len(resolved)} resolved"
    reason = "new_exposures" if new else "exposures_present"

report = [f"Automic Vault {av_version}: {len(current)} current exposures "
          f"({sev_high} high, {sev_med} medium)."]
if first_run:
    report.append("First scan: every exposure is listed as new and becomes the baseline.")
else:
    if new:
        report.append("New since the previous scan:")
        report += [f"- {title_of(current[key])} (`{key}`)" for key in new]
    else:
        report.append("Nothing new since the previous scan.")
    if resolved:
        report.append("Resolved since the previous scan:")
        report += [f"- {previous[key]['source']} (`{key}`, was {previous[key]['severity']})"
                   for key in resolved]
    report.append(f"{len(ongoing)} ongoing. The full inventory is on the report page.")

sc.write(
    status=sc.status_from_findings(findings),
    status_reason=reason,
    headline=headline,
    report_markdown="\n".join(report),
    metrics={"av": {"total": len(current), "high": sev_high, "medium": sev_med,
                    "new": len(new), "resolved": len(resolved), "ongoing": len(ongoing)}},
    findings=findings,
)
PY
