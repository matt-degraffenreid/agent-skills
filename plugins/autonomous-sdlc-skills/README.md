# Autonomous SDLC Skills

10 end-to-end autonomous SDLC pipeline skills covering PM intake and PRD synthesis, codebase reconnaissance, system architecture, DAG ticket sharding, Dev and QA stations, factory orchestration, spin watchdogs, UX and docs parity, and postmortem audits.

## Try it

- Run Stage 1 intake triage on this request and synthesize a decisive PRD.
- Shard this technical design document into an atomic, disjoint tickets.toml DAG.
- Audit the pipeline postmortem telemetry and route recurring bounces to the right layer.

## Install

In Claude Code:

```text
/plugin install autonomous-sdlc-skills@agent-skills
```

Other tools: [installation guide](https://github.com/matt-degraffenreid/agent-skills#installation).

## Skills

| Skill | Summary |
|---|---|
| [`architect-bot`](./skills/architect-bot/SKILL.md) | Stage 2 System Architect skill for autonomous SDLC pipelines. Produces decisive Technical Design Documents (TDDs) with visual trade-off matrices, two-way doo... |
| [`codebase-recon`](./skills/codebase-recon/SKILL.md) | Stage 1.5 Codebase Researcher: Deterministic, read-only reconnaissance verifying live symbols, caller fan-out, >500 LOC monoliths, downstream state owners, a... |
| [`dev-station`](./skills/dev-station/SKILL.md) | Stage 3 Full Stack Developer Station skill for autonomous SDLC pipelines. Enforces Red-Green-Refactor TDD, Functional Core / Imperative Shell separation, cog... |
| [`factory-orchestrator`](./skills/factory-orchestrator/SKILL.md) | Control-loop, dispatch, lifecycle, quota-routing, and postmortem distillation skill for an autonomous SDLC orchestrator. Enforces tick serialization, stale-r... |
| [`factory-postmortem-audit`](./skills/factory-postmortem-audit/SKILL.md) | Portable, tool-agnostic reasoning rubric for auditing autonomous software pipeline or assembly-line postmortem telemetry (JSON or Markdown summaries). Classi... |
| [`pm-bot`](./skills/pm-bot/SKILL.md) | Stage 1 PM Bot for autonomous SDLC pipelines: triages configured tracker intake tickets, posts XY-problem clarifying questions bounded by max_qa_rounds, and... |
| [`po-sm-sharding`](./skills/po-sm-sharding/SKILL.md) | Stage 2.5 Product Owner & Scrum Master sharding skill for autonomous SDLC pipelines. Shards TDDs into atomic, disjoint DAG slices in tickets.toml, separates... |
| [`qa-station`](./skills/qa-station/SKILL.md) | Stage 3 QA Test Architect & Adversarial Code Reviewer skill for autonomous SDLC pipelines. Audits diffs read-only for behavior-first testing, anti-change-det... |
| [`spin-watchdog`](./skills/spin-watchdog/SKILL.md) | Runtime watchdog and execution-budget discipline for autonomous coding runs: transcript spin-loop detection with tool-error grace windows, risk-tiered tool-c... |
| [`ux-and-docs`](./skills/ux-and-docs/SKILL.md) | Conditional UX, Accessibility (a11y), Angular Material 3 (M3), CLI ergonomics, and Docs-as-Code skill for frontend, contract, and documentation shards. Enfor... |

## Support and License

Questions and issues: [GitHub Issues](https://github.com/matt-degraffenreid/agent-skills/issues). Licensed under Apache-2.0.
