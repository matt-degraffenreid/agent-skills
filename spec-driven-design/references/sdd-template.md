# SDD Templates (Single Spec, Multi-Wave/Multi-Spec Master Plan, Parallel Plan)

Use these copy-ready skeletons to structure either a **focused standalone spec** (`1` wave × `1` spec) or a **multi-spec / multi-wave suite** (`1..N` waves × `1..M_i` specs per wave).

> **Path Grounding Convention (`SDD05`):** Cite existing files using canonical repo-relative paths. Always annotate proposed net-new files with `[new]` (e.g., `` `src/pkg/validator.py` [new] ``) in spec headers and prose so automated grounding distinguishes live files from planned creations.

---

## Template A: Standalone / Component 10-Section SDD Specification

````markdown
# SDD Specification — <Component / Feature / Wave-Slice Title>

- **Initiative / Anchor:** <Program or project name>
- **Target Codebase:** `<existing/repo/path>` (`<existing/file.py>`, `<planned/new_file.py>` [new])
- **Placement:** <Standalone (`1` wave x `1` spec) | Wave `k` — Spec `<id>` of `<M_k>`>
- **Upstream Dependencies:** <None | links to prerequisite specs>
- **Downstream Dependents:** <None | links to dependent specs>
- **SDD Status:** Validated — Zero Production Code Modified

---

## 1. Problem Definition

### What Is Happening Today (Fact)
- <Concrete current state citing verified existing files, symbols, logging/storage sinks, and observed baseline command/test behavior.>

### Why It Is a Problem
- <Operational, security, availability, resource-exhaustion, or maintainability impact.>

### Who Is Affected
- **<Persona / System 1>:** <Impact>
- **<Persona / System 2>:** <Impact>

---

## 2. Scope

### In Scope
- <Explicit deliverables, modified existing files, and `[new]` files/surfaces covered.>

### Out of Scope
- <Explicit exclusions and work deferred to other specs/waves.>

---

## 3. User Flows

### Flow 1 — <Flow Name>
1. **Entry Point:** <How the user, caller, CLI, or system triggers the flow.>
2. **Action:** <Deterministic sequence of steps and system interactions.>
3. **Outcome:** <Observable result, state transition, exit code, or output.>

---

## 4. UI / Operator States

Map all 5 states across every affected surface (UI views, API endpoints, CLI commands, background workers, probes, or CI gates):

| Surface | Default | Loading | Error | Empty | Success |
|---|---|---|---|---|---|
| **<Surface 1>** | <Initial/idle state> | <In-flight/processing state> | <Exact failure state, code & diagnostic> | <Zero-data / unconfigured / no-op state> | <Completed state & visible signal> |

---

## 5. Business Logic

Express every rule deterministically (zero `should`/`might`/`TBD`/`etc.`):

1. **<Rule Name>:**
   - `IF` <exact condition A> `AND` <exact condition B> `-> THEN` <exact behavior / return code / mutation>.
   - `ELSE` `-> THEN` <explicit fallback or fail-closed error>.
2. **Validation Precedence:**
   - Execute checks strictly in order: (1) <auth/access>, (2) <path/parameter bounds>, (3) <payload parse>, (4) <domain invariant>, (5) <external I/O>.

---

## 6. Edge Cases

| ID | Scenario | Expected System Behavior |
|---|---|---|
| `EC-01` | <Missing, unset, empty-string `""`, or malformed input> | <Exact deterministic behavior> |
| `EC-02` | <Concurrent access, lock reentrancy, retry, or race condition> | <Exact isolation/locking/idempotency behavior> |
| `EC-03` | <Downstream timeout, ephemeral disk/memory cap, or partial failure> | <Exact retry, backoff, fail-closed, or rollback behavior> |

---

## 7. Data Structures

### 7.1 Configuration / Environment Contract
| Name | Type / Format | Default (Unset) | Empty Value (`""`) Behavior | Required in Prod |
|---|---|---|---|---|
| `<VAR_NAME>` | `<type / regex>` | `<default or unset>` | `<fail closed / fallback>` | `Yes` / `No` |

### 7.2 Schemas, Wire Payloads & Storage Keys
```text
<Exact JSON/proto/SQL/key/interface definitions>
```

---

## 8. Permissions & Roles

| Principal / Role | Target Resource / Action | Auth Mechanism & Condition | Failure Behavior |
|---|---|---|---|
| **<Caller / Role>** | `<endpoint / command / file>` | `<authN + authZ rule>` | `<exact HTTP/exit/WS error; fail-closed>` |

---

## 9. Acceptance Criteria

1. **`AC-01` (<Short Title>):** <Objective pass/fail condition + empirically probed verification command/glob.>
2. **`AC-02` (<Short Title>):** <Objective pass/fail condition + empirically probed verification command/glob.>

---

## 10. Validation Checklist

| # | Pre-Development Validation Gate | Status | Evidence / Anchor |
|---|---|---|---|
| 1 | Problem clearly defines today's gap, impact, and affected personas | **PASS** | Section 1 |
| 2 | Scope explicitly separates In Scope and Out of Scope | **PASS** | Section 2 |
| 3 | User Flows define entry points, actions, and concrete outcomes | **PASS** | Section 3 |
| 4 | All 5 UI / Operator States (`Default`, `Loading`, `Error`, `Empty`, `Success`) defined | **PASS** | Section 4 |
| 5 | Business Logic uses deterministic `IF -> THEN` rules or decision tables | **PASS** | Section 5 |
| 6 | Edge Cases cover invalid input, concurrency, resources, and failure/recovery | **PASS** | Section 6 |
| 7 | Data Structures specify types, defaults, wire formats, and storage keys | **PASS** | Section 7 |
| 8 | Permissions & Roles define caller auth and fail-closed rejection behavior | **PASS** | Section 8 |
| 9 | Acceptance Criteria are numbered, measurable, and empirically verified | **PASS** | Section 9 |
| 10 | Mechanical gate (`check_sdd_spec.py --strict`) passes with `0E/0W` | **PASS** | Blind-Critic Log |

---

## Blind-Critic Validation Log

- **Initial Draft Completeness Score:** `<X.X / 10>`
- **Findings Identified:**
  1. *(<Lens Name>)* <Concrete defect or gap caught in initial draft.>
- **Refinements Applied:** <Exact section updates made to resolve every finding.>
- **Mechanical Gate Result:** `check_sdd_spec.py --strict`: `PASS (0 errors, 0 warnings)`
- **Final Completeness Score:** `<Y.Y / 10>` *(must be `>= 8/10`)*
- **Gate Verdict:** **`GO`** *(or **`REVISE`** if unresolved blockers remain)*
````

---

## Template B: Multi-Wave / Multi-Spec Master SDD Implementation Plan

Use when an initiative spans `>= 2` specs across `1..N` waves. Adapt the number of waves (`N`) and specs per wave (`M_i`) freely to the problem:

```markdown
# Master SDD Implementation Plan — <Initiative Title>

- **Target Codebase:** `<repo / directory>`
- **Posture:** Strict Pre-Code SDD Gate — Zero production code edits until specs pass validation and Open Decisions are signed off.
- **Companion Parallel Plan:** [parallel-execution-plan.md](./parallel-execution-plan.md) *(include when `>= 2` specs/tracks run concurrently)*

## 1. Verified Baseline & Reconciliation (Fact vs. Assumption)
- Summarize verified live metrics, routes, entrypoints, runtime logging/storage sinks, installed tool versions, probed baseline command behavior, and any placeholder-vs-live reconciliations.

## 2. Variable Wave & Spec Topology (`N` Waves × Variable `M_i` Specs per Wave)

| Wave | Spec ID | Spec Document | Rationale for Wave / Split | Draft Score | Final Score | Verdict |
|---|---|---|---|---:|---:|---|
| **Wave 0** | `W0-S1` | [spec-w0-foundation.md](./spec-w0-foundation.md) | Serial contract/security foundation | `7.0/10` | `9.5/10` | **GO** |
| **Wave 1** | `W1-S1` | [spec-w1-service-a.md](./spec-w1-service-a.md) | Independent Service A (parallel with `W1-S2`) | `7.5/10` | `9.4/10` | **GO** |
| **Wave 1** | `W1-S2` | [spec-w1-service-b.md](./spec-w1-service-b.md) | Independent Service B (parallel with `W1-S1`) | `7.0/10` | `9.2/10` | **GO** |
| **Wave 2** | `W2-S1` | [spec-w2-integration.md](./spec-w2-integration.md) | Convergence, cutover & E2E verification | `8.0/10` | `9.6/10` | **GO** |

## 3. Target Architecture & Cross-Spec Dependency DAG
- Include a Mermaid `flowchart LR` showing genuine serial barriers vs. parallel fan-out.

## 4. Open Decisions Requiring Sign-Off
| ID | Decision | Options | Recommended Default | Owner / Gate |
|---|---|---|---|---|
| `D1` | <Trade-off> | <A vs. B> | <Default + rationale> | <Reviewer> |

## 5. Non-Negotiable Invariants & Cross-Wave Rollback Matrix
| Wave / Spec | Instant Runtime Rollback | Code-Level Rollback Blast Radius |
|---|---|---|
| `W0-S1` | <Feature flag / env toggle> | <Isolated file/module scope> |
```

---

## Template C: Parallelism & Disjoint-Slice Execution Plan

Use whenever `>= 2` specs or workstreams can execute concurrently:

```markdown
# Parallelism & Disjoint-Slice Execution Plan — <Initiative Title>

- **Master Plan:** [master-plan.md](./master-plan.md)
- **Specs Covered:** [spec-w0-foundation.md](./spec-w0-foundation.md), [spec-w1-service-a.md](./spec-w1-service-a.md), [spec-w1-service-b.md](./spec-w1-service-b.md), [spec-w2-integration.md](./spec-w2-integration.md)

## 1. Execution Dependency DAG
- Mermaid `flowchart LR` distinguishing serial barriers from concurrent phases.

## 2. Phase-by-Phase Disjoint Lane Matrix

### Phase 0 — Serial Foundation
| Lane | Spec(s) | Exclusive Write Paths | Hard Prerequisites |
|---|---|---|---|
| **Lane 0** | `W0-S1` | `packages/core/**`, `pyproject.toml`, `uv.lock` | None |

### Phase 1 — Concurrent Fan-Out (`2` Parallel Lanes)
| Lane | Spec(s) | Exclusive Write Paths | Hard Prerequisites |
|---|---|---|---|
| **Lane A** | `W1-S1` | `services/service-a/**` | Phase 0 Sync Gate |
| **Lane B** | `W1-S2` | `services/service-b/**` | Phase 0 Sync Gate |

### Phase 2 — Convergence & Cutover
| Lane | Spec(s) | Exclusive Write Paths | Hard Prerequisites |
|---|---|---|---|
| **Lane C** | `W2-S1` | `bootstrap.py`, `.github/workflows/ci.yml`, `tests/e2e/**` | Lane A + Lane B |

## 3. Shared Hot-File Serialization Rules
| # | Shared Hotspot File(s) | Exclusive Owner / Serialization Rule |
|---|---|---|
| **1** | `pyproject.toml`, `uv.lock` | Locked once in **Phase 0 (Lane 0)**; read-only in Phase 1. |
| **2** | `.github/workflows/ci.yml`, `bootstrap.py` | Frozen in Phases 0–1; modified exclusively in **Phase 2 (Lane C)**. |

## 4. Phase Sync Barriers (Merge-Blocking Gates)
- **Sync Gate 0 -> 1:** <Empirically probed commands, verified file globs, and exit criteria.>
- **Sync Gate 1 -> 2:** <Empirically probed commands, verified file globs, and exit criteria.>
```
