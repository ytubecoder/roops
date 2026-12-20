#!/usr/bin/env python3
"""bin/script_contract.py — the script-authored contract (INTERFACES §4.1 step 4a).

A precheck that already knows the whole answer writes the tier-1 contract itself
to `$OUT_DIR/contract.script.json`; the runner then skips the engine and promotes
that file through the same validation, suppression and promotion path an engine
emission takes. This module is the ONE writer every such precheck uses, so no
loop hand-rolls the envelope (schema_version, run_id, metrics-as-string).

Three uses:
  - importable (python prechecks):
        sys.path.insert(0, os.path.join(os.environ["LOOPS_ROOT"], "bin"))
        import script_contract as sc
        sc.write(status="ok", status_reason="clean", headline="...",
                 report_markdown="...", metrics={"n": 1},
                 findings=[sc.finding("a:b", "title", "warn", "detail")])
  - CLI `write` (bash prechecks): same fields as flags; findings as repeated
    `--finding 'id|severity|title|detail'` or a JSON array in `--findings-file`.
  - CLI `adopt` (runner only): redact every string of a script contract and
    stage it as contract.json.tmp.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from redact import redact  # noqa: E402

FILENAME = "contract.script.json"
STATUSES = ("ok", "warn", "alert")
SEVERITIES = ("info", "warn", "alert")
_SEVERITY_RANK = {"info": 0, "warn": 1, "alert": 2}
_SEVERITY_STATUS = {"info": "ok", "warn": "warn", "alert": "alert"}


def finding(finding_id, title, severity, detail=""):
    """One finding object; raises ValueError on a bad id or severity."""
    if not isinstance(finding_id, str) or not finding_id.strip():
        raise ValueError("finding_id must be a non-empty string")
    if severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}, got {severity!r}")
    return {
        "finding_id": finding_id,
        "title": str(title),
        "severity": severity,
        "detail": str(detail),
    }


def status_from_findings(findings, default="ok"):
    """Highest finding severity as a status (`info` counts as `ok`)."""
    if not findings:
        return default
    top = max(findings, key=lambda f: _SEVERITY_RANK[f["severity"]])
    return _SEVERITY_STATUS[top["severity"]]


def build(
    status,
    status_reason,
    headline,
    report_markdown,
    metrics=None,
    findings=None,
    run_id=None,
):
    """The contract object. `metrics` is a dict; it is serialized to the string
    the schema requires."""
    run_id = run_id or os.environ.get("RUN_ID") or ""
    if not run_id:
        raise ValueError("run_id missing (RUN_ID is exported to every precheck)")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
    findings = list(findings or [])
    seen = set()
    for item in findings:
        finding(
            item.get("finding_id"),
            item.get("title", ""),
            item.get("severity"),
            item.get("detail", ""),
        )
        if item["finding_id"] in seen:
            raise ValueError(f"duplicate finding_id {item['finding_id']!r}")
        seen.add(item["finding_id"])
    if metrics is None:
        metrics = {}
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be a dict")
    return {
        "schema_version": 1,
        "run_id": run_id,
        "status": status,
        "status_reason": str(status_reason),
        "headline": " ".join(str(headline).split()),
        "report_markdown": str(report_markdown),
        "metrics": json.dumps(metrics, sort_keys=True),
        "findings": findings,
    }


def write(
    status,
    status_reason,
    headline,
    report_markdown,
    metrics=None,
    findings=None,
    run_id=None,
    out_dir=None,
):
    """Build the contract and write it atomically. Returns the path.

    Returns None and writes nothing when there is no run id: the precheck was
    started by hand, outside the runner, and a contract belongs to a run.
    """
    if not (run_id or os.environ.get("RUN_ID")):
        return None
    out_dir = out_dir or os.environ.get("OUT_DIR") or ""
    if not out_dir:
        raise ValueError("out_dir missing (OUT_DIR is exported to every precheck)")
    contract = build(
        status, status_reason, headline, report_markdown, metrics, findings, run_id
    )
    path = os.path.join(out_dir, FILENAME)
    tmp = path + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(contract, handle, indent=2)
        handle.write("\n")
    os.chmod(tmp, 0o600)
    os.rename(tmp, path)
    return path


def _redact_tree(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_tree(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact_tree(item) for key, item in value.items()}
    return value


def adopt(src, dst):
    """Stage a script contract for validation, redacting every string (§4.4).

    `metrics` is a serialized JSON object, so it is redacted value by value and
    reserialized; a line-eating redaction over the raw string would break it. A
    file that does not parse is copied as it is, so validation names the error.
    """
    with open(src, "rb") as handle:
        raw = handle.read()
    try:
        contract = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        contract = None
    if isinstance(contract, dict):
        metrics = contract.get("metrics")
        out = {
            key: _redact_tree(item)
            for key, item in contract.items()
            if key != "metrics"
        }
        if "metrics" in contract:
            try:
                parsed = json.loads(metrics)
                out["metrics"] = json.dumps(_redact_tree(parsed), sort_keys=True)
            except (TypeError, ValueError):
                out["metrics"] = metrics
        raw = (json.dumps(out, indent=2) + "\n").encode("utf-8")
    with open(dst, "wb") as handle:
        handle.write(raw)
    os.chmod(dst, 0o600)


def _parse_finding_arg(text):
    parts = text.split("|", 3)
    if len(parts) != 4:
        raise ValueError(f"--finding needs 'id|severity|title|detail', got {text!r}")
    finding_id, severity, title, detail = (part.strip() for part in parts)
    return finding(finding_id, title, severity, detail)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    write_p = sub.add_parser("write", help="write $OUT_DIR/contract.script.json")
    write_p.add_argument(
        "--status",
        default=None,
        help="ok|warn|alert; default: highest finding severity",
    )
    write_p.add_argument("--status-reason", required=True, dest="status_reason")
    write_p.add_argument("--headline", required=True)
    write_p.add_argument("--report", default=None, help="report markdown text")
    write_p.add_argument("--report-file", default=None, dest="report_file")
    write_p.add_argument("--metrics-json", default="{}", dest="metrics_json")
    write_p.add_argument(
        "--finding",
        action="append",
        default=[],
        help="'id|severity|title|detail' (repeatable)",
    )
    write_p.add_argument("--findings-file", default=None, dest="findings_file")
    write_p.add_argument("--out-dir", default=None, dest="out_dir")
    write_p.add_argument("--run-id", default=None, dest="run_id")

    adopt_p = sub.add_parser("adopt", help="(runner) redact + stage a script contract")
    adopt_p.add_argument("--in", required=True, dest="src")
    adopt_p.add_argument("--out", required=True, dest="dst")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "adopt":
            adopt(args.src, args.dst)
            return 0
        findings = [_parse_finding_arg(text) for text in args.finding]
        if args.findings_file:
            with open(args.findings_file) as handle:
                findings.extend(json.load(handle))
        if args.report_file:
            with open(args.report_file) as handle:
                report = handle.read()
        else:
            report = args.report or ""
        status = args.status or status_from_findings(findings)
        write(
            status,
            args.status_reason,
            args.headline,
            report,
            json.loads(args.metrics_json),
            findings,
            args.run_id,
            args.out_dir,
        )
        return 0
    except (OSError, ValueError) as exc:
        print(f"script_contract: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
