## 1. Harness
- [x] 1.1 `bin/script_contract.py` (writer, CLI, adopt with redaction)
- [x] 1.2 `bin/run-loop.sh` step 4a
- [x] 1.3 Runner tests (agent, watchdog exit 0 and non-zero, invalid, redaction, absent file)
- [x] 1.4 INTERFACES §4.1 step 4a; LOOP_AUTHORING note

## 2. Loops
- [x] 2.1 vecomap-unmapped
- [x] 2.2 kagi-ban
- [x] 2.3 tailnet-zones
- [x] 2.4 gc-health-watch
- [x] 2.5 drip-scheduler
- [x] 2.6 dapodcast-mamori
- [x] 2.7 hello-loop

## 3. Verify
- [x] 3.1 Full hermetic suite
- [x] 3.2 Supervised runs on firstparty 2026-12-20 (hello-loop, kagi-ban, tailnet-zones,
      gc-health-watch): zero tokens, findings identical to the last engine-written contract
- [x] 3.3 vecomap-unmapped replayed over 57 real past summaries: findings, status, reason and
      metrics identical to the engine's contract every time
- [ ] 3.4 First scheduled failure write-up of drip-scheduler / dapodcast-mamori and the first
      scheduled vecomap-unmapped run (19:40 Manila) are covered by tests only; confirm in the garden
