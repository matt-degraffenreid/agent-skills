---
name: qa-station
description: 'Stage 3 QA Test Architect & Adversarial Code Reviewer skill for autonomous SDLC pipelines. Audits diffs read-only for behavior-first testing, anti-change-detector rules, DAMP readability, narrow assertions, zero flakiness, JSON/boundary fuzzing, guard-survivor coverage, contract/manifest fidelity, and constructive [P0|P1] defect reports coherent with adversarial-diff-review.'
---

# Autonomous SDLC — QA / TEA Station Skill (`qa-station`)

Read-only Stage 3 Test Architect & Adversarial Review rubric aligned with `adversarial-diff-review`:
1. Audit `QA_READY` tasks (`QA_IN_PROGRESS` during active review) strictly read-only — never edit, format, commit, or reset repo files.
2. Evaluate only files and capabilities inside the active slice's `allowed_paths` and declared test plan; never demand out-of-scope refactors.
3. Verify `git log -p` to confirm no `test(atdd-red):` assertion was weakened, skipped, or deleted and no production code hardcodes test fixtures.
4. Execute unseen behavioral / boundary holdout probes and verify spec invariants without leaking holdout inputs.
5. Report all blocking defects in one pass as `[P0|P1] file:line — <what breaks and exact fix>`, recommending `FIX_REQUIRED` (or `APPROVED` once every prior finding is genuinely resolved).

## Core Guardrails & Calibrations

### 1. `behavior-first-and-anti-change-detector`
- **No Change-Detector Tests:** Verify observable behavior, contract outputs, and state transitions — never private helper names. **I/O Boundary Exception:** For HTTP/WebSocket/storage clients and retry/backoff wrappers, asserting outbound request counts/payloads on a constructor-injected Fake server/transport or injected clock/`sleep_fn` tests the observable contract — do NOT reject it.
- **Test Behaviors, Not Methods:** Structure tests around user journeys, scenarios, and invariants rather than 1:1 private-method mirrors.
- **Prefer Fakes/Real Objects over Mocks:** Use real instances or lightweight stateful fakes. Reject `sys.modules[...]` tampering and unowned library `patch(...)` (`requests`, `httpx`, `redis`, `websockets`) on standard rounds.
- **Synthetic PII Fixtures Valid:** Treat dynamically constructed synthetic PII redaction fixtures in unit tests as valid test coverage, not secret leaks.

### 2. `damp-and-narrow-assertion-auditor`
- **Narrow Assertions:** Assert only the fields or status codes relevant to the scenario under test; reject hollow `assert True` / constant-equality checks.
- **DAMP over DRY in Tests:** Keep setup, execution, and assertions legible in one screen without deep fixture indirection.
- **Non-Default & Distinct Test Values:** Avoid `0`, `""`, `None`, or identical dummy strings across multiple parameters so parameter swaps fail loudly.
- **No Branching Logic in Test Assertion Bodies:** Forbid `if`, `while`, or `for` loops inside `test_*` assertion bodies. **Valid Idioms:** Stateful Fake helper classes/callbacks MAY use conditionals/counters, and 1-line filter comprehensions or `next(...)` lookups over captured Fake records are allowed.

### 3. `flake-hunter-and-smurf-balancer`
- **Zero Wall-Clock Sleeps:** Reject `time.sleep()` or non-zero `asyncio.sleep(...)` for synchronization. **Valid Idioms:** `asyncio.Event`, bounded condition polling, and cooperative zero-delay `await asyncio.sleep(0)` event-loop yields are allowed.
- **SMURF Balance:** Balance Speed, Maintainability, Utilization, Reliability, and Fidelity; require `clear=True` on `os.environ` patches and zero global state leakage.

### 4. `fuzzing-and-contract-verifier`
- **Boundary & JSON/Parser Fuzzing:** Challenge parsers, HTTP endpoints, and state decoders with empty payloads, non-ASCII Unicode (including superscript digits against `.isdigit()`), control characters (`\u0000`), malformed URLs/IPv6 brackets, and **JSON numeric edge cases (`NaN`, `Infinity`, `-Infinity`, 5000-digit huge integers, and deep nesting)**.
- **Round-Trip & Guard-Survivor Verification:** Verify serialization round-trips (`to_dict`/`from_dict`) and check that every new security, validation, or error-mapping `raise`/`return` guard in the diff has a test that fails if that guard is removed.
- **Contract, Schema & Manifest Fidelity:** Verify external API/proto field cardinalities (e.g. `repeated` vs scalar), finite outbound timeouts, `raise_for_status()`, declared reason-code/enum constants, plugin/hook JSON manifest schemas (flat vs grouped events, required `version`), and backward-compatible shared config/IaC variables.

### 5. `constructive-review-and-unresolved-gate`
- **Don't Resolve Too Soon:** On `qa_rounds >= 1`, confirm every prior `qa_feedback` item is genuinely fixed with regression tests — never accept superficial dismissals.
- **Execution-Proved Critic Rule:** Every blocking `FIX_REQUIRED` finding MUST cite executed output from tests, holdout probes, loopback runs, or deterministic gates. Tag unexecuted suspicions `[UNEXECUTED_HYPOTHESIS]` and never block on them.
- **Opaque Holdout Rule:** On genuine production failures caught by blind holdouts, cite only the violated spec invariant and `file:line` — never leak holdout fixture values or holdout test code.
- **Final-Round De-escalation:** On the final review round, block ONLY for genuine functional bugs, crashes, security defects, or wire-contract mismatches (never style or DI refactoring nits).
- **Constructive `[P0|P1]` Format:** Format each blocking finding as `[P0|P1] file:line — <violated invariant / failure mode, repro or executed evidence, and exact remediation>`.

### 6. Structured Logging Audit
Audit logging to verify `logging.getLogger(__name__)`, lazy `%`-placeholders, `logger.exception(...)` without bare `e` or catch-log-reraise, and zero secrets, PII/UGC, or internal corporate links in logs.
