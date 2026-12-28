---
name: adversarial-spec-to-tdd
description: >-
  Model-agnostic, tool-agnostic Spec-to-TDD execution rubric: spec
  interrogation, 5-block design lock, state-transition failure matrices,
  capability-traced Red-before-Green TDD, Functional Core / Imperative Shell,
  loopback proof, and Targeted Remediation fast path.
---

# Adversarial Spec-to-TDD (`adversarial-spec-to-tdd`)

Implement atomic slices cleanly without vibe coding or hollow tests. Route execution by change profile and verify every capability (`CAP-n`) with behavioral evidence.

## 0. Execution Mode Router

| Condition | Track | Mandatory Sequence |
| :--- | :--- | :--- |
| **Targeted remediation of cited defects** | **Fast Path** | Skip greenfield Phase 1 exploration and internal self-review fan-out. Read ONLY cited `file:line` locations + prior-round invariants -> add failing regression test -> apply minimal fix -> scrub diff -> Phase 4. |
| **Low-risk surgical patch (`<=100` LOC)** | **Quick TDD** | Condensed Phase 1 (3 key edge cases) -> Phase 2 (unit Red) -> Phase 3 (minimal Green) -> Phase 4. |
| **Feature, stateful logic, or external adapter (`medium` \| `high`)** | **Full Adversarial TDD** | Phases 1 -> 2 -> 3 -> 4 strictly in order with 5-block design lock. |

## 1. Phase 1 — Spec Interrogation & Design Lock (Zero Production Coding)
1. **Verify Live Symbols & Cardinalities:** Inspect installed library enums, external schema/`.proto` field cardinalities (never narrow `repeated` fields to scalar-only maps), exception classes, and sibling modules directly in code; never assume signatures from memory.
2. **5-Block Design Lock:** Before writing production code on `medium`/`high` slices, lock (a) 3-sentence problem restatement & base ref, (b) `allowed_paths`/`protected_paths`, (c) downstream state-owner & config-default sweep, (d) `<10s` verify command, and (e) Normal/Boundary/Error matrix.
3. **Failure & State Matrix:** Enumerate empty, `None`/null, malformed, oversized, and non-ASCII inputs; out-of-order timestamps, duplicate deliveries, concurrent mutations, multi-leg overlap/fallback ordering, and post-retirement late events; `SIGTERM`, EOF, stream drain, timeout, and forced-refresh credential cache invalidation; and exact wire contracts (method, path, headers, auth, status codes, schema, finite timeouts). See [state and contract matrix](references/state-and-contract-matrix.md).
4. **Scope, Default Parity & Brownfield Compatibility:** Confirm all planned edits stay inside authorized slice boundaries, avoid protected files, update every default-value site in lockstep (config files, schema dataclasses, loader fallbacks, option registries, normalizers, and template defaults), and preserve backward compatibility for shared brownfield variables.

## 2. Phase 2 — Adversarial Red (Failing Tests First)
**Hard Rule:** Write **zero** production implementation logic until failing behavioral tests exist and run.
1. **Capability Traceability:** Tag test names, docstrings, or test markers with each covered `CAP-n` identifier so every required capability maps to at least one test.
2. **Test Craft & Isolation:** Assert observable behavior and constructor-injected stateful fakes; never patch unowned third-party I/O, auth, or sleep libraries (`requests`, `httpx`, `redis`, `websockets`, `google.auth`, `asyncio.sleep`). Request-count and retry-count assertions on injected fake transports are valid contract checks. Keep tests DAMP and branch-free (zero `if`/`for`/`while` control flow in test bodies; fake classes and single-line comprehensions are fine) with distinct inputs per scenario. Ban wall-clock `time.sleep()` (use event synchronization or `await asyncio.sleep(0)`). Require concrete contract assertions (no tautologies like `assert True` or bare `assert x is not None` alone). Construct synthetic PII redaction fixtures dynamically (never embed literal `NNN-NN-NNNN` SSN strings in source or test files).
3. **Prove Behavioral Red & Lock:** Execute the test suite and confirm behavioral assertion failure (`exit 1` with zero syntax, import, collection, or zero-tests errors). Never delete, skip (`skip`, `skipif`, `xfail`, in-body skip), early-return past, or weaken failing Red assertions to turn a suite green.

## 3. Phase 3 — Minimal Green & Refactor
1. **Functional Core / Imperative Shell:** Keep domain logic pure (zero network, storage, subprocess, auth, or framework imports); isolate side effects behind typed interfaces. Explicitly subclass or satisfy every declared port `Protocol`/`ABC` across adapter shards. Always place new imports after `from __future__ import annotations`.
2. **Constructor DI & Runtime Safety:** Inject collaborators (`http_session`, `storage_client`, `creds_provider`, `clock`, `sleep_fn`) via constructors. Clear stale cached credentials before forced-refresh network calls so transient refresh errors cannot serve expired tokens. Offload blocking synchronous I/O (`time.sleep`, `requests`, `urllib3`) inside `async def` functions using async thread executors, enforce finite positive `timeout=` values and `raise_for_status()` on outbound calls, retain strong references to background async tasks with completion cleanup callbacks, validate untrusted payloads, invoke subprocesses with argument vectors (`shell=False`), and avoid `sys.exit()` inside signal handlers.
3. **Clarity, Logging & Loopback:** Prefer early returns (`<=2` nesting depth), positive boolean names, typed models (zero untyped `dict` bags or `typing.Any` across boundaries), and lazy `%`-formatted structured logging (redact both single-quoted and double-quoted secret/PII keys; zero secrets, PII, or catch-log-reraise). Network/HTTP/WS adapters require a hermetic localhost (`127.0.0.1:0`) loopback test exercising error/disconnect recovery and clean teardown under `500ms`. Keep diffs small (~100–300 LOC/slice).
4. **2-Strike `Attack the Premise` Reset:** After 2 consecutive failures on the same test or gate, pause and state (a) the 1-sentence shared failed premise and (b) one read-only falsifying probe before editing again. Respect configured risk-tiered tool-call budgets.

## 4. Phase 4 — Pre-Handoff Self-Audit & Evidence
Inspect the full diff before handoff: verify every `CAP-n` and Phase 1 edge case passes, zero prior-round or cross-config regressions, zero narrating comments, dead code, debug prints, or out-of-scope edits, 1:1 env/CLI/config-default/deploy/doc parity, `--diff-only` gate cleanliness (`0E`, zero syntax errors), and a clean committed working tree with zero test or lint failures.
