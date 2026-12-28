---
name: spec-driven-design
description: >-
  Generalized methodology and read-only mechanical validator for authoring,
  validating, and organizing Spec-Driven Design (SDD) specifications before
  writing code. Covers primary-source codebase and toolchain reconnaissance,
  the canonical 10-section SDD schema, non-deterministic wave and
  specs-per-wave sizing, deterministic language, Blind-Critic validation loops,
  parallelism/disjoint-slice execution plans, and pre-development gate checks.
  Use when drafting feature or refactoring specs, planning multi-wave
  migrations, auditing draft specs before implementation, or structuring
  concurrent engineering tracks. Do not use for writing production code
  directly, post-implementation code review, or internal pipeline ticket
  emission.
---

# Spec-Driven Design (SDD)

Write unambiguous, implementation-ready specifications **before any production code is written**. Ground every path, contract, and verification command in live primary sources, size waves and specs dynamically to real dependency boundaries, audit every draft through a Blind-Critic loop, and verify deterministically with [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py).

Load [references/sdd-template.md](references/sdd-template.md) for copy-ready templates and [references/validation-and-critic-rubric.md](references/validation-and-critic-rubric.md) for the 10-point pre-development checklist and Blind-Critic lenses.

## 1. Pre-Code Gate & Primary-Source Reconnaissance

1. **Zero Code Before Sign-Off:** Do not edit production source files or schedule implementation tasks until every spec passes pre-development validation and open decisions are resolved.
2. **Reconcile Live Code & Runtime Surface (`SDD05`):** Inspect live source files, routes, entrypoints, logging/storage sinks, config/env loaders, lockfiles, tests, and build/CI definitions before drafting. Never trust illustrative placeholders. Use canonical repo-relative paths for existing files, and explicitly tag every proposed net-new file with `[new]` (or `created in Wave k`).
3. **Empirically Probe Verification Commands (`SDD11`):** Before citing any test, lint, typecheck, build, or file-glob command in Acceptance Criteria or Sync Barriers, run a read-only probe against the live repo and installed toolchain (e.g., verify file globs match direct root files as well as nested directories, verify CLI flags exist, and check whether existing build/Makefile targets currently succeed on baseline). If a baseline target is broken, document the exact fix in Scope and use a verified fallback command until that fix lands.
4. **Separate Provenance Explicitly:** Distinguish **Fact** (verified in live source/logs/probes), **Assumption** (explicit environmental premise), and **Open Decision Requiring Sign-Off** (trade-off needing human approval before coding).

## 2. Scale-Adaptive Topology (Non-Deterministic Waves & Specs per Wave)

Never hardcode a predetermined wave count or force a 1:1 ratio of specs per wave:

- **Variable Wave Count (`1..N`):** Add a wave boundary only for a genuine serial dependency barrier (contract/boundary lock before consumers, P0 security isolation before rewrites, or a data-cutover/rollback boundary). Focused cohesive work uses **1 wave**.
- **Variable Specs per Wave (`1..M_i`):** Use **1 spec** when a wave is tightly coupled, or split a wave into **2..`M_i` sibling specs** when it spans independent services, subsystems, adapters, or review owners.

| Initiative Scope | Artifact Footprint |
|---|---|
| **Focused (`1` wave × `1` spec)** | **1 standalone 10-section SDD spec.** Skip Master Plan and Parallel Plan ceremony. |
| **Multi-Spec or Multi-Wave (`>= 2` specs across `1..N` waves)** | 1. **Master SDD Implementation Plan:** Verified baseline, architecture blueprint, dependency DAG, Open Decisions, invariants, rollback matrix, and Blind-Critic summary.<br>2. **Component / Wave SDD Specs (`N` waves × `M_i` specs):** Full 10-section schema per spec.<br>3. **Parallelism & Disjoint-Slice Execution Plan** *(when `>= 2` specs/tracks run concurrently)*: Concurrent phases, strictly disjoint write lanes (`SDD07`), shared hot-file serialization (`SDD08`), and empirically probed sync gates (`SDD11`). |

## 3. Canonical 10-Section SDD Schema

Every standalone or component SDD specification MUST include all 10 substantive sections (`SDD01`):

1. **Problem Definition:** Verified current state, impact, and affected personas/systems.
2. **Scope:** Explicit `In Scope` and `Out of Scope` boundaries.
3. **User Flows:** Entry points, actor/system steps, and concrete outcomes.
4. **UI / Operator States (`SDD02`):** Explicitly define all **5 states** (`Default`, `Loading`, `Error`, `Empty`, `Success`) across real UI, CLI, API, daemon, hook, or CI surfaces — never `"N/A"`.
5. **Business Logic (`SDD03`):** Deterministic `IF [Condition] -> THEN [Behavior]` rules or decision tables, including explicit validation precedence.
6. **Edge Cases:** Missing/malformed inputs, unset vs. empty-string config, concurrency/races, resource/ephemeral-disk limits, and failure recovery.
7. **Data Structures:** Exact schemas, types, env/config defaults, wire payloads, and storage keys.
8. **Permissions & Roles:** Principals, authN/authZ rules, and fail-closed rejection behavior.
9. **Acceptance Criteria (`SDD03`):** Numbered, objective, testable `AC-*` outcomes with probed verification checks.
10. **Validation Checklist (`SDD06`):** Completed 10-point pre-development sign-off table (`0` unresolved `FAIL`/`OPEN`/`TBD`).

## 4. Blind-Critic Loop & Mechanical Pre-Dev Gate

1. **Eliminate Ambiguity (`SDD04`):** Replace `should`, `might`, `could`, `depending on`, `as appropriate`, `TBD`, `TODO`, `etc.`, `various`, `properly`, and `handle gracefully` in normative sections with deterministic rules.
2. **Blind-Critic Self-Validation (`SDD06`):** Audit every draft across all 5 lenses in [references/validation-and-critic-rubric.md](references/validation-and-critic-rubric.md) (*Security & Fail-Closed*, *Contract & Wire Parity*, *Completeness & Ambiguity*, *Lifecycle, Resources & Rollback*, *Toolchain, CI & Hygiene*). Refine immediately whenever draft score `< 8/10`; log Initial Score, Findings, Refinements, Final Score (`>= 8/10`), and explicit `GO` verdict.
3. **Run Read-Only Mechanical Gate (`W5-AgentHarness`):** Before sign-off, run the pure-stdlib `<1s` validator against the spec file or suite directory and resolve every finding (`0E/0W`):
   ```bash
   python3 -B scripts/check_sdd_spec.py <spec-or-suite-dir> --repo <repo_root> --strict [--public-repo]
   ```

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `SDD01` Canonical 10 sections + In/Out Scope | `W1-Contract` / `W4` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD02` All 5 UI/Operator states covered | `W1-Contract` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD03` Deterministic `IF->THEN`/table & `AC-*` | `W1-Contract` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD04` Ban ambiguous/weasel normative terms | `W1-Contract` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD05` Live repo path grounding & `[new]` tags | `W1-Contract` / `W2` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD06` Blind-Critic `>=8/10` + `GO` + Checklist | `W3` / `W4` / `W5` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD07` Disjoint concurrent write-lane matrix | `W2-Parity` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD08` Shared hot-file serialization rules | `W2-Parity` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD09` Relative suite link & index integrity | `W2-Parity` / `W4` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD10` Secret & `--public-repo` leak guard | `W2-Parity` / `W5` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| `SDD11` Verification command & glob trap guard | `W2-Parity` | [scripts/check_sdd_spec.py](scripts/check_sdd_spec.py) | YES |
| Baseline recon, live command probes & risk judgment | `W1`–`W4` | Prose (Sections 1–4) + Critic Rubric | — |
