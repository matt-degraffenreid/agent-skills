# SDD Execution Kickoff Brief Templates

Select the template proportional to the SDD suite topology detected by preflight:
- **Template A (Focused 1-Wave):** Standalone single-spec SDD.
- **Template B (Multi-Wave / Parallel Suite):** Multi-spec or multi-wave SDD with disjoint write lanes and serial sync gates.

**Pointer-First Discipline:** Keep the brief crisp (`<= 100` lines, `<= 1,600` words, `<= 550` characters per bullet). Point to canonical SDD files for granular routes, schemas, file matrices, and line ranges instead of copying spec bodies into the brief. Always use workspace-relative paths (`packages/<repo>`, `docs/specs/...`, `./repo`, `./sdd-suite`)—never hardcoded user home paths or conversation-brain UUIDs.

---

## Template A — Focused Single-Wave Execution Kickoff Brief

```markdown
# Execution Kickoff Brief — <Initiative Name>

## 1. Execution Authorization & Scope
- **Execution Authorization:** `LIVE_EXECUTION_AUTHORIZED` — Apply all changes directly in the target repository (NOT read-only; explicitly overrides the SDD pre-code hold).
- **Wave Scope:** `Single Wave (Wave 0)` — Implement the standalone specification end-to-end.
- **Autonomy Policy:** `CONTINUOUS_END_TO_END` — Complete implementation, verification, and local commits without pausing for intermediate approval.
- **Locked Decisions:** `<Signed-off decisions or "All decisions locked in specification">`

## 2. Canonical SSoT & Verified Baseline
- **Target Repository:** `<workspace-relative repo path>`
- **Target Environment / Toolchain:** `<authoritative build, test, lint, and VCS toolchain>`
- **Baseline Branch:** `<live branch>`
- **Baseline Commit:** `<live short SHA>` (reconciliation: `<exact match | reconcile delta vs SDD SHA <sha> before editing>`; working tree: `<clean | preserve pre-existing dirty files: <file>>`)
- **SDD Suite Source:** `<workspace-relative SDD file path>`
  - `<spec-filename.md>`

## 3. Execution & Verification Gates
1. Reconcile any delta between the specification baseline and live `HEAD` before editing.
2. Implement all requirements and acceptance criteria strictly per `<spec-filename.md>`.
3. Pass the **Final Release Gate** using all verified lint, typecheck, unit/integration test, and sanitization commands in the SDD.
4. Run an **independent final verification** pass confirming zero regressions against Acceptance Criteria.

## 4. Operational Policies & Guardrails
- **VCS, Branch & Commit Policy:** Target branch `<branch>`. Policy: `LOCAL_ATOMIC_COMMITS_NO_PUSH` — create incremental atomic conventional commits (per `atomic-conventional-commits`) as slices pass gates; keep all commits strictly local (no remote push or auto-submit).
- **External Prerequisites & Fallback Policy:** `LOCAL_OFFLINE_ONLY` (or `LIVE_WITH_LOCAL_FALLBACK` / `FAIL_CLOSED_AT_EXTERNAL_GATE` reporting unavailable external checks under `Pending Manual Verification`).
- **Docs / ADR / AGENTS.md Disposition:** `UPDATE_AS_SPECIFIED` (or `GENERATE_POST_CUTOVER` / `KEEP_READ_ONLY`).
- **Out-of-Scope & Hard Guardrails:**
  - Keep protected paths outside the specification boundary untouched (`<paths>`).
  - Enforce repository security, sanitization, and dependency constraints.
- **Cutover & Clean-Tree Exit Criteria:**
  - Verify post-cutover deletion/absence of any retired legacy paths and zero leftover dead references.
  - Remove temporary worktrees and scratch artifacts; leave a clean working tree and report final commit SHAs plus verbatim gate results.
```

---

## Template B — Multi-Wave / Parallel Execution Kickoff Brief

```markdown
# Execution Kickoff Brief — <Initiative Name>

## 1. Execution Authorization & Scope
- **Execution Authorization:** `LIVE_EXECUTION_AUTHORIZED` — Execute all waves directly in the target repository (NOT read-only; explicitly overrides the SDD pre-code hold).
- **Wave Scope:** `All Waves (Wave 0..Wave N)` — Execute every wave, lane, and cutover step end-to-end.
- **Autonomy Policy:** `CONTINUOUS_END_TO_END` — Advance automatically across every Sync Gate once green; do NOT pause after Wave 0 or Task 1 for intermediate approval.
- **Locked Decisions:** `<Signed-off decision summary, e.g., D1=A, D2=B (full rationale in master-plan.md)>`

## 2. Canonical SSoT & Verified Baseline
- **Target Repository:** `<workspace-relative repo path>`
- **Target Environment / Toolchain:** `<authoritative build, test, lint, IaC, and VCS toolchain>`
- **Baseline Branch:** `<live branch>`
- **Baseline Commit:** `<live short SHA>` (reconciliation: `<exact match | reconcile delta vs SDD SHA <sha> before Wave 0>`; working tree: `<clean | do NOT modify/stage/commit/revert pre-existing dirty files: <file>>`)
- **SDD Suite Source:** `<workspace-relative SDD directory path>`
  - Master Plan: `<master-plan.md>`
  - Parallel Plan: `<parallel-execution-plan.md>`
  - Wave Specs: `<spec-w0-....md>`, `<spec-w1-....md>`, `<...>` *(enumerate every Markdown file in the suite)*

## 3. Wave Schedule, Disjoint Lanes & Sync Gates
Follow `<parallel-execution-plan.md>` strictly for Exclusive Write Paths, Shared Hot-File Serialization Rules, and exact gate commands:
- **Wave 0 (Serial Foundation):** `<spec ID(s) & high-level outcome>` -> pass **Sync Gate `0 -> 1`**.
- **Wave 1..k (Concurrent Disjoint Lanes):** Run sibling lanes (`<Lane 1A, Lane 1B, ...>`) concurrently inside their Exclusive Write Paths. Enforce all **Shared Hot-File Serialization Rules** (`<key shared files>`) so concurrent lanes never edit shared hot-files simultaneously. Pass each **Sync Gate `i -> i+1`** before starting the next wave.
- **Wave N (Serial Convergence & Cutover):** Land converged wiring, retire legacy paths, pass the **Final Release Gate**, and run an **independent final verification** pass across all Acceptance Criteria.

## 4. Operational Policies & Hard Guardrails
- **VCS, Branch & Commit Policy:** Target branch `<branch>`. Policy: `<choose ONE: LOCAL_ATOMIC_COMMITS_NO_PUSH | LOCAL_UNCOMMITTED_DIFF | AUTHORIZED_REMOTE_SUBMIT>` — land incremental atomic conventional commits (per `atomic-conventional-commits`) as each wave/lane clears its Sync Gate. When using `LOCAL_ATOMIC_COMMITS_NO_PUSH`, keep all commits strictly local (never push to remotes and never auto-submit external CLs/PRs; stage external CLs as pending/dry-run only).
- **External Prerequisites & Fallback Policy:** `<LOCAL_OFFLINE_ONLY | LIVE_WITH_LOCAL_FALLBACK | FAIL_CLOSED_AT_EXTERNAL_GATE>` — `<Concrete offline verification rule when cloud/CI/soak/registry prerequisites are unavailable, reporting every skipped external gate under Pending Manual Verification>`.
- **Docs / ADR / AGENTS.md Disposition:** `<UPDATE_AS_SPECIFIED | GENERATE_POST_CUTOVER | KEEP_READ_ONLY>` — `<Clarify exact docs/ADR/AGENTS.md scope>`.
- **Out-of-Scope & Hard Guardrails:**
  - Keep excluded paths/subsystems strictly untouched (`<protected paths>`).
  - Ensure all policies are mutually consistent (no conflicting cutover or submission clauses).
  - Enforce repository security, sanitization, and dependency pinning invariants at every gate.
- **Cutover & Clean-Tree Exit Criteria:**
  - Verify post-cutover deletion/absence of every retired legacy file/directory specified in the SDD AND zero leftover dead references.
  - Clean up all temporary worktrees and scratch artifacts; leave a clean working tree (preserving any pre-existing dirty files named in Section 2).
  - Report final local commit SHAs per wave, verbatim Sync/Final Release Gate outputs, and all checks listed under `Pending Manual Verification`.
```
