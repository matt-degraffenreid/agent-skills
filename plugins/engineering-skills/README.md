# Engineering & SDD Skills

27 core engineering skills covering Spec-Driven Design (SDD), execution kickoff, adversarial TDD/diff/artifact review, release gating, atomic Conventional Commits, codebase onboarding, contract verification, deterministic simulation, evolutionary API and DB migrations, legacy characterization, data contracts, feature toggles, observability, event-driven/CQRS, distributed coordination, resilience, DDD, safe refactoring, ADRs, continuous delivery, modular frontends, and mechanical sympathy.

## Try it

- Interrogate this feature spec and build a Red-before-Green TDD implementation plan.
- Audit this legacy module for seams and write hermetic characterization tests.
- Check our database migrations for Expand-Contract DDL safety and rollback parity.

## Install

In Claude Code:

```text
/plugin install engineering-skills@agent-skills
```

Other tools: [installation guide](https://github.com/matt-degraffenreid/agent-skills#installation).

## Skills

| Skill | Summary |
|---|---|
| [`adversarial-artifact-review`](./skills/adversarial-artifact-review/SKILL.md) | Portable, tool-agnostic rubric for adversarially reviewing code diffs, PRs, CLs, design documents, and test suites. Enforces Fact/Assumption/Opinion discipli... |
| [`adversarial-diff-review`](./skills/adversarial-diff-review/SKILL.md) | Model-agnostic, tool-agnostic read-only diff review rubric: capability traceability, test isolation calibrations, parallel review lenses, unseen behavioral h... |
| [`adversarial-spec-to-tdd`](./skills/adversarial-spec-to-tdd/SKILL.md) | Model-agnostic, tool-agnostic Spec-to-TDD execution rubric: spec interrogation, 5-block design lock, state-transition failure matrices, capability-traced Red... |
| [`architecture-decision-records-and-fitness`](./skills/architecture-decision-records-and-fitness/SKILL.md) | Portable architectural guidelines and deterministic gate for immutable Architecture Decision Records (ADRs), evolutionary architecture fitness functions, Def... |
| [`atomic-conventional-commits`](./skills/atomic-conventional-commits/SKILL.md) | Portable guidelines and read-only mechanical gate for decomposing changes into single-purpose atomic commits and formatting messages under Conventional Commi... |
| [`automated-codemods-and-safe-refactoring`](./skills/automated-codemods-and-safe-refactoring/SKILL.md) | Portable architectural guidelines and deterministic gate for safe behavior-preserving refactoring and automated AST codemods. Enforces class cohesion budgets... |
| [`bounded-context-and-domain-modeling`](./skills/bounded-context-and-domain-modeling/SKILL.md) | Portable architectural guidelines and deterministic gate for Domain-Driven Design strategic and tactical boundaries: Bounded Contexts, Context Maps, Anti-Cor... |
| [`continuous-delivery-and-reproducible-pipelines`](./skills/continuous-delivery-and-reproducible-pipelines/SKILL.md) | Portable architectural guidelines and deterministic gate for Continuous Delivery, Reproducible Builds, Immutable Servers, staged Deployment Pipelines, Contin... |
| [`contract-driven-verification`](./skills/contract-driven-verification/SKILL.md) | Portable testing and integration guidelines plus a deterministic verifier for eradicating self-serving test mocks ("Green Fakes") using Contract Tests, Consu... |
| [`data-contracts-and-agent-ready-data`](./skills/data-contracts-and-agent-ready-data/SKILL.md) | Portable architectural guidelines and deterministic verifier for data contracts, agent-ready semantic metadata, backward-compatible schema evolution, data-pr... |
| [`deterministic-simulation-testing`](./skills/deterministic-simulation-testing/SKILL.md) | Portable architectural guide and AST determinism gate for Deterministic Simulation Testing (DST) and eliminating flaky tests. Isolates clocks, PRNGs, network... |
| [`distributed-coordination-patterns`](./skills/distributed-coordination-patterns/SKILL.md) | Portable architectural guidelines and deterministic gate for distributed coordination, consensus safety, and transactionless design. Enforces Majority Quorum... |
| [`domain-oriented-observability`](./skills/domain-oriented-observability/SKILL.md) | Portable architectural guidelines and deterministic verifier for domain-oriented observability, injectable Domain Probes, structured logging and PII hygiene,... |
| [`event-driven-and-cqrs-boundaries`](./skills/event-driven-and-cqrs-boundaries/SKILL.md) | Portable architectural guidelines and deterministic gate for event-driven pattern boundaries, CQRS command/query separation, pure Event Sourcing projections,... |
| [`evolutionary-api-migration`](./skills/evolutionary-api-migration/SKILL.md) | Portable architectural guidelines and deterministic boundary gate for outside-in API evolution and legacy displacement without big-bang rewrites. Covers Hexa... |
| [`evolutionary-database-design`](./skills/evolutionary-database-design/SKILL.md) | Portable architectural guidelines and deterministic gate for Evolutionary Database Design, zero-downtime Expand-Contract migrations, rollback parity, data-ri... |
| [`feature-toggle-lifecycle`](./skills/feature-toggle-lifecycle/SKILL.md) | Portable architectural guidelines and deterministic gate for feature toggle governance, progressive release patterns (Keystone Interface, Dark Launching, Can... |
| [`frontend-modular-architecture`](./skills/frontend-modular-architecture/SKILL.md) | Portable architectural guidelines and deterministic gate for modular frontend applications: Presentation-Domain Separation, Segregated DOM, Headless Componen... |
| [`legacy-characterization-and-seam-discovery`](./skills/legacy-characterization-and-seam-discovery/SKILL.md) | Portable architectural guidelines and deterministic gate for brownfield archaeology, characterization testing, golden-master verification, and seam discovery... |
| [`mechanical-sympathy-and-performance-invariants`](./skills/mechanical-sympathy-and-performance-invariants/SKILL.md) | Portable architectural guidelines and deterministic gate for Mechanical Sympathy, LMAX Single-Writer and bounded-queue backpressure, hot-loop allocation hygi... |
| [`micro-lens-codebase-onboarding`](./skills/micro-lens-codebase-onboarding/SKILL.md) | Structured 4-layer onboarding methodology for mastering unfamiliar codebases deeply: Domain Model, Micro File/Symbol Execution Trace, Invariant & Trap Map, a... |
| [`release-evidence-gate`](./skills/release-evidence-gate/SKILL.md) | Model-agnostic, tool-agnostic whole-epic release gate rubric: behavioral probes, NFR and cross-shard parity audits, end-to-end capability traceability, rewor... |
| [`resilient-integration-patterns`](./skills/resilient-integration-patterns/SKILL.md) | Portable architectural guidelines and deterministic gate for resilient remote integrations, circuit breakers, explicit timeouts, bounded retries, Gateway/Con... |
| [`sdd-execution-kickoff`](./skills/sdd-execution-kickoff/SKILL.md) | Translates signed-off Spec-Driven Design (SDD) specifications into compact, pointer-first, model-agnostic execution kickoff briefs ready for autonomous multi... |
| [`spec-and-slice`](./skills/spec-and-slice/SKILL.md) | Model-agnostic, tool-agnostic specification, architecture, test-design, and atomic ticket-slicing rubric: ambiguity triage, capability traceability (CAP-n),... |
| [`spec-driven-design`](./skills/spec-driven-design/SKILL.md) | Generalized methodology and read-only mechanical validator for authoring, validating, and organizing Spec-Driven Design (SDD) specifications before writing c... |
| [`tests-as-data-and-verification-shapes`](./skills/tests-as-data-and-verification-shapes/SKILL.md) | Portable verification-architecture guide and deterministic AST/data-table gate for replacing fragile AI-generated test suites with declarative test tables ("... |

## Support and License

Questions and issues: [GitHub Issues](https://github.com/matt-degraffenreid/agent-skills/issues). Licensed under Apache-2.0.
