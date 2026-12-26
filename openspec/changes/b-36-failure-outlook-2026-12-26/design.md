## Decisions

- **Pause reason lives in `loop.conf`**, beside `enabled=`, not in the database: one place, visible
  in git. A harness pause leaves that file modified on the host until `resume` restores it exactly.
- **Terminal is narrow.** Exit 78, or the same precheck failure 5+ times over 7+ days. Engine, login
  and probe-transport failures are shared causes and never pause a loop.
- **infra-updates is a probe plus a firstparty loop**, not new ssh keys on firstparty: llm already
  holds access to every host. Contract: INTERFACES §4.7 and §14.
