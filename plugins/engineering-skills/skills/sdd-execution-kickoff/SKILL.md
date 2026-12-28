---
name: sdd-execution-kickoff
description: >-
  Translates signed-off Spec-Driven Design (SDD) specifications into compact,
  pointer-first, model-agnostic execution kickoff briefs ready for autonomous
  multi-agent or Teamwork runs without recurring prompt rewriting or unnecessary
  interviews. Covers pre-flight SDD readiness and live Git baseline
  reconciliation, explicit pre-code hold override, wave scope and autonomy
  policies, parallel lane and hot-file isolation, external/cloud fallback
  policies, non-contradictory VCS commit boundaries, and deterministic
  KOF01-KOF13 validation. Use when kicking off project implementation or
  Teamwork execution from SDD outputs or auditing a draft execution prompt
  before launch. Do not use for authoring pre-code SDD specifications (use
  spec-driven-design), formatting Git commits (use atomic-conventional-commits),
  or directly modifying production source code.
---

# SDD Execution Kickoff

Convert locked Spec-Driven Design (SDD) outputs into a **compact, pointer-first execution kickoff brief** that starts live implementation cleanly on Turn 1—with zero interview stalls, zero read-only blueprint detours, zero Wave-0 pauses, and zero post-run commit/cleanup loops.

Load [references/kickoff-brief-template.md](references/kickoff-brief-template.md) for copy-ready Focused and Multi-Wave kickoff templates, and [references/audit-rubric-and-handoff.md](references/audit-rubric-and-handoff.md) for the 5-Wall pre-handoff self-audit rubric and handoff preamble conventions.

## 1. Pre-Flight Readiness & Baseline Grounding (`W1` / `W2`)

Before drafting a kickoff brief, run the deterministic read-only preflight tool [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) against the SDD source and live target repository:

```bash
python3 -B scripts/sdd_kickoff_tool.py preflight <sdd-file-or-dir> --repo <repo_root> --json
```

1. **Verify SDD Lock (`KOF03`):** Confirm every spec has a `GO` verdict and `0` unresolved `OPEN`/`TBD` decisions. If blockers exist, either resolve them with the user before authorizing live execution or record signed-off resolutions for every suite decision ID in `Locked Decisions:`.
2. **Reconcile Live Baseline & Dirty Tree (`KOF05`):** Record the live `Baseline Branch` and `Baseline Commit` SHA from preflight. When the SDD cites an older SHA, cite BOTH the SDD baseline SHA and live `HEAD` and instruct Wave 0 to reconcile the delta before editing. When pre-existing uncommitted files exist, name them explicitly and forbid modifying, staging, committing, or reverting them.
3. **Stay Pointer-First & Path-Portable (`KOF04`, `KOF13`):** Use workspace-relative paths (e.g., `packages/<repo>`, `docs/specs/...`, `./repo`, `./sdd-suite`)—never hardcoded user home paths or ephemeral conversation-brain UUID paths. Enumerate every SDD Markdown filename in the suite, and keep bullets concise (`<= 550` chars/line, `<= 100` lines, `<= 1,600` words) by pointing to the SDD files instead of copying granular routes, hot-file tables, or line ranges.

## 2. Explicit Intent Override & Typed Operational Policies (`W1`–`W4`)

SDD specs carry a pre-code freeze posture (`Zero Production Code Modified`). Never inherit that posture or chat-style wording into an execution brief. Lock every operational boundary using the tool's typed policy enums:

1. **Execution Authorization (`KOF01`):** Declare `LIVE_EXECUTION_AUTHORIZED` (explicitly overriding the SDD pre-code hold for direct repository edits) or `READ_ONLY_AUDIT`. Ban chat-output directives (`output code blocks`, `provide snippets`, `generate prompts for Lane X`, `detail and research`).
2. **Wave Scope & Autonomy (`KOF02`):** Declare exact `Wave Scope` (`All Waves (Wave 0..N)` or explicit subset) and `Autonomy Policy` (`CONTINUOUS_END_TO_END` vs. `CHECKPOINT_AFTER_WAVE`) so execution advances across all Sync Gates without pausing after Wave 0 or Task 1.
3. **External Prerequisites & Fallback (`KOF06`):** Whenever specs touch live cloud infra, remote state, CI triggers, remote VCS/release automation, live soak windows, container registries, or org-admin settings, declare an explicit `ExternalFallbackPolicy` (`LOCAL_OFFLINE_ONLY`, `LIVE_WITH_LOCAL_FALLBACK`, or `FAIL_CLOSED_AT_EXTERNAL_GATE`) AND require reporting unavailable external checks under `Pending Manual Verification`.
4. **Environment, Isolation & Cutover (`KOF07`–`KOF09`):** State the authoritative `Target Environment / Toolchain` and `Out-of-Scope & Hard Guardrails` without contradictory clauses. For multi-spec or multi-wave suites, reference the parallel execution plan, enforce disjoint write lanes plus shared hot-file serialization, and require clean-tree exit criteria (including BOTH post-cutover absence verification AND zero-leftover-reference checks for retired paths).
5. **Non-Contradictory VCS, Gates & Docs (`KOF10`–`KOF11`):** Specify the target branch and exactly ONE `VcsMutationPolicy` (`LOCAL_ATOMIC_COMMITS_NO_PUSH` with incremental atomic conventional commits per wave/lane and zero remote pushes or auto-submits; `LOCAL_UNCOMMITTED_DIFF`; or `AUTHORIZED_REMOTE_SUBMIT` when remote CL/PR submission is explicitly authorized). Require per-wave Sync Gates, a Final Release Gate, an independent verification pass, and an explicit `Docs / ADR / AGENTS.md Disposition` (`UPDATE_AS_SPECIFIED`, `GENERATE_POST_CUTOVER`, or `KEEP_READ_ONLY`).

## 3. Portability, Self-Audit & Mechanical Gate (`W5`)

1. **Stay Model-Agnostic & Tool-Agnostic (`KOF12`, `KOF13`):** Strip all model names, persona fluff, external-LLM meta-intros, and hardcoded internal agent tool names. When pairing with Teamwork on a 100% locked suite, place the canonical leading preamble on Line 1 per [references/audit-rubric-and-handoff.md](references/audit-rubric-and-handoff.md).
2. **Self-Audit & Validate (`<1s`):** Score the draft against the 5-Wall rubric (`>= 8/10`) and pass the deterministic validator with `0` findings before presenting or launching the brief:
   ```bash
   python3 -B scripts/sdd_kickoff_tool.py validate <brief.md> --suite <sdd-file-or-dir> --repo <repo_root> --strict [--public-repo]
   ```

## 4. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `KOF01` Execution authorization & ban chat-output verbs | `W1-Contract` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF02` Explicit wave scope & autonomy policy | `W1-Contract` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF03` SDD readiness lock (table + bullet + NON_GO) & zero TBDs | `W1-Contract` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF04` Repo/SSoT inventory & pointer-first conciseness budget | `W2-Parity` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF05` Live branch, SHA drift reconciliation & dirty-file protection | `W2-Parity` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF06` External/cloud/CI/soak fallback & deferred reporting | `W2-Parity` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF07` Target toolchain & out-of-scope guardrails | `W2-Parity` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF08` Disjoint write lanes & hot-file serialization | `W3-MonolithLifecycle` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF09` Cutover absence + zero-leftover-ref checks & clean-tree exit | `W3-MonolithLifecycle` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF10` Single VCS policy, atomic cadence & anti-contradiction guard | `W4-SpecPolyglot` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF11` Per-wave Sync Gates, Final Release + independent review & docs | `W4-SpecPolyglot` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF12` Zero model-name leaks & zero meta-chatter | `W5-AgentHarness` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| `KOF13` Portability, no home/brain pointer paths, preamble & leak guard | `W5-AgentHarness` | [scripts/sdd_kickoff_tool.py](scripts/sdd_kickoff_tool.py) | YES |
| Architectural trade-off judgment & concise synthesis | `W1`–`W4` | Prose (Sections 1–3) + Audit Rubric | — |
