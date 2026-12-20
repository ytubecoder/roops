## Why

Seven loops call the model only to re-type what their precheck already computed: the ids,
counts, severities and status rule all come from the script, and the prompt says "copy
verbatim, never recompute". Over the 30 days to 2026-12-20 that cost about 3.77M tokens
(vecomap-unmapped 1.07M, kagi-ban 561k, gc-health-watch 551k, tailnet-zones 513k,
hello-loop 492k, dapodcast-mamori 359k, drip-scheduler 239k). drip-scheduler's write-ups were
rejected as malformed 14 times out of 15, and dapodcast-mamori's model never saw the error it
was asked to explain. The harness had no way for a script to report itemised findings, so the
model was the only route to a findings list.

## What Changes

- The runner accepts a **script-authored contract**: a precheck may write
  `$OUT_DIR/contract.script.json`; the runner then skips the engine and promotes that file
  through the unchanged validation, suppression and promotion path (INTERFACES §4.1 step 4a).
- One shared writer, `bin/script_contract.py` (python import + bash CLI), so no loop hand-rolls
  the envelope. The runner's `adopt` step redacts every string before validation.
- The seven loops' prechecks write their own contracts. Their `prompt.md` files stay as the
  fallback for a run with no contract file.
- dapodcast-mamori's precheck now names the failing step and quotes its stderr.

## Capabilities

### New Capabilities
- `script-authored-contract`: a precheck can finish a run with a full findings report and no
  engine invocation.

## Impact

- `bin/run-loop.sh`, new `bin/script_contract.py`, `docs/INTERFACES.md` §4.1, `docs/LOOP_AUTHORING.md`.
- `loops.d/{vecomap-unmapped,kagi-ban,tailnet-zones,gc-health-watch,drip-scheduler,dapodcast-mamori,hello-loop}`.
- No schema, database or dashboard change. Loops that write no contract file behave exactly as before.
