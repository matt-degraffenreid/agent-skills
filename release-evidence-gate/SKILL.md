---
name: release-evidence-gate
description: >-
  Model-agnostic, tool-agnostic whole-epic release gate rubric: behavioral
  probes, NFR and cross-shard parity audits, end-to-end capability traceability,
  rework root-cause attribution, and PASS/CONCERNS/FAIL/WAIVED gate decisions.
---

# Release Evidence Gate (`release-evidence-gate`)

Evaluate the consolidated multi-slice branch strictly read-only before ship approval. Verify cross-slice integration, NFR evidence, full capability coverage, and systemic rework patterns. For deep verification checklists, consult [the four-pillar audit checklist](references/four-pillar-audit-checklist.md).

## 1. Read-Only Ephemeral Execution
- Perform zero source mutations, formatting edits, or untracked writes inside the consolidated repository tree.
- Isolate all compiler, linter, and test caches under `/tmp` (never create `.pytest_cache`, `__pycache__`, or scratch files inside the target tree).
- Verify a clean working tree before and after running probes; fail closed if any probe dirties the repository.

## 2. Four-Pillar Epic Audit
1. **Behavioral & Resilience Probes:** Execute the target suite plus targeted boundary probes (malformed/non-ASCII/control-char inputs, prompt-injection XML delimiter preservation strictly on LLM prompts without corrupting REST/DB domain values, finite timeout/retry bounds, and `<500ms` graceful teardown). Verify non-circularity by confirming key guards fail when mutated out-of-tree and never rely on blanket test-file exemptions that weaken PII or secret checks.
2. **Non-Functional Requirements & Cross-Slice Parity:**
   - **External Schema & Cardinality Parity:** Check live external API/proto definitions (not unit mocks alone) so repeated/nested fields are never silently coerced to scalars across slice boundaries, and sibling constants/enums remain synchronized.
   - **Config, Container & IaC Parity:** Audit 1:1 parity across runtime env vars, container builds, deployment manifests, and docs (excluding `.venv`/`site-packages` noise). Reject reserved `PORT` overrides, `[test]` dependency leaks, `0.0.0.0` local binds, and backward-incompatible widening of shared IaC variables used by sibling services.
   - **Performance & Reliability:** Flag unbounded queries/loops, unoffloaded sync I/O in async event loops, silent syntax/parser fallbacks in static gates, and shared lock TTL mismatches against multi-step RPC chains.
3. **Epic-Wide Capability Matrix (`CAP-n`):** Trace every `CAP-n` from specification through test design and individual slice test evidence; explicitly flag uncovered P0/P1 requirements, cross-slice contract gaps, or duplicated helper/fake drift across parallel slices.
4. **Pareto Rework Attribution:** Cross-reference the authoritative per-slice rework ledger with the consolidated diff and commit history. Classify root causes across code, test, spec, and gate layers, separating real defects from false-positive gate friction. Explicitly flag gate-evasion signals (e.g., commits or comments dodging static checks) as gate calibration debt rather than silent passes.

## 3. Gate Report & Verdict Criteria
Emit a concise gate report containing YAML frontmatter or an explicit `Verdict: PASS | CONCERNS | FAIL | WAIVED` line, a single-paragraph `Summary:` (`<= 400` chars), and executed evidence for all four pillars:
- **`PASS`**: All behavioral probes green, 100% P0/P1 `CAP-n` covered, zero open cross-slice NFR/parity/security blockers.
- **`CONCERNS`**: Consolidated branch is shippable with bounded non-blocking follow-up items explicitly listed with severity (`P1`/`P2`/`P3`) and file references.
- **`FAIL`**: Any failing P0/P1 capability, unresolved security/secret leak, broken build/container/IaC parity, schema cardinality data loss, or failing core test suite.
- **`WAIVED`**: Explicit named owner waives a non-critical failure with a documented mitigation and follow-up reference.
- Tag any concern not backed by executed probe or static output as `[UNEXECUTED_HYPOTHESIS]`; never issue `FAIL` on unexecuted speculation.
