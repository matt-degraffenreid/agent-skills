---
name: adversarial-diff-review
description: >-
  Model-agnostic, tool-agnostic read-only diff review rubric: capability
  traceability, test isolation calibrations, parallel review lenses, unseen
  behavioral holdout verification, and severity-graded P0/P1 defect triage.
---

# Adversarial Diff Review (`adversarial-diff-review`)

Audit completed implementation diffs strictly read-only. Catch behavioral bugs, security flaws, contract drift, and hollow tests in one comprehensive review pass without blocking on stylistic nits.

## 1. Strict Read-Only & Scope Posture
1. **Zero Mutations:** Never modify, format, commit, reset, or leave untracked files inside the target workspace.
2. **Slice Scope Discipline:** Evaluate only files and capabilities inside the active slice's `allowed_paths` and declared test plan; never demand out-of-scope refactors across unrelated modules or untouched lines of `>500` LOC monoliths.

## 2. Parallel Review Lenses
Run focused review passes across the lenses relevant to the diff:
- [API Contract Audit](lenses/api-contract-audit.md): wire paths, auth headers, query params, proto/JSON schemas & cardinalities, enum/mode caller sweeps, brownfield shared variable compatibility, anti-URL-obfuscation.
- [Prompt Injection Shield](lenses/prompt-injection-shield.md): untrusted-data boundaries, payload validation, command/SQL safety, narrow synthetic PII allowlists.
- [Deliverable Gates](lenses/deliverable-gates.md): packaging manifests, Dockerfile `COPY` parity, env-var/IaC alignment, non-stub scripts, secret-free & repr-safe log redaction.
- [Edge Case Hunter](lenses/edge-case-hunter.md): explicit `null` vs absent-key semantics, empty/non-ASCII inputs, concurrency, forced-refresh cache invalidation, late-event/snapshot ordering, timeouts/EOF/signal teardown, Red-test tampering or fixture hardcoding.

## 3. Test Craft & Determinism Calibrations
Reject tests with flaky wall-clock `time.sleep()`, missing assertions (`assert True`), unowned library patching (`requests`, `httpx`, `redis`, `websockets`) on non-final rounds, `os.environ` patches missing `clear=True`, or deleted/skipped/weakened Red assertions. Treat these verified idioms as **valid**, not defects:
- Request-count or retry-count assertions against constructor-injected fake HTTP/WebSocket clients or injected clock/sleep doubles.
- `asyncio.Event` synchronization and zero-delay `await asyncio.sleep(0)` scheduling yields in async tests.
- Narrowly scoped synthetic PII redaction fixtures in test suites (never blanket path-only exemptions that hide realistic secrets or PII).

## 4. Behavioral Holdout & Opaque Reporting
Confirm public signatures in code first, exercise 5–8 unseen edge/spec assertions independently, and verify frontend XSS/origin/ARIA/error states on UI slices. On genuine production failures, report only the violated invariant and `file:line` — never leak holdout test inputs or assertions back to the author.

## 5. Execution-Proved Severity-Graded Verdict Format
- **Execution Proof:** Ground every `[P0]`/`[P1]` functional, edge-case, or contract block in an executed test, holdout, or static gate command; label unexecuted concerns `[UNEXECUTED_HYPOTHESIS]` and do not block on them alone.
- **Standard Rounds:** Block only when test craft falls below minimum isolation/determinism standards, required `CAP-n` coverage inside the slice is missing, or any `[P0]`/`[P1]` functional, security, or contract defect exists. Report every defect in one pass formatted as `[P0|P1] file:line — <what breaks and exact fix>`.
- **Final Review Round:** Block ONLY for genuine functional bugs, crashes, security defects, or wire-contract mismatches (never minor style/DI refactoring nits).
