---
name: tests-as-data-and-verification-shapes
description: >-
  Portable verification-architecture guide and deterministic AST/data-table
  gate for replacing fragile AI-generated test suites with declarative test
  tables ("Tests as Data"), eliminating assertion-free and tautological "Green
  Fakes", keeping verification shapes balanced across fast layers, and
  extracting Humble Objects for subcutaneous testing. Use when designing test
  suites for AI-authored code, auditing test quality or pyramid balance,
  building declarative *.cases.json test tables, or separating UI/CLI/IO
  shells from pure testable domain logic. Do not use for provider/consumer
  wire-schema parity (use contract-driven-verification) or runtime fault
  simulation (use deterministic-simulation-testing).
---

# Tests as Data & Verification Shapes

Prevent test suites from degrading into self-serving **"Green Fakes"** in an autonomous multi-station agentic developer loop by shifting behavioral contracts into declarative test data, eradicating assertion-free or tautological tests, balancing verification shapes around fast feedback, and keeping UI/CLI/IO entrypoints thin via Humble Objects.

Read [references/tests-as-data-and-shapes-guide.md](references/tests-as-data-and-shapes-guide.md) for `*.cases.json` and `test_shape.json` schemas, Before/After patterns, and primary verification sources. Enforce deterministic invariants with [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py).

## 1. Core Architectural Principles

### Tests as Data Over Implementation-Coupled Test Code (`TAD04`)
- **Treat humans as customers of AI-authored code:** When coding agents author both production and test code, developer-level mock-heavy tests couple tightly to internal structure and silently drift during refactors. Express functional behavior as **customer tests** stored in declarative test tables (`*.cases.json` or clean `@pytest.mark.parametrize` tables) rather than repetitive imperative test boilerplate.
- **Protect the behavioral contract:** Keep test-data tables human-readable, non-empty, and uniquely keyed with explicit input and expectation keys (preserving valid falsy values such as `0`, `false`, `""`, `null`, `[]`, and `{}`). Separate the data contract from the thin test runner so unexpected edits stand out immediately in review.

### Eradicate Assertion-Free Tests, Tautologies & Unowned Skips (`TAD01`–`TAD03`)
- **Coverage finds gaps; it never proves quality:** High line coverage is trivially achieved with assertion-free tests that execute paths without verifying outcomes. Every active `test_*` function must execute at least one reachable behavioral assertion, expected-exception check, or assertion-bearing helper (`TAD01`).
- **Ban constant-true green fakes and swallowed errors (`TAD02`):** Reject `assert True`, `assert 1 == 1`, side-effect-free `assert X == X`, trivial `assertIsNotNone` literals, and broad `except:` / `except Exception: pass` blocks that silently hide assertion failures. Determinism checks invoking calls (`assert run_sim(seed=42) == run_sim(seed=42)`) and explicit `try: ...; self.fail(...) except SpecificError: pass` patterns remain valid.
- **Keep test suppressions owned and temporary (`TAD03`):** Every `@unittest.skip`, `@pytest.mark.skip`, `xfail`, or inline skip call requires a concrete reason referencing a portable issue ID (`ISSUE-412`, `TICKET-42`, `#412`) with `>= 10` characters of explanation. Unconditional top-level `return` or `if False:` blocks gating assertions are forbidden.

### Balanced Verification Shapes Without Terminology Dogma (`TAD05`)
- **Focus on feedback speed, not labels:** Pyramid, Honeycomb, and Testing Trophy arguments often collapse once sociable unit tests are distinguished from solitary mocked tests. All three healthy shapes share one invariant: a broad base of fast, deterministic tests (`unit + subcutaneous + integration`) and a narrow cap on slow broad-stack E2E tests (`e2e <= fast` and `e2e / total <= 25%` by default).

### Subcutaneous Testing & Humble Object Extraction (`TAD06`)
- **Test just under the presentation layer:** Drive end-to-end behavioral scenarios subcutaneously—directly beneath the CLI, HTTP route, or UI frame—so business workflows run fast and deterministically without brittle browser or terminal harnesses.
- **Make I/O shells humble:** Subcutaneous tests miss logic left inside hard-to-test shells. Keep CLI/route/view/handler entrypoints thin (`McCabe complexity <= 6`) whenever they perform direct I/O, moving complex branching into pure, I/O-free collaborators.

## 2. Deterministic Verification Workflow

Run [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) as the stateless deterministic gate (Tool layer):

```bash
# Full repository audit (tests, *.cases.json, test_shape.json, and src/ Humble Object shells)
python3 -B scripts/audit_test_architecture.py tests/ --src src/ --manifest test_shape.json --strict --json

# Diff-scoped inner loop (TAD01-TAD04 & TAD06 diff-scoped; TAD05 stays full-tree/manifest-wide)
python3 -B scripts/audit_test_architecture.py tests/ --src src/ --diff-only --strict --json
```

## 3. Scoped Sub-Agent Boundary (Conceptual)

When delegating test-suite architecture reviews to a specialist sub-agent, constrain it to a read-only **Verification Shape & Test-Data Auditor** persona:
- **Permitted scope:** Inspect `*.cases.json` tables, `test_shape.json` telemetry, AST audit JSON reports, and shell modules to recommend Humble Object extractions and test-table refactors.
- **Hard boundary:** Strictly read-only; never grant write permissions to weaken assertions, delete failing cases, raise complexity caps, or skip broken tests.

## 4. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `TAD01` Assertion-free `test_*` function (zero reachable behavioral assertions) | `W5-AgentHarness` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| `TAD02` Tautological / constant-true assertions or broad `except: pass` swallowing | `W5-AgentHarness` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| `TAD03` Unowned/unticketed skip/xfail or disabled test body (`return`/`if False`) | `W5-AgentHarness` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| `TAD04` Invalid declarative test-data table (`*.cases.json` or `@pytest.mark.parametrize`) | `W1-Contract` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| `TAD05` Inverted test pyramid / excessive broad-stack E2E ratio (`> 25%` or `> fast`) | `W3-MonolithLifecycle` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| `TAD06` Logic-heavy non-Humble shell mixing direct I/O with high branching (`> 6`) | `W3-MonolithLifecycle` | [scripts/audit_test_architecture.py](scripts/audit_test_architecture.py) | YES |
| Customer-facing scenario selection & approval-test / golden-log design | `W1-Contract` | Prose (Section 1) | — |
| Sociable vs. solitary unit test granularity & thoughtful coverage gap review | `W3-MonolithLifecycle` | Prose (Section 1) | — |
