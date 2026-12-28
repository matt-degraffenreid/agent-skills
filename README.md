# Agent Skills

Use this repository to install 47 portable skills and 27 pure-stdlib Python validation scripts for AI coding agents, including Claude Code, OpenAI Codex, Gemini CLI, Cursor, GitHub Copilot CLI, Grok Build, Windsurf, and any `SKILL.md` or [Agent Plugins](https://agent-plugins.org/)-compatible client.

This repository provides skill instructions, deterministic verification CLIs, and generated plugin bundles. It doesn't include an agent runtime or require third-party Python packages.

## Before you begin

Before you run the bundled scripts locally, confirm you have:

- Python 3.11 or later (standard library only; zero external dependencies).
- Git, if you plan to clone the repository or run diff-scoped validation gates.

## Plugin collections

Run [`scripts/sync_ide_skills.py`](./scripts/sync_ide_skills.py) to generate every packaged format in [`plugins/`](./plugins/) from [`.claude-plugin/marketplace.json`](./.claude-plugin/marketplace.json).

The following table summarizes the four skill collections and the all-in-one bundle:

| Collection | Skills | Focus | Plugin |
|---|---:|---|---|
| [`engineering-skills`](./plugins/engineering-skills/README.md) | 27 | Spec-Driven Design (SDD), adversarial TDD and code review, release gating, Conventional Commits, contract and simulation testing, migrations, observability, distributed resilience, DDD, refactoring, ADRs, delivery pipelines, modular frontends, and performance | `engineering-skills@agent-skills` |
| [`agent-architecture-skills`](./plugins/agent-architecture-skills/README.md) | 7 | Tools versus skills versus sub-agents boundaries, cognitive memory ledgers, coding agent harness engineering, durable Write-Ahead Log (WAL) replay, agentic security boundaries, LLM DSL boundaries, and orchestrator working-memory budgets | `agent-architecture-skills@agent-skills` |
| [`autonomous-sdlc-skills`](./plugins/autonomous-sdlc-skills/README.md) | 10 | Multi-stage autonomous software delivery: product management intake, codebase reconnaissance, system architecture, DAG slicing, development and QA stations, orchestration invariants, spin watchdogs, UX and docs parity, and postmortems | `autonomous-sdlc-skills@agent-skills` |
| [`product-and-craft-skills`](./plugins/product-and-craft-skills/README.md) | 3 | Laws of UX and Material 3 accessibility, build-versus-buy technical evaluation, and developer documentation style | `product-and-craft-skills@agent-skills` |
| All-in-one ([`agent-skills`](./plugins/agent-skills/README.md)) | 47 | All four collections and all 27 deterministic Python CLI gates | `plugins/agent-skills/` |

## Install skills

Choose the installation method that matches your coding agent.

### Install with Claude Code plugin marketplace

To install collections from the Claude Code plugin marketplace, complete these steps:

1. Register this marketplace in Claude Code:

   ```bash
   /plugin marketplace add matt-degraffenreid/agent-skills
   ```

2. Install one or more plugin collections:

   ```bash
   /plugin install engineering-skills@agent-skills
   /plugin install agent-architecture-skills@agent-skills
   /plugin install autonomous-sdlc-skills@agent-skills
   /plugin install product-and-craft-skills@agent-skills
   ```

To test a generated plugin collection locally without adding the marketplace, run:

```bash
claude --plugin-dir ./plugins/engineering-skills
```

### Install with skills.sh

To install all 47 skills globally, run:

```bash
npx skills add matt-degraffenreid/agent-skills --all --global
```

To install a single skill by its root directory name, run:

```bash
npx skills add matt-degraffenreid/agent-skills/SKILL_NAME --global
```

Replace `SKILL_NAME` with any skill directory from [Skill catalog](#skill-catalog), such as `spec-driven-design` or `atomic-conventional-commits`.

### Install in OpenAI Codex

To install a collection in OpenAI Codex, complete these steps:

1. Register the marketplace:

   ```bash
   codex plugin marketplace add matt-degraffenreid/agent-skills
   ```

2. Add a collection (see [Plugin collections](#plugin-collections) for all names):

   ```bash
   codex plugin add engineering-skills@agent-skills
   ```

### Install in Gemini CLI

To install all 47 skills as a Gemini CLI extension, run:

```bash
gemini extensions install https://github.com/matt-degraffenreid/agent-skills
```

To package a release archive locally, run:

```bash
python3 -B scripts/build_gemini_extension.py agent-skills.tar.gz
```

### Install in GitHub Copilot CLI

To install a collection in GitHub Copilot CLI, complete these steps:

1. Register the marketplace:

   ```bash
   copilot plugin marketplace add matt-degraffenreid/agent-skills
   ```

2. Install a collection:

   ```bash
   copilot plugin install engineering-skills@agent-skills
   ```

### Install in Grok

To install a collection in Grok Build, complete these steps:

1. Register the marketplace:

   ```bash
   grok plugin marketplace add matt-degraffenreid/agent-skills
   ```

2. Install a collection:

   ```bash
   grok plugin install engineering-skills --trust
   ```

### Sync skills locally with Python

If you cloned this repository, use [`scripts/sync_skills.py`](./scripts/sync_skills.py) to copy or symlink skills into your local agent directories. The script defaults to dry-run mode; pass `--apply` to write changes.

1. Preview installation into `~/.agents/skills`:

   ```bash
   python3 -B scripts/sync_skills.py --target agents
   ```

2. Apply the installation for your target agent:

   ```bash
   python3 -B scripts/sync_skills.py --target claude --domain engineering --apply
   python3 -B scripts/sync_skills.py --target gemini --domain all --mode symlink --apply
   python3 -B scripts/sync_skills.py --target codex --apply
   python3 -B scripts/sync_skills.py --target cursor --apply
   ```

### Use another Agent Plugins client

Every folder in [`plugins/`](./plugins/) is a self-contained package in the open [Agent Plugins](https://agent-plugins.org/) format, and [`plugins/agent-skills/`](./plugins/agent-skills/README.md) bundles all 47 skills. Point your client at any collection directory.

## Role-based guides

Start with the skill set that matches your role:

- **Software engineers:** Follow the core delivery workflow across [`spec-driven-design`](./spec-driven-design/SKILL.md), [`sdd-execution-kickoff`](./sdd-execution-kickoff/SKILL.md), [`adversarial-spec-to-tdd`](./adversarial-spec-to-tdd/SKILL.md), and [`atomic-conventional-commits`](./atomic-conventional-commits/SKILL.md). Add architecture and verification gates from [`engineering-skills`](#engineering-skills-27-skills) as needed for testing, migrations, distributed state, resilience, observability, delivery pipelines, frontends, and performance.
- **Tech leads and reviewers:** Pair [`adversarial-diff-review`](./adversarial-diff-review/SKILL.md), [`adversarial-artifact-review`](./adversarial-artifact-review/SKILL.md), [`release-evidence-gate`](./release-evidence-gate/SKILL.md), and [`micro-lens-codebase-onboarding`](./micro-lens-codebase-onboarding/SKILL.md).
- **AI agent builders:** Use [`agent-authoring`](./agent-authoring/SKILL.md), [`coding-agent-harness-engineering`](./coding-agent-harness-engineering/SKILL.md), [`durable-agent-execution`](./durable-agent-execution/SKILL.md), [`agentic-security-boundaries`](./agentic-security-boundaries/SKILL.md), [`llm-dsl-and-structured-boundaries`](./llm-dsl-and-structured-boundaries/SKILL.md), [`orchestrator-working-memory-budget`](./orchestrator-working-memory-budget/SKILL.md), [`mosan-core`](./mosan-core/SKILL.md), and the [`autonomous-sdlc-skills`](./plugins/autonomous-sdlc-skills/README.md) station suite.
- **Product, UX, and documentation:** Use [`uxr-laws-of-ux`](./uxr-laws-of-ux/SKILL.md), [`competitive-and-tool-evaluation`](./competitive-and-tool-evaluation/SKILL.md), and [`developer-docs-style`](./developer-docs-style/SKILL.md).
- **Architecture research:** See the [Architecture triage record](./docs/architecture-triage.md) for the 43-tag index audit, candidate selection matrix, and architecture map behind the 23 deterministic exoskeleton skills.

## Skill catalog

Browse all 47 skills grouped by plugin collection.

### `engineering-skills` (27 skills)

The following table lists the 27 engineering skills and their bundled tooling:

| Skill | Purpose | Bundled tooling |
|---|---|---|
| [`spec-driven-design`](./spec-driven-design/SKILL.md) | 10-section pre-code SDD specs, Blind-Critic rubric, and wave/lane planning | [`check_sdd_spec.py`](./spec-driven-design/scripts/check_sdd_spec.py) |
| [`sdd-execution-kickoff`](./sdd-execution-kickoff/SKILL.md) | Converts signed-off SDDs into `KOF01`–`KOF13`-validated execution briefs | [`sdd_kickoff_tool.py`](./sdd-execution-kickoff/scripts/sdd_kickoff_tool.py) |
| [`spec-and-slice`](./spec-and-slice/SKILL.md) | Ambiguity triage, `CAP-n` traceability, archetypes, and disjoint DAG slicing | `references/` |
| [`adversarial-spec-to-tdd`](./adversarial-spec-to-tdd/SKILL.md) | Spec interrogation, 5-block design lock, Red-before-Green TDD, and Functional Core/Imperative Shell | `references/` |
| [`adversarial-diff-review`](./adversarial-diff-review/SKILL.md) | Read-only diff audit with four review lenses and P0/P1 severity triage | `lenses/` |
| [`adversarial-artifact-review`](./adversarial-artifact-review/SKILL.md) | Fact/Assumption/Opinion and anti-green-fake grading for PRs, docs, and tests | None |
| [`release-evidence-gate`](./release-evidence-gate/SKILL.md) | Whole-epic release readiness gate across behavioral probes and parity | `references/` |
| [`atomic-conventional-commits`](./atomic-conventional-commits/SKILL.md) | Single-purpose commit slicing and Conventional Commits v1.0.0 gate | [`check_atomic_commit.py`](./atomic-conventional-commits/scripts/check_atomic_commit.py) |
| [`micro-lens-codebase-onboarding`](./micro-lens-codebase-onboarding/SKILL.md) | Four-layer onboarding grounded in live symbol execution traces and invariant maps | None |
| [`contract-driven-verification`](./contract-driven-verification/SKILL.md) | Contract Tests, Consumer-Driven Contracts, Tolerant Reader, and anti-green-fake audits (`CDC01`–`CDC06`) | [`check_contracts.py`](./contract-driven-verification/scripts/check_contracts.py) |
| [`deterministic-simulation-testing`](./deterministic-simulation-testing/SKILL.md) | Single-threaded virtual-tick DST, seeded gray-failure injection, and flaky test eradication (`DST01`–`DST06`) | [`check_test_determinism.py`](./deterministic-simulation-testing/scripts/check_test_determinism.py) |
| [`evolutionary-api-migration`](./evolutionary-api-migration/SKILL.md) | Hexagonal SDK isolation, Branch by Abstraction, Parallel Change, and Strangler Fig parity (`EVO01`–`EVO06`) | [`check_migration_boundary.py`](./evolutionary-api-migration/scripts/check_migration_boundary.py) |
| [`tests-as-data-and-verification-shapes`](./tests-as-data-and-verification-shapes/SKILL.md) | Declarative `*.cases.json` test tables, anti-green-fake audits, balanced verification shapes, and Humble Object shells (`TAD01`–`TAD06`) | [`audit_test_architecture.py`](./tests-as-data-and-verification-shapes/scripts/audit_test_architecture.py) |
| [`legacy-characterization-and-seam-discovery`](./legacy-characterization-and-seam-discovery/SKILL.md) | Brownfield archaeology, Research-Review-Wrap workflows, SHA-256 golden masters, seams, and hermetic characterization tests (`LEG01`–`LEG06`) | [`check_legacy_seams.py`](./legacy-characterization-and-seam-discovery/scripts/check_legacy_seams.py) |
| [`data-contracts-and-agent-ready-data`](./data-contracts-and-agent-ready-data/SKILL.md) | Open Data Contract Standard (ODCS) contracts, semantic metadata, backward-compatible schema evolution, fitness functions, and notebook productization (`DAT01`–`DAT06`) | [`check_data_product.py`](./data-contracts-and-agent-ready-data/scripts/check_data_product.py) |
| [`feature-toggle-lifecycle`](./feature-toggle-lifecycle/SKILL.md) | Toggle governance, Keystone Interface, Dark Launching, Canary Release, Toggle Router seams, and dual-state verification (`FTG01`–`FTG06`) | [`check_feature_toggles.py`](./feature-toggle-lifecycle/scripts/check_feature_toggles.py) |
| [`domain-oriented-observability`](./domain-oriented-observability/SKILL.md) | Injectable Domain Probes, structured logging, PII redaction, bounded metric cardinality, and isolated synthetic canaries (`OBS01`–`OBS06`) | [`check_domain_observability.py`](./domain-oriented-observability/scripts/check_domain_observability.py) |
| [`event-driven-and-cqrs-boundaries`](./event-driven-and-cqrs-boundaries/SKILL.md) | Event Notification, Event-Carried State Transfer (ECST), Event Sourcing, CQRS contracts, immutable envelopes, pure projections, and bitemporal history (`EVT01`–`EVT06`) | [`check_event_architecture.py`](./event-driven-and-cqrs-boundaries/scripts/check_event_architecture.py) |
| [`distributed-coordination-patterns`](./distributed-coordination-patterns/SKILL.md) | Majority Quorum math, Generation Clock fencing tokens, bounded leases, logical clocks, Singular Update Queues, and High-Water Mark reads (`DCP01`–`DCP06`) | [`check_distributed_coordination.py`](./distributed-coordination-patterns/scripts/check_distributed_coordination.py) |
| [`resilient-integration-patterns`](./resilient-integration-patterns/SKILL.md) | Finite remote timeouts, visible failure handling, bounded retries, Circuit Breakers, Gateway encapsulation, bounded pools, and Application Databases (`RES01`–`RES06`) | [`check_resilience_boundaries.py`](./resilient-integration-patterns/scripts/check_resilience_boundaries.py) |
| [`evolutionary-database-design`](./evolutionary-database-design/SKILL.md) | Monotonic SQL migrations, Expand-Contract DDL safety, rollback parity, parameterized SQL boundaries, and versioned schemaless documents (`DBM01`–`DBM06`) | [`check_db_migrations.py`](./evolutionary-database-design/scripts/check_db_migrations.py) |
| [`bounded-context-and-domain-modeling`](./bounded-context-and-domain-modeling/SKILL.md) | Bounded Contexts, Context Maps, Anti-Corruption Layer facades, Aggregate Roots, immutable Value Objects, Encapsulated Collections, and Ubiquitous Language glossaries (`DDD01`–`DDD06`) | [`check_domain_boundaries.py`](./bounded-context-and-domain-modeling/scripts/check_domain_boundaries.py) |
| [`automated-codemods-and-safe-refactoring`](./automated-codemods-and-safe-refactoring/SKILL.md) | Class cohesion budgets, Flag Argument elimination, Data Clump extraction, Command-Query Separation (CQS), Notification validation, idempotent AST codemods, and Refactoring Boundaries (`REF01`–`REF06`) | [`check_refactoring_safety.py`](./automated-codemods-and-safe-refactoring/scripts/check_refactoring_safety.py) |
| [`architecture-decision-records-and-fitness`](./architecture-decision-records-and-fitness/SKILL.md) | Immutable ADRs, bidirectional superseding chains, Default/Trial/Retire technology radar, executable fitness functions, and Dependency Inversion boundaries (`ADR01`–`ADR06`) | [`check_adr_fitness.py`](./architecture-decision-records-and-fitness/scripts/check_adr_fitness.py) |
| [`continuous-delivery-and-reproducible-pipelines`](./continuous-delivery-and-reproducible-pipelines/SKILL.md) | Reproducible Builds, pinned images, actions, and dependencies, Immutable Servers, staged Deployment Pipelines, CD4ML provenance, Blue-Green rollback, and trunk integration (`CDP01`–`CDP06`) | [`check_delivery_pipeline.py`](./continuous-delivery-and-reproducible-pipelines/scripts/check_delivery_pipeline.py) |
| [`frontend-modular-architecture`](./frontend-modular-architecture/SKILL.md) | Presentation-Domain Separation, Segregated DOM, Headless Component extraction, parallel SPA data fetching, Design Tokens, and Micro Frontend isolation (`FMA01`–`FMA06`) | [`check_frontend_architecture.py`](./frontend-modular-architecture/scripts/check_frontend_architecture.py) |
| [`mechanical-sympathy-and-performance-invariants`](./mechanical-sympathy-and-performance-invariants/SKILL.md) | Mechanical Sympathy, LMAX Single-Writer concurrency, bounded backpressure queues, hot-loop allocation hygiene, tail-percentile benchmarks, and Threshold Tests (`PRF01`–`PRF06`) | [`check_performance_invariants.py`](./mechanical-sympathy-and-performance-invariants/scripts/check_performance_invariants.py) |

### `agent-architecture-skills` (7 skills)

The following table lists the seven agent architecture skills and their bundled tooling:

| Skill | Purpose | Bundled tooling |
|---|---|---|
| [`agent-authoring`](./agent-authoring/SKILL.md) | Tool versus skill versus sub-agent architecture and schema/prompt boundaries | `references/examples.md` |
| [`mosan-core`](./mosan-core/SKILL.md) | Cognitive memory, SiLA ledgers, OSGM graphs, and Gate 2 anti-green-fake critics | None |
| [`coding-agent-harness-engineering`](./coding-agent-harness-engineering/SKILL.md) | 2x2 Feedforward/Feedback by Computational/Inferential harnesses, layer fitness, and ambient affordances (`HRN01`–`HRN06`) | [`audit_harness.py`](./coding-agent-harness-engineering/scripts/audit_harness.py) |
| [`durable-agent-execution`](./durable-agent-execution/SKILL.md) | Crash-recoverable long-horizon workflows using Steps, append-only WAL, replay, idempotency, and Sagas (`DUR01`–`DUR06`) | [`check_durable_workflow.py`](./durable-agent-execution/scripts/check_durable_workflow.py) |
| [`agentic-security-boundaries`](./agentic-security-boundaries/SKILL.md) | Lethal Trifecta isolation, deterministic VibeSec gates, agile STRIDE threat modeling, parameterized SQL, and secret hygiene (`SEC01`–`SEC06`) | [`check_agent_security.py`](./agentic-security-boundaries/scripts/check_agent_security.py) |
| [`llm-dsl-and-structured-boundaries`](./llm-dsl-and-structured-boundaries/SKILL.md) | Narrow DSLs, strict function-calling JSON schemas, deterministic output validators, and SPDD version/eval pinning (`DSL01`–`DSL06`) | [`check_llm_boundaries.py`](./llm-dsl-and-structured-boundaries/scripts/check_llm_boundaries.py) |
| [`orchestrator-working-memory-budget`](./orchestrator-working-memory-budget/SKILL.md) | Disjoint POSIX write-scope isolation, worker turn/token/timeout budgets, bounded DAG fan-out, and compact handoff contracts (`ORC01`–`ORC06`) | [`check_orchestration_budget.py`](./orchestrator-working-memory-budget/scripts/check_orchestration_budget.py) |

### `autonomous-sdlc-skills` (10 skills)

The following table lists the 10 autonomous software delivery skills and their supporting files:

| Skill | Stage or role | Extras |
|---|---|---|
| [`pm-bot`](./pm-bot/SKILL.md) | Stage 1 PM intake triage, XY-problem elicitation, and nine-section PRD synthesis | `references/` |
| [`codebase-recon`](./codebase-recon/SKILL.md) | Stage 1.5 deterministic symbol, caller, monolith, and worktree reconnaissance | `references/` |
| [`architect-bot`](./architect-bot/SKILL.md) | Stage 2 decisive TDDs, two-way door reversibility, and port/environment parity | `references/` |
| [`po-sm-sharding`](./po-sm-sharding/SKILL.md) | Stage 2.5 atomic `tickets.toml` DAG sharding, prefactoring, and YAGNI trimming | `references/` |
| [`dev-station`](./dev-station/SKILL.md) | Stage 3 TDD implementation, Functional Core/Imperative Shell, and anti-vibe checks | `references/` |
| [`qa-station`](./qa-station/SKILL.md) | Stage 3 read-only QA audit, fuzzing, DAMP assertions, and `[P0|P1]` defect triage | None |
| [`factory-orchestrator`](./factory-orchestrator/SKILL.md) | Serialized tick loop, warm-rework caps, quota routing, and Priority-0 QA preemption | `references/` |
| [`spin-watchdog`](./spin-watchdog/SKILL.md) | Transcript spin-loop detection, risk-tiered cliff budgets, and two-strike resets | `references/` |
| [`ux-and-docs`](./ux-and-docs/SKILL.md) | Angular Material 3, accessibility contrast, safe DOM/iframe bridges, and two-page runbooks | `uxr-laws-of-ux.md` |
| [`factory-postmortem-audit`](./factory-postmortem-audit/SKILL.md) | Pipeline postmortem telemetry audit, bounce attribution, and layer routing | None |

### `product-and-craft-skills` (3 skills)

The following table lists the three product, UX, and documentation craft skills:

| Skill | Purpose | Bundled tooling |
|---|---|---|
| [`uxr-laws-of-ux`](./uxr-laws-of-ux/SKILL.md) | All 20 Laws of UX, eight Interface Implementation Requirements, Material 3, and accessibility audit | None |
| [`competitive-and-tool-evaluation`](./competitive-and-tool-evaluation/SKILL.md) | Build-versus-buy evaluation rubric (Core Thesis, Concrete Delta, and 75–80% Reuse Gravity) | None |
| [`developer-docs-style`](./developer-docs-style/SKILL.md) | Developer technical writing craft, inclusive word list, code/CLI/API style, and `--diff-only` gate | [`check_doc_style.py`](./developer-docs-style/scripts/check_doc_style.py) |

## Validate and sync the repository

After you edit any skill or manifest, regenerate the mirrors and run the full validation suite:

1. Regenerate IDE skill symlinks and plugin bundles:

   ```bash
   python3 -B scripts/sync_ide_skills.py
   ```

2. Run strict validation across manifests, frontmatter, links, leak rules, and all embedded script tests:

   ```bash
   python3 -B scripts/validate_skills.py --strict --run-scripts
   ```

3. Confirm that the command exits `0` and prints `Validation PASSED` with `errors=0 warnings=0`.

## Further reading

Use the following documents for release history, contribution rules, security reporting, and licensing:

- [Changelog](./CHANGELOG.md) for release notes and migration steps
- [Contributing guide](./CONTRIBUTING.md) for skill authoring rules and repository conventions
- [Security policy](./SECURITY.md) for vulnerability reporting
- [Apache-2.0 license](./LICENSE) for licensing terms
