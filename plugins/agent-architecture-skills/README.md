# Agent Architecture Skills

7 agent design skills covering Tools vs. Skills vs. Sub-Agents boundary architecture, persistent cognitive memory and ledger patterns, coding agent harness engineering, durable WAL/replay agent execution, agentic security boundaries, LLM DSL and structured boundaries, and orchestrator working-memory budgets.

## Try it

- Decide whether this capability belongs in a tool, a skill, or a sub-agent.
- Audit this repository's coding agent harness for feedforward guides and sensors.
- Review our multi-agent workflow for WAL replay safety and working-memory budgets.

## Install

In Claude Code:

```text
/plugin install agent-architecture-skills@agent-skills
```

Other tools: [installation guide](https://github.com/matt-degraffenreid/agent-skills#installation).

## Skills

| Skill | Summary |
|---|---|
| [`agent-authoring`](./skills/agent-authoring/SKILL.md) | Decides whether a new or refactored AI agent capability belongs in a Tool, Skill, or Sub-Agent, and reviews agent architectures for schema strictness, tool-a... |
| [`agentic-security-boundaries`](./skills/agentic-security-boundaries/SKILL.md) | Designs and audits deterministic security boundaries for autonomous AI agents and web/API services using Lethal Trifecta isolation, deterministic VibeSec gat... |
| [`coding-agent-harness-engineering`](./skills/coding-agent-harness-engineering/SKILL.md) | Designs and audits deterministic outer harnesses for coding agents using Feedforward Guides vs. Feedback Sensors across Computational (CPU) and Inferential (... |
| [`durable-agent-execution`](./skills/durable-agent-execution/SKILL.md) | Architects and verifies crash-recoverable, long-horizon agent workflows using Steps, append-only Write-Ahead Logs (WAL), deterministic replay, Idempotent Rec... |
| [`llm-dsl-and-structured-boundaries`](./skills/llm-dsl-and-structured-boundaries/SKILL.md) | Constrains probabilistic LLM inputs and outputs behind narrow domain-specific languages (DSLs), strict function-calling JSON schemas, deterministic output va... |
| [`mosan-core`](./skills/mosan-core/SKILL.md) | Shared zero-dependency cognitive memory, append-only SiLA ledgers, concurrency-safe relational OSGM + Edge-First Ghost Node seeding, scope-separated Adaptive... |
| [`orchestrator-working-memory-budget`](./skills/orchestrator-working-memory-budget/SKILL.md) | Architects and audits multi-agent orchestration topologies, write-scope isolation, worker execution budgets, bounded fan-out DAGs, and structured handoff con... |

## Support and License

Questions and issues: [GitHub Issues](https://github.com/matt-degraffenreid/agent-skills/issues). Licensed under Apache-2.0.
