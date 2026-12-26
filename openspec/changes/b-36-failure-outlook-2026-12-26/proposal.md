## Why

Four loops were failing on 2026-12-26 and three could not say why: the runner deleted the precheck's
stderr. One had retried a job that needs a person 5,951 times in nine weeks. User-made pauses had no
recorded reason, so status checks kept raising them. The patch check ran on llm under launchd, was
dead for five weeks after a reboot, and called days-old versions "ready, 41 days".

## What Changes

- The runner keeps precheck stderr, puts a one-line reason in the headline, and records
  `failure_kind` (`retry` or `terminal`). A terminal failure pauses the loop with the reason.
- `loopctl pause` records who, when and why. A pause by the user is settled: never stale, never
  needing attention, skipped by loop-sensei.
- infra-updates runs on firstparty through a probe on llm, counts the hold per version, covers
  rustcombat, and reports stalled automatic updates.
- Fixes: competitor-pulse (silent grep), dev-asks-watch (one unreadable repo hid the other).

## Capabilities

### New Capabilities
- `failure-outlook`: failed runs carry a reason and an outlook; pauses carry an owner and a reason.

## Impact

- `bin/{run-loop.sh,failure.py,loopctl,db.py,loopconf.py}`, `dashboard/generate.py`,
  `docs/INTERFACES.md` §3, §4.1, §4.7, §5, §8, §10.
- One additive column, `runs.failure_kind`. An older checkout rejects the new `loop.conf` keys, so
  both hosts must be on this commit.
