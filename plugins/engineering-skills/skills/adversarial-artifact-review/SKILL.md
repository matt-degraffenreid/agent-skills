---
name: adversarial-artifact-review
description: >-
  Portable, tool-agnostic rubric for adversarially reviewing code diffs, PRs,
  CLs, design documents, and test suites. Enforces Fact/Assumption/Opinion
  discipline, live-implementation verification over declarations, anti-green-fake
  checks, P0/P1/P2 severity grading, and pre-post comment pressure testing. Use
  when reviewing code, configs, tests, or technical proposals. Do not use for
  formatting prose in a personal voice or executing VCS mutations.
---

# Adversarial Artifact Review

Portable review rubric for grading code changes, PRs, CLs, test suites, and technical specs with zero rubber-stamping.

## 1. Epistemic Ground Rules

1. **Fact vs. Assumption vs. Opinion:**
   - **Fact:** Verified directly in inspected post-change code, runtime logs, config gates, or executed tests.
   - **Assumption:** Inferred behavior not directly verified (must be flagged explicitly as unverified, never stated as proof).
   - **Opinion:** Style or architecture preference (never escalated to a blocker unless it violates an explicit project invariant).
2. **Live Implementation Beats Declarations:** Never sign off based solely on a `.proto`, interface definition, OpenAPI spec, commit summary, or doc claim. Trace the live handler, feature/config gates, error branches, and callers.
3. **Anti-Green-Fake Audit:** Scrutinize tests and error handling for:
   - Mocked-out passes that never exercise the code under test.
   - Swallowed failures (`except Exception: pass`, silent fallbacks returning empty/success on error).
   - Weakened, skipped, or tautological assertions tailored only to happy-path fixtures.
   - Wall-clock sleeps, nondeterministic ordering, or reliance on ambient state.
4. **Security & Boundary Audit:** Check untrusted input validation, path traversal (`..` / symlink escapes), command injection (`shell=True` or unvalidated args), secret/PII logging, loopback vs. wildcard bind (`127.0.0.1` vs. `0.0.0.0`), and 1P/external data boundaries.

## 2. Severity Grading Table

Classify every finding strictly by blast radius and verifiability:

| Severity | Meaning | Required Action |
|---|---|---|
| **`P0` (Blocker)** | Data loss, security/leak vulnerability, broken core invariant, crash on valid input, or false-positive "green fake" hiding broken logic | Request changes; do not approve until fixed and verified. |
| **`P1` (High Risk)** | Real edge-case failure, missing error path, contract drift, silent regression, or missing test coverage for critical logic | Fix before merge unless explicitly waived with a named owner. |
| **`P2` (Robustness / Maintainability)** | Boundary hardening, minor complexity/duplication risk, unclear error message, or non-critical coverage gap | Recommended fix or tracked follow-up. |
| **`Nit`** | Naming, readability, or optional polish | Non-blocking; label clearly as `Nit`. |

## 3. Required Finding Format

Every finding MUST include all four fields (drop any finding that cannot supply them):

- **Location:** Exact file path and line/symbol (or document section).
- **Failure Mode:** Concrete defect or invariant violated in the post-change artifact.
- **Trigger / Repro:** Specific input, state, or sequence that triggers the failure.
- **Remedy:** Minimal, concrete fix (no vague "please handle properly").

## 4. Pre-Post Comment Pressure Test

Before finalizing any review output, pressure-test every candidate comment:

1. **Verified against post-change state?** Confirm the issue is not already handled by a caller, validator, or surrounding guard.
2. **Zero speculative noise?** Delete comments starting with "make sure that..." or "verify whether..." unless framed explicitly as a single targeted verification gap.
3. **Proportional to blast radius?** Do not block a small reversible change over stylistic preferences, and do not soften a `P0` security/correctness defect into a polite suggestion.
4. **Verdict upfront:** Open the review with a clear decision (`APPROVE`, `APPROVE_WITH_SUGGESTIONS`, or `REQUEST_CHANGES`), finding counts by severity, and an explicit list of what was **not** verified.
