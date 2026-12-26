# Product Backlog — Loops

## WIP

### B-36: Loops record why they failed, whether they will retry, and why they are paused; patch check moves to firstparty
Priority: high | Status: in-progress
Failed runs keep the precheck error, say retry or terminal; terminal and repeated failures pause the loop with a reason; user pauses are not re-raised. infra-updates runs on firstparty, ages each version, covers rustcombat.

## For Review

### B-04: Roops rebrand: landing site + UI concept (pancaking, ledger, tokonoma, engawa)
Priority: medium | Status: for-review

### B-05: Dashboard failure surfacing: error_detail on page, agent-handoff block, inline report drawer
Priority: medium | Status: for-review

### B-06: loop-sensei: fleet examiner loop — built, verified (real-engine planted-failure runs), installed to launchd
Priority: medium | Status: for-review

### B-07: Garden dashboard: roops design applied to generate.py (stamps, tokonoma, 巡/休 install state; §10 style+staleness amendment)
Priority: medium | Status: for-review

### B-08: Report pages (third output tier) + kagi-ban pilot loop
Priority: medium | Status: for-review

### B-09: set-schedule: best-effort dashboard regen (false 400 fix) + close §10 paused-staleness question
Priority: medium | Status: for-review

### B-10: Report-pages follow-up wave: KV single-sourcing, kit.css as the real kit, self-containment by reference
Priority: medium | Status: for-review

### B-11: Dashboard: mockup-parity right-side controls (rounds switch + hanko finding buttons)
Priority: medium | Status: for-review

### B-12: Skill import (loopctl import) + agent surface: tags, provenance, AXI CLI, loops skill
Priority: medium | Status: for-review

### B-14: WP1 garden reorg: accordion rows, English glosses, retire reports.html (docs/workpackages/2026-08-02-wp1-garden-reorg.md)
Priority: high | Status: for-review

### B-15: WP2 garden dark mode: token dark values + theme toggle (docs/workpackages/2026-08-02-wp2-dark-mode.md)
Priority: medium | Status: for-review

### B-16: WP3 pagekit unification: kit.css on shared tokens + token drift test (docs/workpackages/2026-08-02-wp3-pagekit-unification.md)
Priority: medium | Status: for-review

### B-17: Loop ownership: required-but-assumed owner= field, set-owner verb, garden owner chips + dynamic filtering
Priority: medium | Status: for-review

### B-18: kagami loop — public mock-garden mirror (generate.py --now, fixture builder, auto-PR to Pages repo, snapshot report page)
Priority: medium | Status: for-review

### B-19: Garden: filters into kicker (note removed), compact events strip, recency sort (new loops to top)
Priority: medium | Status: for-review

### B-20: kagami: parity gate — public mirror must exercise the real garden's full feature surface
Priority: high | Status: for-review

### B-21: tailnet-zones loop: generated zone diagram page (owner network-system)
Priority: medium | Status: for-review

### B-22: Garden console live at tailnet URL: allow-host gate, Caddy proxy + static fallback, 6h preset
Priority: medium | Status: for-review

### B-23: Make roops repo public: scrub identity/tailnet from history, publish
Priority: high | Status: for-review

### B-24: systemd install backend so the fleet can run on Linux (firstparty)
Priority: high | Status: for-review

### B-25: Linux port: app/loop separation, host requirements, remote probes, firstparty cutover
Priority: high | Status: for-review

### B-29: Align Google ads loops with versioned conversion evidence and exact targets
Priority: medium | Status: for-review

### B-30: Preserve successful-sync evidence in scheduled ads reviews
Priority: medium | Status: for-review

### B-31: Include native Search query and keyword evidence in existing Google check-ins
Priority: medium | Status: for-review

### B-32: GTM daily evidence learning and weekly public research
Priority: high | Status: for-review

### B-33: GTM wider-web and Reddit evidence with source-family coverage
Priority: high | Status: for-review

### B-34: Garden activity strip shows each loop's latest run, with first runs and installs labelled
Priority: medium | Status: for-review

### B-35: Script-written reports: loops whose model only copies the script's output finish without a model call
Priority: medium | Status: for-review
Tags: harness
Six loops (vecomap-unmapped, kagi-ban, tailnet-zones, gc-health-watch, drip-scheduler, dapodcast-mamori) plus hello-loop spend about 3.7M tokens per 30 days re-typing what their precheck already computed. Let a precheck write the full contract (findings included) so the runner skips the model; the model stays as fallback.

## Backlog

### B-03: Ads loops phase 1 — RESCOPE: only the GC "run all five" button is left
Priority: low | Status: proposed
Two of the three original parts are resolved and were verified live 2026-09-06: runs now produce an action set ~88-97% of the time (was ~50%), and all five ads loops are installed with timers firing on firstparty (the launchd gap died with the B-25 cutover). The `/schedules` duplicate check-in rows are gone. What remains is a convenience only: one Growth Console button that triggers all five loops, which B-13's per-loop run-now already covers from the harness side. That residual belongs to maguyva-marketing's backlog, not this one — close or move.

## Ideas

### B-26: kagami GitHub auth through the console instead of a hand-pasted PAT
Priority: medium | Status: proposed
Generalissimo asked for this directly: "make the gh process go through the UI like a real app" — a GitHub OAuth device flow or GitHub App install driven from the garden console, replacing the fine-grained PAT written by hand to `~/.config/roops-kagami/pat` (procedure: `docs/KAGAMI_SETUP.md`). Needs an `docs/INTERFACES.md` §13 amendment first, because the console would hold a credential for the first time.

### I-01: Fleet dead-man alarm: one alert when any armed loop misses its expected firing
Priority: medium | Status: proposed
Shape (for review, B-25 follow-up): a tiny scheduled check OUTSIDE the fleet's own scheduler that reads state/loops.sqlite and fails loudly when any loop with unit files present + enabled has no run row within (expected_interval_s + grace) — i.e. the garden's existing 'stale' derivation, but pushed, not pulled. Push target: one channel the generalissimo actually sees (proposal: a message via the existing PushNotification/mobile path, or an email through gc), deduped per loop per day. Runs on firstparty as loops-deadman.timer (systemd) with OnBootSec so a reboot does not silence it; a second, cross-host probe from llm ( ping of the guest console /api/state) covers the guest itself being down. Open question in OPEN_THREADS: push-not-pull heartbeat agreement across services.

## Bugs

### B-27: dashboard "next run" is computed in UTC against local-time schedules
Priority: medium | Status: proposed
`dashboard/generate.py` (~lines 406-445) derives the next firing in UTC while loop schedules are declared in local time, so the garden can show a next-run that is hours off. Cosmetic on the dashboard, but it is the number a human uses to decide whether a loop is late.

### B-28: all five ads-loop prompts mint an action id for input-gap problems
Priority: medium | Status: proposed
Settled rule: actions come strictly from campaign report recommendations (the DMP/CRO pattern); infrastructure and input problems are run status and mint no id. Every one of the five ads loops still instructs "raise ONE action about the input gap" in its `prompt.md`. Verified still present 2026-09-06. Removing it is approved work, not an open question — it was mis-filed as a design thread rather than a defect.

## Icebox

## Done

### B-01: Lane A pilot: record engine cost per run
Priority: medium | Status: done
Commit: 5e74eae
Spec: A:b-01-lane-a-pilot-record-engine-cost-per-run
Verified: exit=0 commit=5e74eae at=2026-07-23T02:33:16 cmd=tests/run-tests.sh
    passed: 158, failed: 0
    == /Users/llm/projects/loops/tests/test_examples.sh ==
    == tests/test_examples.sh: examples/hello-loop e2e (fake engine) ==
    == tests/test_examples.sh: examples/hello-watchdog e2e (fake engine) ==
    passed: 35, failed: 0
    == /Users/llm/projects/loops/tests/test_runner.sh ==
    == bin/run-loop.sh: completed ok/warn/alert ==
    == bin/run-loop.sh: skipped-overlap ==
    == bin/run-loop.sh: precheck (agent) ==
    == bin/run-loop.sh: watchdog ==
    == bin/run-loop.sh: engine-timeout / stale-green ==
    == bin/run-loop.sh: contract-violation ==
    == bin/run-loop.sh: transient retry / non-retried failures ==
    == bin/run-loop.sh: harness-error ==
    == bin/run-loop.sh: suppression / idempotence ==
    == bin/run-loop.sh: retention pruning ==
    == bin/run-loop.sh: enabled=false ==
    == bin/run-loop.sh: --dry-run ==
    == bin/run-loop.sh: prompt composition ==
    passed: 115, failed: 0

### B-02: Declare the verify command in WORKFLOW.toml
Priority: medium | Status: done
Commit: 5e74eae
Add [verify] to WORKFLOW.toml so the Ticket Takeaway close gate runs tests/run-tests.sh deterministically instead of each agent improvising a test command. Config only — the loops harness itself behaves identically. Spec: C:none - config only: adds WORKFLOW.toml [verify]; no loops harness behaviour changes, so no spec delta Verified: exit=0 commit=5e74eae at=2026-07-23T02:35:21 cmd=tests/run-tests.sh passed: 158, failed: 0 == /Users/llm/projects/loops/tests/test_examples.sh == == tests/test_examples.sh: examples/hello-loop e2e (fake engine) == == tests/test_examples.sh: examples/hello-watchdog e2e (fake engine) == passed: 35, failed: 0 == /Users/llm/projects/loops/tests/test_runner.sh == == bin/run-loop.sh: completed ok/warn/alert == == bin/run-loop.sh: skipped-overlap == == bin/run-loop.sh: precheck (agent) == == bin/run-loop.sh: watchdog == == bin/run-loop.sh: engine-timeout / stale-green == == bin/run-loop.sh: contract-violation == == bin/run-loop.sh: transient retry / non-retried failures == == bin/run-loop.sh: harness-error == == bin/run-loop.sh: suppression / idempotence == == bin/run-loop.sh: retention pruning == == bin/run-loop.sh: enabled=false == == bin/run-loop.sh: --dry-run == == bin/run-loop.sh: prompt composition == passed: 115, failed: 0
Spec: C:none - config only: adds WORKFLOW.toml [verify]; no loops harness behaviour changes, so no spec delta
Verified: exit=0 commit=5e74eae at=2026-07-23T02:35:21 cmd=tests/run-tests.sh
    passed: 158, failed: 0
    == /Users/llm/projects/loops/tests/test_examples.sh ==
    == tests/test_examples.sh: examples/hello-loop e2e (fake engine) ==
    == tests/test_examples.sh: examples/hello-watchdog e2e (fake engine) ==
    passed: 35, failed: 0
    == /Users/llm/projects/loops/tests/test_runner.sh ==
    == bin/run-loop.sh: completed ok/warn/alert ==
    == bin/run-loop.sh: skipped-overlap ==
    == bin/run-loop.sh: precheck (agent) ==
    == bin/run-loop.sh: watchdog ==
    == bin/run-loop.sh: engine-timeout / stale-green ==
    == bin/run-loop.sh: contract-violation ==
    == bin/run-loop.sh: transient retry / non-retried failures ==
    == bin/run-loop.sh: harness-error ==
    == bin/run-loop.sh: suppression / idempotence ==
    == bin/run-loop.sh: retention pruning ==
    == bin/run-loop.sh: enabled=false ==
    == bin/run-loop.sh: --dry-run ==
    == bin/run-loop.sh: prompt composition ==
    passed: 115, failed: 0

### B-13: Dashboard run-now button — fire a loop run from the garden page (phase-1 manual trigger)
Priority: medium | Status: done
Commit: e2d563e
Spec: B:b-13-dashboard-run-now-2026-08-02
Verified: exit=0 commit=e2d563e at=2026-08-03T12:22:51 cmd=tests/run-tests.sh
    == bin/run-loop.sh: skipped-overlap ==
    == bin/run-loop.sh: precheck (agent) ==
    == bin/run-loop.sh: watchdog ==
    == bin/run-loop.sh: engine-timeout / stale-green ==
    == bin/run-loop.sh: contract-violation ==
    == bin/run-loop.sh: transient retry / non-retried failures ==
    == bin/run-loop.sh: harness-error ==
    == bin/run-loop.sh: suppression / idempotence ==
    == bin/run-loop.sh: retention pruning ==
    == bin/run-loop.sh: enabled=false ==
    == bin/run-loop.sh: schedule=manual (IMPORTANT #2b) ==
    == bin/run-loop.sh: --dry-run ==
    == bin/run-loop.sh: prompt composition ==
    == bin/run-loop.sh: start-of-run non-blocking dashboard regen ==
    passed: 135, failed: 0
    == /Users/llm/projects/loops/tests/test_runner_pages.sh ==
    test_runner_pages: passed=23 failed=0
    == /Users/llm/projects/loops/tests/test_skill_import_e2e.sh ==
    == tests/test_skill_import_e2e.sh: import -> two runs -> finding_id stability ==
    passed: 16, failed: 0

## Won't Do

