## Decisions

1. **A file, not a new loop type.** `type=agent|watchdog` is unchanged. The contract file's
   presence is the switch, so a script bug that writes nothing falls back to the engine rather
   than failing the run, and conversion is per loop with no config migration.
2. **Same gate as the engine.** The script contract goes through `validate_contract.py` with
   `--expect-run-id`, then the unchanged findings upsert, suppression and promotion. A bad file is
   `contract-violation`. Nothing downstream knows who wrote the contract.
3. **Where it applies.** Wherever the engine would have run, plus a watchdog's exit 0. A failed
   `type=agent` precheck stays `precheck-failed`: the script said it could not do its job.
   A watchdog's non-zero exit keeps probe-failure stickiness; only the write-up's author changes.
4. **Redaction.** Engine contracts are built from redacted precheck text. A script contract skips
   that text, so `adopt` redacts every string itself; `metrics` is redacted value by value so the
   serialized object still parses.
5. **No database change.** `attempts` and `tokens_*` NULL with a non-NULL `contract_path`
   identifies a script-authored run.
6. **hello-loop.** The installed `loops.d/hello-loop` becomes the daily pilot of the script path;
   `examples/hello-loop` keeps the engine-interpreted fixture the test suite uses. Model health is
   still proven daily by the loops that keep the engine (forums-lane, loop-sensei on failures).

## Not converted

loop-sensei, forums-lane, research-replies, dev-asks-watch, gtm-*, gc-actions and competitor-*
keep the engine: they diagnose, judge relevance or draft text.
