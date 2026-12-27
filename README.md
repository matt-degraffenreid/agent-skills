# Agent Skills

Production-tested, portable skills, deterministic validation scripts, and multi-stage software delivery rubrics for AI coding agents (**Claude Code**, **Gemini CLI**, **OpenAI Codex**, **Cursor**, and any `SKILL.md`-compatible agent).

> **Zero external dependencies:** Every bundled validation and sync script runs on pure Python 3.11+ standard library.

---

## Domain Bundles

| Bundle | Skills | Focus | Claude Code Plugin |
|---|---:|---|---|
| [`engineering/`](./engineering/README.md) | 27 | Spec-Driven Design (SDD), execution kickoff, adversarial TDD/diff/artifact review, release gating, atomic Conventional Commits, onboarding, contract-driven verification, deterministic simulation testing, evolutionary API migration, tests-as-data verification shapes, legacy characterization & seams, data contracts for agent-ready data, feature toggle lifecycles, domain-oriented observability, event-driven/CQRS boundaries, distributed coordination, resilient integrations, evolutionary database design, bounded-context domain modeling, automated codemods & safe refactoring, ADRs & evolutionary fitness, continuous delivery & reproducible pipelines, modular frontend architecture, and mechanical sympathy & performance invariants | `engineering-skills@agent-skills` |
| [`agent-architecture/`](./agent-architecture/README.md) | 7 | Tools vs. Skills vs. Sub-Agents design boundaries, persistent cognitive memory/ledger patterns, coding agent harness engineering, durable WAL/replay agent execution, agentic security boundaries, LLM DSL/structured boundaries, and orchestrator working-memory budgets | `agent-architecture-skills@agent-skills` |
| [`autonomous-sdlc/`](./autonomous-sdlc/README.md) | 10 | Multi-stage autonomous SDLC assembly line: PM intake/PRD synthesis, codebase recon, system architecture, DAG slicing, Dev/QA stations, orchestrator invariants, spin watchdogs, UX/docs parity, postmortems | `autonomous-sdlc-skills@agent-skills` |
| [`product-and-craft/`](./product-and-craft/README.md) | 3 | Laws of UX / Material 3 accessibility, build-vs-buy technical evaluation, and developer documentation style and technical writing | `product-and-craft-skills@agent-skills` |
| **Total** | **47** | **4 domain plugins + 27 deterministic Python CLI gates** | — |

---

## Quick Start

### Claude Code (Plugin Marketplace)

Register this repository in Claude Code:

```bash
/plugin marketplace add matt-degraffenreid/agent-skills
/plugin install engineering-skills@agent-skills
/plugin install agent-architecture-skills@agent-skills
/plugin install autonomous-sdlc-skills@agent-skills
/plugin install product-and-craft-skills@agent-skills
```

Or test a domain bundle locally with Claude Code:

```bash
claude --plugin-dir ./engineering
```

### Gemini CLI, Codex, Cursor & Cross-Agent Sync

Use [`scripts/sync_skills.py`](./scripts/sync_skills.py) (defaults to safe `--dry-run`; pass `--apply` to install):

```bash
# Preview installation into ~/.agents/skills
python3 -B scripts/sync_skills.py --target agents

# Install engineering skills into Claude Code, Gemini CLI, Codex, or Cursor
python3 -B scripts/sync_skills.py --target claude --domain engineering --apply
python3 -B scripts/sync_skills.py --target gemini --domain all --mode symlink --apply
python3 -B scripts/sync_skills.py --target codex --apply
python3 -B scripts/sync_skills.py --target cursor --apply
```

---

## Role-Based Guides

- **Software Engineers:** Start with [`spec-driven-design`](./engineering/skills/spec-driven-design/SKILL.md) -> [`sdd-execution-kickoff`](./engineering/skills/sdd-execution-kickoff/SKILL.md) -> [`adversarial-spec-to-tdd`](./engineering/skills/adversarial-spec-to-tdd/SKILL.md) -> [`atomic-conventional-commits`](./engineering/skills/atomic-conventional-commits/SKILL.md), and harden verification, migrations, distributed state, resilience, persistence, domain boundaries, delivery pipelines, frontends, and performance with [`contract-driven-verification`](./engineering/skills/contract-driven-verification/SKILL.md), [`deterministic-simulation-testing`](./engineering/skills/deterministic-simulation-testing/SKILL.md), [`evolutionary-api-migration`](./engineering/skills/evolutionary-api-migration/SKILL.md), [`tests-as-data-and-verification-shapes`](./engineering/skills/tests-as-data-and-verification-shapes/SKILL.md), [`legacy-characterization-and-seam-discovery`](./engineering/skills/legacy-characterization-and-seam-discovery/SKILL.md), [`data-contracts-and-agent-ready-data`](./engineering/skills/data-contracts-and-agent-ready-data/SKILL.md), [`feature-toggle-lifecycle`](./engineering/skills/feature-toggle-lifecycle/SKILL.md), [`domain-oriented-observability`](./engineering/skills/domain-oriented-observability/SKILL.md), [`event-driven-and-cqrs-boundaries`](./engineering/skills/event-driven-and-cqrs-boundaries/SKILL.md), [`distributed-coordination-patterns`](./engineering/skills/distributed-coordination-patterns/SKILL.md), [`resilient-integration-patterns`](./engineering/skills/resilient-integration-patterns/SKILL.md), [`evolutionary-database-design`](./engineering/skills/evolutionary-database-design/SKILL.md), [`bounded-context-and-domain-modeling`](./engineering/skills/bounded-context-and-domain-modeling/SKILL.md), [`automated-codemods-and-safe-refactoring`](./engineering/skills/automated-codemods-and-safe-refactoring/SKILL.md), [`architecture-decision-records-and-fitness`](./engineering/skills/architecture-decision-records-and-fitness/SKILL.md), [`continuous-delivery-and-reproducible-pipelines`](./engineering/skills/continuous-delivery-and-reproducible-pipelines/SKILL.md), [`frontend-modular-architecture`](./engineering/skills/frontend-modular-architecture/SKILL.md), and [`mechanical-sympathy-and-performance-invariants`](./engineering/skills/mechanical-sympathy-and-performance-invariants/SKILL.md).
- **Tech Leads & Reviewers:** Pair [`adversarial-diff-review`](./engineering/skills/adversarial-diff-review/SKILL.md), [`adversarial-artifact-review`](./engineering/skills/adversarial-artifact-review/SKILL.md), [`release-evidence-gate`](./engineering/skills/release-evidence-gate/SKILL.md), and [`micro-lens-codebase-onboarding`](./engineering/skills/micro-lens-codebase-onboarding/SKILL.md).
- **AI Agent Builders:** Use [`agent-authoring`](./agent-architecture/skills/agent-authoring/SKILL.md), [`coding-agent-harness-engineering`](./agent-architecture/skills/coding-agent-harness-engineering/SKILL.md), [`durable-agent-execution`](./agent-architecture/skills/durable-agent-execution/SKILL.md), [`agentic-security-boundaries`](./agent-architecture/skills/agentic-security-boundaries/SKILL.md), [`llm-dsl-and-structured-boundaries`](./agent-architecture/skills/llm-dsl-and-structured-boundaries/SKILL.md), [`orchestrator-working-memory-budget`](./agent-architecture/skills/orchestrator-working-memory-budget/SKILL.md), [`mosan-core`](./agent-architecture/skills/mosan-core/SKILL.md), and the full [`autonomous-sdlc/`](./autonomous-sdlc/README.md) station suite.
- **Product, UX & Docs:** Use [`uxr-laws-of-ux`](./product-and-craft/skills/uxr-laws-of-ux/SKILL.md), [`competitive-and-tool-evaluation`](./product-and-craft/skills/competitive-and-tool-evaluation/SKILL.md), and [`developer-docs-style`](./product-and-craft/skills/developer-docs-style/SKILL.md).
- **Architecture Triage & Research:** See [`docs/fowler-architecture-triage.md`](./docs/fowler-architecture-triage.md) for the Martin Fowler tag-index audit, candidate selection matrix, complete 43-retained-tag disposition, and Tools vs. Skills vs. Sub-Agents architecture map behind the twenty-three deterministic exoskeleton skills.

---

## Full Skill Catalog

### `engineering/` (27 skills)

| Skill | Purpose | Bundled Tooling |
|---|---|---|
| [`spec-driven-design`](./engineering/skills/spec-driven-design/SKILL.md) | 10-section pre-code SDD specs, Blind-Critic rubric, wave/lane planning | [`check_sdd_spec.py`](./engineering/skills/spec-driven-design/scripts/check_sdd_spec.py) |
| [`sdd-execution-kickoff`](./engineering/skills/sdd-execution-kickoff/SKILL.md) | Converts signed-off SDDs into KOF01–KOF13-validated execution briefs | [`sdd_kickoff_tool.py`](./engineering/skills/sdd-execution-kickoff/scripts/sdd_kickoff_tool.py) |
| [`spec-and-slice`](./engineering/skills/spec-and-slice/SKILL.md) | Ambiguity triage, `CAP-n` traceability, archetypes, disjoint DAG slicing | `references/` |
| [`adversarial-spec-to-tdd`](./engineering/skills/adversarial-spec-to-tdd/SKILL.md) | Spec interrogation, 5-block design lock, Red-before-Green TDD, FC/IS | `references/` |
| [`adversarial-diff-review`](./engineering/skills/adversarial-diff-review/SKILL.md) | Read-only diff audit with 4 review lenses and P0/P1 severity triage | `lenses/` |
| [`adversarial-artifact-review`](./engineering/skills/adversarial-artifact-review/SKILL.md) | Fact/Assumption/Opinion + anti-green-fake grading for PRs, docs & tests | — |
| [`release-evidence-gate`](./engineering/skills/release-evidence-gate/SKILL.md) | Whole-epic release readiness gate across behavioral probes and parity | `references/` |
| [`atomic-conventional-commits`](./engineering/skills/atomic-conventional-commits/SKILL.md) | Single-purpose commit slicing and Conventional Commits v1.0.0 gate | [`check_atomic_commit.py`](./engineering/skills/atomic-conventional-commits/scripts/check_atomic_commit.py) |
| [`micro-lens-codebase-onboarding`](./engineering/skills/micro-lens-codebase-onboarding/SKILL.md) | 4-layer onboarding grounded in live symbol execution traces and invariant maps | — |
| [`contract-driven-verification`](./engineering/skills/contract-driven-verification/SKILL.md) | Contract Tests, Consumer-Driven Contracts, Tolerant Reader & anti-green-fake test audits (`CDC01`–`CDC06`) | [`check_contracts.py`](./engineering/skills/contract-driven-verification/scripts/check_contracts.py) |
| [`deterministic-simulation-testing`](./engineering/skills/deterministic-simulation-testing/SKILL.md) | Single-threaded virtual-tick DST, seeded gray-failure injection & flaky test eradication (`DST01`–`DST06`) | [`check_test_determinism.py`](./engineering/skills/deterministic-simulation-testing/scripts/check_test_determinism.py) |
| [`evolutionary-api-migration`](./engineering/skills/evolutionary-api-migration/SKILL.md) | Hexagonal SDK isolation, Branch by Abstraction, Parallel Change & Strangler Fig parity (`EVO01`–`EVO06`) | [`check_migration_boundary.py`](./engineering/skills/evolutionary-api-migration/scripts/check_migration_boundary.py) |
| [`tests-as-data-and-verification-shapes`](./engineering/skills/tests-as-data-and-verification-shapes/SKILL.md) | Declarative `*.cases.json` test tables, anti-green-fake assertion/skip audits, balanced verification shapes & Humble Object shells (`TAD01`–`TAD06`) | [`audit_test_architecture.py`](./engineering/skills/tests-as-data-and-verification-shapes/scripts/audit_test_architecture.py) |
| [`legacy-characterization-and-seam-discovery`](./engineering/skills/legacy-characterization-and-seam-discovery/SKILL.md) | Brownfield archaeology, Research-Review-Wrap workflows, SHA-256 golden masters, enabling-point seams & hermetic characterization tests (`LEG01`–`LEG06`) | [`check_legacy_seams.py`](./engineering/skills/legacy-characterization-and-seam-discovery/scripts/check_legacy_seams.py) |
| [`data-contracts-and-agent-ready-data`](./engineering/skills/data-contracts-and-agent-ready-data/SKILL.md) | ODCS data contracts, agent-ready semantic metadata, backward-compatible schema evolution, fitness functions & notebook productization (`DAT01`–`DAT06`) | [`check_data_product.py`](./engineering/skills/data-contracts-and-agent-ready-data/scripts/check_data_product.py) |
| [`feature-toggle-lifecycle`](./engineering/skills/feature-toggle-lifecycle/SKILL.md) | Toggle longevity/dynamism governance, Keystone Interface, Dark Launching, Canary Release, Toggle Router seams & dual-state verification (`FTG01`–`FTG06`) | [`check_feature_toggles.py`](./engineering/skills/feature-toggle-lifecycle/scripts/check_feature_toggles.py) |
| [`domain-oriented-observability`](./engineering/skills/domain-oriented-observability/SKILL.md) | Injectable Domain Probes, structured logging, PII redaction, bounded metric cardinality, QA in Production & isolated synthetic canaries (`OBS01`–`OBS06`) | [`check_domain_observability.py`](./engineering/skills/domain-oriented-observability/scripts/check_domain_observability.py) |
| [`event-driven-and-cqrs-boundaries`](./engineering/skills/event-driven-and-cqrs-boundaries/SKILL.md) | Event Notification vs. ECST vs. Event Sourcing vs. CQRS contracts, immutable past-tense envelopes, pure projections & bitemporal history (`EVT01`–`EVT06`) | [`check_event_architecture.py`](./engineering/skills/event-driven-and-cqrs-boundaries/scripts/check_event_architecture.py) |
| [`distributed-coordination-patterns`](./engineering/skills/distributed-coordination-patterns/SKILL.md) | Majority Quorum math, Generation Clock fencing tokens, bounded Leases/HeartBeats, logical clocks, Singular Update Queues & High-Water Mark reads (`DCP01`–`DCP06`) | [`check_distributed_coordination.py`](./engineering/skills/distributed-coordination-patterns/scripts/check_distributed_coordination.py) |
| [`resilient-integration-patterns`](./engineering/skills/resilient-integration-patterns/SKILL.md) | Finite remote timeouts, visible failure handling, anti-storm retries, Circuit Breakers, Gateway encapsulation, bounded pools & Application Databases (`RES01`–`RES06`) | [`check_resilience_boundaries.py`](./engineering/skills/resilient-integration-patterns/scripts/check_resilience_boundaries.py) |
| [`evolutionary-database-design`](./engineering/skills/evolutionary-database-design/SKILL.md) | Monotonic SQL migrations, Expand-Contract DDL safety, rollback parity, parameterized SQL boundaries & versioned schemaless documents (`DBM01`–`DBM06`) | [`check_db_migrations.py`](./engineering/skills/evolutionary-database-design/scripts/check_db_migrations.py) |
| [`bounded-context-and-domain-modeling`](./engineering/skills/bounded-context-and-domain-modeling/SKILL.md) | Bounded Contexts, Context Maps, Anti-Corruption Layer facades, Aggregate Roots, immutable Value Objects, Encapsulated Collections & Ubiquitous Language glossaries (`DDD01`–`DDD06`) | [`check_domain_boundaries.py`](./engineering/skills/bounded-context-and-domain-modeling/scripts/check_domain_boundaries.py) |
| [`automated-codemods-and-safe-refactoring`](./engineering/skills/automated-codemods-and-safe-refactoring/SKILL.md) | Class cohesion budgets, Flag Argument elimination, Data Clump extraction, CQS, Notification validation, idempotent AST codemods & Refactoring Boundaries (`REF01`–`REF06`) | [`check_refactoring_safety.py`](./engineering/skills/automated-codemods-and-safe-refactoring/scripts/check_refactoring_safety.py) |
| [`architecture-decision-records-and-fitness`](./engineering/skills/architecture-decision-records-and-fitness/SKILL.md) | Immutable ADRs, bidirectional superseding chains, Default/Trial/Retire technology radar, executable fitness functions & Dependency Inversion boundaries (`ADR01`–`ADR06`) | [`check_adr_fitness.py`](./engineering/skills/architecture-decision-records-and-fitness/scripts/check_adr_fitness.py) |
| [`continuous-delivery-and-reproducible-pipelines`](./engineering/skills/continuous-delivery-and-reproducible-pipelines/SKILL.md) | Reproducible Builds, pinned images/CI actions/dependencies, Immutable Servers, staged Deployment Pipelines, CD4ML provenance, Blue-Green rollback & trunk integration (`CDP01`–`CDP06`) | [`check_delivery_pipeline.py`](./engineering/skills/continuous-delivery-and-reproducible-pipelines/scripts/check_delivery_pipeline.py) |
| [`frontend-modular-architecture`](./engineering/skills/frontend-modular-architecture/SKILL.md) | Presentation-Domain Separation, Segregated DOM, Headless Component extraction, parallel SPA data fetching, Design Tokens & Micro Frontend isolation (`FMA01`–`FMA06`) | [`check_frontend_architecture.py`](./engineering/skills/frontend-modular-architecture/scripts/check_frontend_architecture.py) |
| [`mechanical-sympathy-and-performance-invariants`](./engineering/skills/mechanical-sympathy-and-performance-invariants/SKILL.md) | Mechanical Sympathy, LMAX Single-Writer concurrency, bounded backpressure queues, hot-loop allocation hygiene, tail-percentile benchmarks & Threshold Tests (`PRF01`–`PRF06`) | [`check_performance_invariants.py`](./engineering/skills/mechanical-sympathy-and-performance-invariants/scripts/check_performance_invariants.py) |

### `agent-architecture/` (7 skills)

| Skill | Purpose | Bundled Tooling |
|---|---|---|
| [`agent-authoring`](./agent-architecture/skills/agent-authoring/SKILL.md) | Tool vs. Skill vs. Sub-Agent architecture and schema/prompt boundaries | `references/examples.md` |
| [`mosan-core`](./agent-architecture/skills/mosan-core/SKILL.md) | Cognitive memory, SiLA ledgers, OSGM graphs & Gate 2 anti-fake-green critics | — |
| [`coding-agent-harness-engineering`](./agent-architecture/skills/coding-agent-harness-engineering/SKILL.md) | 2x2 Feedforward/Feedback x Computational/Inferential harnesses, layer fitness & ambient affordances (`HRN01`–`HRN06`) | [`audit_harness.py`](./agent-architecture/skills/coding-agent-harness-engineering/scripts/audit_harness.py) |
| [`durable-agent-execution`](./agent-architecture/skills/durable-agent-execution/SKILL.md) | Crash-recoverable long-horizon workflows via Steps, append-only WAL, replay, idempotency & Sagas (`DUR01`–`DUR06`) | [`check_durable_workflow.py`](./agent-architecture/skills/durable-agent-execution/scripts/check_durable_workflow.py) |
| [`agentic-security-boundaries`](./agent-architecture/skills/agentic-security-boundaries/SKILL.md) | Lethal Trifecta isolation, deterministic VibeSec gates, agile STRIDE threat modeling, parameterized SQL & secret hygiene (`SEC01`–`SEC06`) | [`check_agent_security.py`](./agent-architecture/skills/agentic-security-boundaries/scripts/check_agent_security.py) |
| [`llm-dsl-and-structured-boundaries`](./agent-architecture/skills/llm-dsl-and-structured-boundaries/SKILL.md) | Narrow DSLs, strict function-calling JSON schemas, deterministic output validators & SPDD version/eval pinning (`DSL01`–`DSL06`) | [`check_llm_boundaries.py`](./agent-architecture/skills/llm-dsl-and-structured-boundaries/scripts/check_llm_boundaries.py) |
| [`orchestrator-working-memory-budget`](./agent-architecture/skills/orchestrator-working-memory-budget/SKILL.md) | Disjoint POSIX write-scope isolation, worker turn/token/timeout budgets, bounded DAG fan-out & compact handoff contracts (`ORC01`–`ORC06`) | [`check_orchestration_budget.py`](./agent-architecture/skills/orchestrator-working-memory-budget/scripts/check_orchestration_budget.py) |

### `autonomous-sdlc/` (10 skills)

| Skill | Stage / Role | Extras |
|---|---|---|
| [`pm-bot`](./autonomous-sdlc/skills/pm-bot/SKILL.md) | Stage 1 PM intake triage, XY-problem elicitation & 9-section PRD synthesis | `references/` |
| [`codebase-recon`](./autonomous-sdlc/skills/codebase-recon/SKILL.md) | Stage 1.5 deterministic symbol/caller/monolith & worktree reconnaissance | `references/` |
| [`architect-bot`](./autonomous-sdlc/skills/architect-bot/SKILL.md) | Stage 2 decisive TDDs, two-way door reversibility, port & env parity | `references/` |
| [`po-sm-sharding`](./autonomous-sdlc/skills/po-sm-sharding/SKILL.md) | Stage 2.5 atomic `tickets.toml` DAG sharding, prefactoring & YAGNI trimming | `references/` |
| [`dev-station`](./autonomous-sdlc/skills/dev-station/SKILL.md) | Stage 3 TDD implementation, Functional Core/Imperative Shell & anti-vibe checks | `references/` |
| [`qa-station`](./autonomous-sdlc/skills/qa-station/SKILL.md) | Stage 3 read-only QA audit, fuzzing, DAMP assertions & `[P0|P1]` defect triage | — |
| [`factory-orchestrator`](./autonomous-sdlc/skills/factory-orchestrator/SKILL.md) | Serialized tick loop, warm-rework caps, quota routing & Priority-0 QA preemption | `references/` |
| [`spin-watchdog`](./autonomous-sdlc/skills/spin-watchdog/SKILL.md) | Transcript spin-loop detection, risk-tiered cliff budgets & 2-strike resets | `references/` |
| [`ux-and-docs`](./autonomous-sdlc/skills/ux-and-docs/SKILL.md) | Angular Material 3, a11y contrast, safe DOM/iframe bridges & 2-page runbooks | `uxr-laws-of-ux.md` |
| [`factory-postmortem-audit`](./autonomous-sdlc/skills/factory-postmortem-audit/SKILL.md) | Pipeline postmortem telemetry audit, bounce attribution & layer routing | — |

### `product-and-craft/` (3 skills)

| Skill | Purpose | Bundled Tooling |
|---|---|---|
| [`uxr-laws-of-ux`](./product-and-craft/skills/uxr-laws-of-ux/SKILL.md) | All 20 Laws of UX, 8 Interface Implementation Requirements, Material 3 & a11y audit | — |
| [`competitive-and-tool-evaluation`](./product-and-craft/skills/competitive-and-tool-evaluation/SKILL.md) | Build-vs-buy evaluation rubric (Core Thesis, Concrete Delta, ~75–80% Reuse Gravity) | — |
| [`developer-docs-style`](./product-and-craft/skills/developer-docs-style/SKILL.md) | Developer technical writing craft, inclusive/global word list, code/CLI/API style, and `--diff-only` gate | [`check_doc_style.py`](./product-and-craft/skills/developer-docs-style/scripts/check_doc_style.py) |

---

## Validation & Hygiene

Run the full repository validation suite (manifest checks, frontmatter validation, link checks, zero-leak scan, and embedded script probes):

```bash
python3 -B scripts/validate_skills.py --strict --run-scripts
```

See [CONTRIBUTING.md](./CONTRIBUTING.md) for authoring rules and [LICENSE](./LICENSE) (Apache-2.0).
