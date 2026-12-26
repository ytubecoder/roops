## ADDED Requirements

### Requirement: A failed run says why and what happens next
The runner SHALL record a one-line reason and a `failure_kind` for every failed run (INTERFACES §4.7).

#### Scenario: Silent failure
- **WHEN** a `set -e` precheck stops without printing anything
- **THEN** the headline names the line it stopped at and `failure_kind` is `retry`

#### Scenario: Terminal failure
- **WHEN** a scheduled precheck exits 78
- **THEN** `failure_kind` is `terminal` and the loop is paused by the harness with the reason

#### Scenario: Shared outage
- **WHEN** a failure is an engine, login or probe-transport failure
- **THEN** `failure_kind` is `retry` however often it repeats

### Requirement: A pause records its owner and reason
`loopctl pause` SHALL record who paused the loop, when and why, and `resume` SHALL remove the record.

#### Scenario: Paused by the user
- **WHEN** a loop has `paused_by=user`
- **THEN** it is never stale, never needs attention, and loop-sensei skips it

#### Scenario: Paused by the harness
- **WHEN** a loop has `paused_by=harness`
- **THEN** it still needs attention and shows the reason
