---
name: po-sm-sharding
description: >-
  Stage 2.5 Product Owner & Scrum Master sharding skill for autonomous SDLC
  pipelines. Shards TDDs into atomic, disjoint DAG slices in tickets.toml,
  separates prefactoring from features, aligns risk tiers with ATDD/cliff
  budgets, enforces serial swarming, and trims YAGNI scope.
---

# Autonomous SDLC — PO/SM Sharding Skill (`po-sm-sharding`)

Automates Stage 2.5 of the autonomous SDLC pipeline:
1. Ingests approved TDDs and test designs from Stage 2 (`architect-bot`).
2. Shards work into 1–7 atomic, reviewable task slices (~100–300 LOC each) in `tickets.toml` (see [references/tickets-schema-and-dag.md](references/tickets-schema-and-dag.md)).
3. Enforces **Prefactoring First**: isolates shared types, port interfaces, and stateful test fakes into prerequisite Story 1 before parallel feature adapters.
4. Enforces **Disjoint Parallel Ownership & Mandatory Fan-In**: prevents concurrent `allowed_paths` overlaps and converges parallel slices into a wiring + E2E fan-in slice.
5. Aligns **Risk-Tier Inference** with ATDD Red and tool-call cliff budgets, applies **Serial Swarming**, and trims speculative YAGNI scope.

## Core Guardrails & Sharding Invariants

### 1. `small-cl-and-prefactor-sharder`
- **Prefactoring & Shared Seam First:** Never mix structural refactoring with behavioral feature work in the same slice. For multi-adapter epics (`>=2` parallel code lanes), Story 1 (`after = []`) MUST lock typed domain models, `interfaces.py` Protocol/ABC ports, dependency manifests, and shared `tests/fakes.py` so downstream shards never reinvent mocks or drift on types.
- **Small, Atomic Work Units:** Keep each slice to a single logical responsibility (~100–300 LOC) with explicit `after = [...]` DAG edges.
- **Strict Disjoint `allowed_paths`:** Concurrent (`after`-independent) slices MUST have disjoint `allowed_paths` (verified conservatively by prefix/glob overlap). Scope globs to the service or module directory — never use `*` or `**` — and protect repo-wide lockfiles (`uv.lock`, `Makefile`, `.factory/**`) in `protected_paths`.

### 2. `serial-swarming-scheduler`
- **Serial Swarming over Multitasking:** Prioritize `QUEUED` slices belonging to the currently active in-flight issue before opening slices for brand-new issues.
- **Priority-0 Preemption:** `FIX_REQUIRED` (QA defect) slices preempt all new development immediately to close the feedback loop.
- **No Optimistic Stacking:** A dependent slice may not start until every `after` blocker reaches `APPROVED` or `MERGED` (prevents orphaned upstream QA fixes).

### 3. `yagni-and-prototype-scope-trimmer`
- **YAGNI:** Prune speculative abstractions, plugin frameworks, and unrequested extension hooks. Use `1–2` direct slices for surgical patches; use a Diamond DAG only when coordinating parallel capability modules.
- **Mandatory Fan-In Slice:** Whenever `>=2` parallel code-producing slices target the same deliverable unit, add a downstream fan-in slice (`after = [<parallel-ids>]`) covering the composition entrypoint and a stateful-fake E2E integration test.

### 4. `tickets.toml` Schema, Risk Tiers & Contract Parity
- **Canonical Entry Fields:** Every `[[entry]]` MUST declare an integer or strict kebab-case `id` (prefer sequential `"1"`, `"2"`, ... for `tickets.py status` compatibility), `type = "story"`, `title`, `description`, `covers = ["CAP-..."]`, `risk` (`"low" | "medium" | "high"`), `after = [...]`, non-empty `allowed_paths`, `protected_paths`, stack-native `test_cmd` (`<10s`), and deterministic `lint_cmd`.
- **Risk-Tier Parity:** Tag `risk = "high"` whenever a slice declares `api_contracts`, touches `>=3` `allowed_paths` globs, has `>=2` `after` dependencies, touches infra/Terraform/deploy paths, or owns stateful concurrency/reducer logic. Under-tagging `high` slices causes premature tool-call cliff terminations and skipped ATDD Red checks.
- **External API & Narrow-Exemption Discipline:** If `api_contracts` declares OAuth client-credentials auth, explicitly include the token exchange endpoint (`POST .../oauth/token` or `/token`). When specifying guard/linter exemptions or contract error codes, narrow to the exact synthetic/invalid class (never blanket-exempt a directory) and preserve sibling contract tokens.

### 5. Explicit Definition of Done & 5-Block Design-Lock
Every slice spec must include:
1. Unambiguous acceptance criteria mapped to `CAP-n` IDs (`covers`).
2. `allowed_paths` / `protected_paths` and a **downstream caller & state-owner sweep** (propagating new defaulted config parameters across `application/` and `adapters/` callers in the same slice).
3. Explicit **Chosen Interpretation vs. Rejected Alternative** whenever broad qualifiers (`"all"`, `"any"`, `"whenever"`) appear.
4. Verification matrix covering **Normal**, **Boundary / Empty / Null**, and **Error** (`401`, `429`, `5xx`, `SIGTERM`, malformed payload) cases.
5. Explicit `<10s` `test_cmd` (preserving system `PATH`) and `lint_cmd` before entering `QUEUED`.
