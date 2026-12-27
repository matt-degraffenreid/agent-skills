# Agent Architecture Skills

7 architectural design skills for deciding between Tools, Skills, and Sub-Agents, integrating persistent cognitive memory and anti-fake-green critics, engineering deterministic coding agent harnesses, building crash-recoverable durable execution workflows, enforcing agentic security boundaries, constraining LLMs behind narrow DSLs and strict schemas, and protecting orchestrator working-memory budgets.

## Install

```bash
# Claude Code marketplace
/plugin install agent-architecture-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain agent-architecture --apply
```

## Included Skills

- [`agent-authoring`](./skills/agent-authoring/SKILL.md) — Decision matrix and review rubric for Tools vs. Skills vs. Sub-Agents (`references/examples.md`)
- [`mosan-core`](./skills/mosan-core/SKILL.md) — Zero-dependency cognitive memory, append-only SiLA ledgers, OSGM graphs, and Gate 2 anti-fake-green critics
- [`coding-agent-harness-engineering`](./skills/coding-agent-harness-engineering/SKILL.md) — 2x2 Feedforward/Feedback x Computational/Inferential harnesses, architectural dependency fitness, and [`audit_harness.py`](./skills/coding-agent-harness-engineering/scripts/audit_harness.py) (`HRN01`–`HRN06`)
- [`durable-agent-execution`](./skills/durable-agent-execution/SKILL.md) — Crash-recoverable long-horizon workflows using Steps, append-only WAL, deterministic replay, idempotency, Sagas, and [`check_durable_workflow.py`](./skills/durable-agent-execution/scripts/check_durable_workflow.py) (`DUR01`–`DUR06`)
- [`agentic-security-boundaries`](./skills/agentic-security-boundaries/SKILL.md) — Lethal Trifecta isolation, deterministic VibeSec gates over prompts, agile STRIDE dataflow threat modeling, parameterized SQL, session secret hygiene, and [`check_agent_security.py`](./skills/agentic-security-boundaries/scripts/check_agent_security.py) (`SEC01`–`SEC06`)
- [`llm-dsl-and-structured-boundaries`](./skills/llm-dsl-and-structured-boundaries/SKILL.md) — Narrow domain-specific languages (DSLs), strict function-calling JSON schemas, deterministic output validators, Structured-Prompt-Driven Development (SPDD) eval pinning, and [`check_llm_boundaries.py`](./skills/llm-dsl-and-structured-boundaries/scripts/check_llm_boundaries.py) (`DSL01`–`DSL06`)
- [`orchestrator-working-memory-budget`](./skills/orchestrator-working-memory-budget/SKILL.md) — Multi-agent orchestration topology, disjoint POSIX write-scope isolation, worker turn/token/timeout budgets, bounded DAG fan-out, compact handoff contracts, and [`check_orchestration_budget.py`](./skills/orchestrator-working-memory-budget/scripts/check_orchestration_budget.py) (`ORC01`–`ORC06`)
