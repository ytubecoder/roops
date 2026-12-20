## ADDED Requirements

### Requirement: A precheck can author the run's contract
The runner SHALL promote `$OUT_DIR/contract.script.json` without invoking the engine when a
precheck wrote it and the engine would otherwise have run, or the loop is a watchdog whose
precheck exited 0.

#### Scenario: Agent loop with a script contract
- **WHEN** a `type=agent` precheck exits 0 and has written a valid contract file
- **THEN** the run completes with that contract's status, headline, metrics and findings
- **AND** no engine is invoked and no tokens are recorded

#### Scenario: Watchdog probe failure with a script contract
- **WHEN** a `type=watchdog` precheck exits non-zero and has written a valid contract file
- **THEN** the contract's findings are promoted and the run's status stays sticky `alert`
- **AND** no engine is invoked

#### Scenario: Failed agent precheck
- **WHEN** a `type=agent` precheck exits non-zero
- **THEN** the run is `precheck-failed` and any contract file is ignored

#### Scenario: No contract file
- **WHEN** a precheck writes no contract file
- **THEN** the run proceeds exactly as before this change

### Requirement: A script contract passes the same gate as an engine contract
The runner SHALL redact every string of a script contract and validate it against the contract
schema and the run id before promotion.

#### Scenario: Invalid script contract
- **WHEN** the contract file is not valid JSON, fails the schema, or names another run id
- **THEN** the run is `contract-violation` with status `alert` and nothing is promoted

#### Scenario: Secret in a script contract
- **WHEN** a string in the contract matches a redaction pattern
- **THEN** the stored and promoted contract carries the redacted form and `metrics` still parses
