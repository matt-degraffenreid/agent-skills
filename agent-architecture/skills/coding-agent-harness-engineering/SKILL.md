---
name: coding-agent-harness-engineering
description: >-
  Designs and audits deterministic outer harnesses for coding agents using
  Feedforward Guides vs. Feedback Sensors across Computational (CPU) and
  Inferential (LLM) controls, Maintainability/Architecture/Behaviour regulation
  categories, left-shifted self-correction diagnostics, and ambient affordances.
  Use when designing agent harnesses, replacing prompt-only structural rules with
  deterministic checks, enforcing module layer boundaries, or tuning steering
  loops. Do not use for routing Tool/Skill/Sub-Agent ownership or stopping
  runtime retry spin loops.
---

# Coding Agent Harness Engineering

Treat every autonomous coding system as `Agent = Model + Harness`. Because LLMs are probabilistic and lack implicit organizational memory, reliability comes from engineering an **outer harness** that anticipates errors upfront (feedforward) and drives deterministic self-correction (feedback) before code reaches human review.

Read [references/harness-taxonomy-and-examples.md](references/harness-taxonomy-and-examples.md) for annotated `harness.json` schemas, before/after refactors, and sub-agent templates. Run [scripts/audit_harness.py](scripts/audit_harness.py) to verify harness configurations and repository structural invariants deterministically.

## 1. The 2x2 Control Matrix (Guides vs. Sensors x Computational vs. Inferential)

| Control Direction | Computational (Deterministic CPU, ms-s) | Inferential (Probabilistic LLM, s-min) |
|---|---|---|
| **Feedforward Guide** *(steer before action)* | Strict schemas, code mods, project templates, typed interfaces, code intelligence | Concise coding guides, skills, architectural specs, curated examples |
| **Feedback Sensor** *(observe & self-correct)* | Linters, type checkers, AST dependency rules, unit/contract/mutation tests, secret scans | Semantic modularity reviews, data-handling audits, intent alignment reviews |

- **Never rely on feedforward alone (`HRN01`):** Every structural rule expressible deterministically (`syntax`, `types`, `imports`, `schema`, `formatting`, `secrets`) MUST pair its guide with a runnable computational sensor (non-empty `command` or existing repo-local `script`, never hollow entries or missing `script` paths). Feedforward-only rules drift silently; feedback-only setups waste tokens repeating known errors.
- **Never substitute LLM inference for CPU checks (`HRN05`):** Reserve inferential sensors for semantic judgment (redundancy, over-engineering, intent drift) that static analysis cannot decide.

## 2. Three Regulation Categories & Ambient Affordances

Qualify every harness control by what property it regulates:

1. **Maintainability Harness:** Internal code quality—file/function size, cyclomatic complexity (`HRN06`), coupling metrics, and dead-code hygiene—so future edits stay low-risk.
2. **Architecture Fitness Harness:** Cross-module invariants—layered dependency direction across static and dynamic (`importlib.import_module`) imports (`HRN03`), observability/logging contracts, security/data-flow boundaries, and performance budgets.
3. **Behaviour Harness:** Functional correctness—executable specifications, approved golden fixtures, contract verification, and mutation testing rather than trusting self-authored happy-path tests alone.

Design for **ambient affordances** and **Ashby's Law (variety reduction)**: strong typing, clear folder topologies, bounded file sizes, and low branching complexity narrow the solution space so the harness can actually govern the codebase. Pre-factor tangled legacy seams before granting wide autonomy.

## 3. Left-Shifting, Actionable Diagnostics & The Steering Loop

- **Keep quality left (`HRN04`):** Place runnable fast computational sensors (`<= 10s` with valid `command`/`script`) in `inner_loop` and `pre_commit` so coding agents self-correct immediately. Schedule slower mutation tests, coupling trend reports, and inferential semantic reviews in `post_merge` or `scheduled` cadences.
- **Optimize sensor output for LLM self-correction (`HRN02`):** Treat custom error messages as *positive prompt injection*. Reject terse placeholder strings (`< 12` chars or `< 3` words); every sensor diagnostic must state: (1) what failed, (2) the violated architectural invariant or layer map, and (3) the concrete next remediation step.
- **Prove every custom sensor Red->Green:** Every newly authored repo-local computational sensor script MUST have isolated Red->Green broken-variant tests proving it fails on a real violation and passes on the fix. Verify each sensor's `command`/`script` actually enforces the stated architectural invariant rather than executing an unrelated test suite.
- **Manage warnings & trade-offs cleanly:** Allow rare, visible, commented exemptions (`# harness: allow-complexity -- <reason>`) rather than silent global disables, and treat agent-created suppressions as high-signal human review entry points. Watch for feedback overload or mechanical splits that trigger excessive parameter/prop drilling.
- **Iterate the steering loop:** Whenever the same failure mode occurs twice, upgrade the harness—tighten the feedforward guide and add or sharpen a computational sensor—so the failure class cannot silently recur.

## 4. Scoped Sub-Agent Boundary (Harness Steering Auditor)

When delegating periodic drift analysis to a specialist sub-agent, restrict its system prompt strictly to a read-only **Harness Steering Auditor** persona equipped only with manifest/metric inspection tools. It inspects `harness.json`, coupling reports, and repeated defect logs to propose new computational sensors, and holds zero write access to production source code.

## 5. Verification & Rule-to-Enforcement Ledger

Run the read-only deterministic gate on full repositories or brownfield diffs:

```bash
python3 -B scripts/audit_harness.py --repo . --strict --json
python3 -B scripts/audit_harness.py --repo . --diff-only --strict
```

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `HRN01` Feedforward structural guide & sensors backed by runnable command / existing script | `W5-AgentHarness` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| `HRN02` Sensor emits non-placeholder actionable self-correction instruction (`>= 12` chars, `>= 3` words) | `W5-AgentHarness` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| `HRN03` Static & dynamic (`importlib.import_module`) imports obey `layer_rules` | `W2-Parity` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| `HRN04` Runnable fast (`<= 10s`) computational sensor left-shifted to `inner_loop`/`pre_commit` | `W5-AgentHarness` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| `HRN05` Ban inferential sensor on deterministic check categories | `W5-AgentHarness` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| `HRN06` Ambient affordance file-length & McCabe complexity ceiling | `W3-MonolithLifecycle` | [scripts/audit_harness.py](scripts/audit_harness.py) | YES |
| Red->Green broken-variant tests & invariant-specific commands for new custom sensors | `W5-AgentHarness` | Prose (Section 3) | — |
| Semantic over-engineering, prop-drilling trade-offs & steering-loop prioritization | `W5-AgentHarness` | Prose (Sections 1-4) | — |
