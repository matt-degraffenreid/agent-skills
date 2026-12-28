# Agent Skills

Production-tested, portable AI coding agent skills, deterministic Python validation gates, and multi-stage autonomous SDLC rubrics. 47 skills across engineering, agent architecture, autonomous delivery, and product craft.

47 portable skills and 27 pure-stdlib Python CLI verification gates covering Spec-Driven Design, adversarial TDD and code review, evolutionary architecture, agent harness engineering, durable execution, autonomous SDLC pipelines, and product/documentation craft.

## Try it

- Draft a 10-section Spec-Driven Design specification and validate it before coding.
- Audit this pull request diff for P0/P1 defects, edge cases, and contract drift.
- Decompose my staged changes into atomic Conventional Commits and verify them.

## Install

```bash
npx skills add matt-degraffenreid/agent-skills --all --global
```

Other tools: [installation guide](https://github.com/matt-degraffenreid/agent-skills#installation).

## Skills

| Skill | Summary |
|---|---|
| [`adversarial-artifact-review`](./skills/adversarial-artifact-review/SKILL.md) | Portable, tool-agnostic rubric for adversarially reviewing code diffs, PRs, CLs, design documents, and test suites. Enforces Fact/Assumption/Opinion discipli... |
| [`adversarial-diff-review`](./skills/adversarial-diff-review/SKILL.md) | Model-agnostic, tool-agnostic read-only diff review rubric: capability traceability, test isolation calibrations, parallel review lenses, unseen behavioral h... |
| [`adversarial-spec-to-tdd`](./skills/adversarial-spec-to-tdd/SKILL.md) | Model-agnostic, tool-agnostic Spec-to-TDD execution rubric: spec interrogation, 5-block design lock, state-transition failure matrices, capability-traced Red... |
| [`agent-authoring`](./skills/agent-authoring/SKILL.md) | Decides whether a new or refactored AI agent capability belongs in a Tool, Skill, or Sub-Agent, and reviews agent architectures for schema strictness, tool-a... |
| [`agentic-security-boundaries`](./skills/agentic-security-boundaries/SKILL.md) | Designs and audits deterministic security boundaries for autonomous AI agents and web/API services using Lethal Trifecta isolation, deterministic VibeSec gat... |
| [`architect-bot`](./skills/architect-bot/SKILL.md) | Stage 2 System Architect skill for autonomous SDLC pipelines. Produces decisive Technical Design Documents (TDDs) with visual trade-off matrices, two-way doo... |
| [`architecture-decision-records-and-fitness`](./skills/architecture-decision-records-and-fitness/SKILL.md) | Portable architectural guidelines and deterministic gate for immutable Architecture Decision Records (ADRs), evolutionary architecture fitness functions, Def... |
| [`atomic-conventional-commits`](./skills/atomic-conventional-commits/SKILL.md) | Portable guidelines and read-only mechanical gate for decomposing changes into single-purpose atomic commits and formatting messages under Conventional Commi... |
| [`automated-codemods-and-safe-refactoring`](./skills/automated-codemods-and-safe-refactoring/SKILL.md) | Portable architectural guidelines and deterministic gate for safe behavior-preserving refactoring and automated AST codemods. Enforces class cohesion budgets... |
| [`bounded-context-and-domain-modeling`](./skills/bounded-context-and-domain-modeling/SKILL.md) | Portable architectural guidelines and deterministic gate for Domain-Driven Design strategic and tactical boundaries: Bounded Contexts, Context Maps, Anti-Cor... |
| [`codebase-recon`](./skills/codebase-recon/SKILL.md) | Stage 1.5 Codebase Researcher: Deterministic, read-only reconnaissance verifying live symbols, caller fan-out, >500 LOC monoliths, downstream state owners, a... |
| [`coding-agent-harness-engineering`](./skills/coding-agent-harness-engineering/SKILL.md) | Designs and audits deterministic outer harnesses for coding agents using Feedforward Guides vs. Feedback Sensors across Computational (CPU) and Inferential (... |
| [`competitive-and-tool-evaluation`](./skills/competitive-and-tool-evaluation/SKILL.md) | Portable synthesis rubric for evaluating research papers, open-source repositories, vendor tools, or architectural proposals against an existing baseline. St... |
| [`continuous-delivery-and-reproducible-pipelines`](./skills/continuous-delivery-and-reproducible-pipelines/SKILL.md) | Portable architectural guidelines and deterministic gate for Continuous Delivery, Reproducible Builds, Immutable Servers, staged Deployment Pipelines, Contin... |
| [`contract-driven-verification`](./skills/contract-driven-verification/SKILL.md) | Portable testing and integration guidelines plus a deterministic verifier for eradicating self-serving test mocks ("Green Fakes") using Contract Tests, Consu... |
| [`data-contracts-and-agent-ready-data`](./skills/data-contracts-and-agent-ready-data/SKILL.md) | Portable architectural guidelines and deterministic verifier for data contracts, agent-ready semantic metadata, backward-compatible schema evolution, data-pr... |
| [`deterministic-simulation-testing`](./skills/deterministic-simulation-testing/SKILL.md) | Portable architectural guide and AST determinism gate for Deterministic Simulation Testing (DST) and eliminating flaky tests. Isolates clocks, PRNGs, network... |
| [`dev-station`](./skills/dev-station/SKILL.md) | Stage 3 Full Stack Developer Station skill for autonomous SDLC pipelines. Enforces Red-Green-Refactor TDD, Functional Core / Imperative Shell separation, cog... |
| [`developer-docs-style`](./skills/developer-docs-style/SKILL.md) | Portable developer technical writing guidelines, editorial workflow, and read-only mechanical style gate grounded in public developer documentation standards... |
| [`distributed-coordination-patterns`](./skills/distributed-coordination-patterns/SKILL.md) | Portable architectural guidelines and deterministic gate for distributed coordination, consensus safety, and transactionless design. Enforces Majority Quorum... |
| [`domain-oriented-observability`](./skills/domain-oriented-observability/SKILL.md) | Portable architectural guidelines and deterministic verifier for domain-oriented observability, injectable Domain Probes, structured logging and PII hygiene,... |
| [`durable-agent-execution`](./skills/durable-agent-execution/SKILL.md) | Architects and verifies crash-recoverable, long-horizon agent workflows using Steps, append-only Write-Ahead Logs (WAL), deterministic replay, Idempotent Rec... |
| [`event-driven-and-cqrs-boundaries`](./skills/event-driven-and-cqrs-boundaries/SKILL.md) | Portable architectural guidelines and deterministic gate for event-driven pattern boundaries, CQRS command/query separation, pure Event Sourcing projections,... |
| [`evolutionary-api-migration`](./skills/evolutionary-api-migration/SKILL.md) | Portable architectural guidelines and deterministic boundary gate for outside-in API evolution and legacy displacement without big-bang rewrites. Covers Hexa... |
| [`evolutionary-database-design`](./skills/evolutionary-database-design/SKILL.md) | Portable architectural guidelines and deterministic gate for Evolutionary Database Design, zero-downtime Expand-Contract migrations, rollback parity, data-ri... |
| [`factory-orchestrator`](./skills/factory-orchestrator/SKILL.md) | Control-loop, dispatch, lifecycle, quota-routing, and postmortem distillation skill for an autonomous SDLC orchestrator. Enforces tick serialization, stale-r... |
| [`factory-postmortem-audit`](./skills/factory-postmortem-audit/SKILL.md) | Portable, tool-agnostic reasoning rubric for auditing autonomous software pipeline or assembly-line postmortem telemetry (JSON or Markdown summaries). Classi... |
| [`feature-toggle-lifecycle`](./skills/feature-toggle-lifecycle/SKILL.md) | Portable architectural guidelines and deterministic gate for feature toggle governance, progressive release patterns (Keystone Interface, Dark Launching, Can... |
| [`frontend-modular-architecture`](./skills/frontend-modular-architecture/SKILL.md) | Portable architectural guidelines and deterministic gate for modular frontend applications: Presentation-Domain Separation, Segregated DOM, Headless Componen... |
| [`legacy-characterization-and-seam-discovery`](./skills/legacy-characterization-and-seam-discovery/SKILL.md) | Portable architectural guidelines and deterministic gate for brownfield archaeology, characterization testing, golden-master verification, and seam discovery... |
| [`llm-dsl-and-structured-boundaries`](./skills/llm-dsl-and-structured-boundaries/SKILL.md) | Constrains probabilistic LLM inputs and outputs behind narrow domain-specific languages (DSLs), strict function-calling JSON schemas, deterministic output va... |
| [`mechanical-sympathy-and-performance-invariants`](./skills/mechanical-sympathy-and-performance-invariants/SKILL.md) | Portable architectural guidelines and deterministic gate for Mechanical Sympathy, LMAX Single-Writer and bounded-queue backpressure, hot-loop allocation hygi... |
| [`micro-lens-codebase-onboarding`](./skills/micro-lens-codebase-onboarding/SKILL.md) | Structured 4-layer onboarding methodology for mastering unfamiliar codebases deeply: Domain Model, Micro File/Symbol Execution Trace, Invariant & Trap Map, a... |
| [`mosan-core`](./skills/mosan-core/SKILL.md) | Shared zero-dependency cognitive memory, append-only SiLA ledgers, concurrency-safe relational OSGM + Edge-First Ghost Node seeding, scope-separated Adaptive... |
| [`orchestrator-working-memory-budget`](./skills/orchestrator-working-memory-budget/SKILL.md) | Architects and audits multi-agent orchestration topologies, write-scope isolation, worker execution budgets, bounded fan-out DAGs, and structured handoff con... |
| [`pm-bot`](./skills/pm-bot/SKILL.md) | Stage 1 PM Bot for autonomous SDLC pipelines: triages configured tracker intake tickets, posts XY-problem clarifying questions bounded by max_qa_rounds, and... |
| [`po-sm-sharding`](./skills/po-sm-sharding/SKILL.md) | Stage 2.5 Product Owner & Scrum Master sharding skill for autonomous SDLC pipelines. Shards TDDs into atomic, disjoint DAG slices in tickets.toml, separates... |
| [`qa-station`](./skills/qa-station/SKILL.md) | Stage 3 QA Test Architect & Adversarial Code Reviewer skill for autonomous SDLC pipelines. Audits diffs read-only for behavior-first testing, anti-change-det... |
| [`release-evidence-gate`](./skills/release-evidence-gate/SKILL.md) | Model-agnostic, tool-agnostic whole-epic release gate rubric: behavioral probes, NFR and cross-shard parity audits, end-to-end capability traceability, rewor... |
| [`resilient-integration-patterns`](./skills/resilient-integration-patterns/SKILL.md) | Portable architectural guidelines and deterministic gate for resilient remote integrations, circuit breakers, explicit timeouts, bounded retries, Gateway/Con... |
| [`sdd-execution-kickoff`](./skills/sdd-execution-kickoff/SKILL.md) | Translates signed-off Spec-Driven Design (SDD) specifications into compact, pointer-first, model-agnostic execution kickoff briefs ready for autonomous multi... |
| [`spec-and-slice`](./skills/spec-and-slice/SKILL.md) | Model-agnostic, tool-agnostic specification, architecture, test-design, and atomic ticket-slicing rubric: ambiguity triage, capability traceability (CAP-n),... |
| [`spec-driven-design`](./skills/spec-driven-design/SKILL.md) | Generalized methodology and read-only mechanical validator for authoring, validating, and organizing Spec-Driven Design (SDD) specifications before writing c... |
| [`spin-watchdog`](./skills/spin-watchdog/SKILL.md) | Runtime watchdog and execution-budget discipline for autonomous coding runs: transcript spin-loop detection with tool-error grace windows, risk-tiered tool-c... |
| [`tests-as-data-and-verification-shapes`](./skills/tests-as-data-and-verification-shapes/SKILL.md) | Portable verification-architecture guide and deterministic AST/data-table gate for replacing fragile AI-generated test suites with declarative test tables ("... |
| [`ux-and-docs`](./skills/ux-and-docs/SKILL.md) | Conditional UX, Accessibility (a11y), Angular Material 3 (M3), CLI ergonomics, and Docs-as-Code skill for frontend, contract, and documentation shards. Enfor... |
| [`uxr-laws-of-ux`](./skills/uxr-laws-of-ux/SKILL.md) | Portable UX Research (UXR) and Laws of UX design and audit guidelines. Covers all 20 Laws of UX (Hick's Law, Fitts's Law, Jakob's Law, Doherty Threshold, Tes... |

## Support and License

Questions and issues: [GitHub Issues](https://github.com/matt-degraffenreid/agent-skills/issues). Licensed under Apache-2.0.
