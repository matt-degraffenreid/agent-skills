---
name: orchestrator-working-memory-budget
description: >-
  Architects and audits multi-agent orchestration topologies, write-scope
  isolation, worker execution budgets, bounded fan-out DAGs, and structured
  handoff contracts to protect the orchestrator's working memory. Use when
  designing parent/subagent workflows, partitioning parallel coding lanes,
  preventing transcript-polling context bloat, or gating orchestration
  manifests and Python orchestrator loops. Do not use for single-agent prompt
  formatting, durable WAL crash replay, or API schema migrations.
---

# Orchestrator Working-Memory Budget & Topology

Treat the **orchestrator's working memory**—not wall-clock speed—as the scarcest resource in multi-agent engineering. Every token imported into the parent thread competes for attention. Subagents exist primarily to keep exploratory reasoning, tool noise, and raw execution traces *out* of the orchestrator's context window.

Read [references/orchestrator-tax-and-context-budgets.md](references/orchestrator-tax-and-context-budgets.md) for canonical `orchestration.json` schemas, before/after refactors, working-memory economics, and sub-agent templates. Run [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) to verify manifests and orchestrator code deterministically.

## 1. Core Principles: Cognitive Locality Over Naive Parallelism

| Orchestrator Tax Source | Failure Mode | Deterministic Guardrail |
|---|---|---|
| Raw status polling (`ORC04`) | Pulling full JSONL transcripts floods parent context with tens of thousands of noise tokens | Return compact structured handoffs or artifact pointers (`ORC05`) |
| Overlapping concurrent writes (`ORC01`) | Parallel workers clobber shared files or run repo-wide `git stash`/`reset` under sibling writers | Enforce disjoint POSIX `write_scopes`, wave/DAG serialization, and `repo_wide_git_ops: false` |
| Unbounded delegation (`ORC02`, `ORC03`) | Missing turn/token/timeout caps, cyclic dependencies, or unguarded recursion exhaust budgets | Require positive worker budgets, acyclic DAG waves, `max_parallel_workers`, and depth guards |
| Inline bulk ingestion (`ORC06`) | Orchestrator reads entire repositories into its own prompt instead of scoping subtasks | Offload bulk traversal to scoped workers or deterministic CLI indexers |

- **Design for cognitive locality, not maximum worker count:** Splitting tightly coupled edits in the same subsystem across sibling subagents multiplies duplicated orientation cost without protecting parent attention. Assign each subagent a cohesive, self-contained slice with its own context window.
- **Anchor shared mental models upfront:** Pair knowledge priming, context anchoring, and explicit review/reflection gates with deterministic harnesses so delegated workers do not trigger repetitive "frustration loops" or claim success despite red checks.
- **Turn incidents into standing rules—not governance bloat:** Encode repeated delegation mistakes (unsafe concurrent git ops, raw transcript dumps, missing handoff caps) into executable checks rather than sprawling prose prompts.

## 2. Agency Boundaries & Scoped Sub-Agent Persona

Follow strict Tool / Skill / Sub-Agent separation across an autonomous multi-station agentic developer loop:

- **Tools ("Doers"):** Stateless deterministic checks live in [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) and return structured, self-correcting diagnostics.
- **Skills ("Guidelines"):** Portable topology, context-routing, and delegation heuristics live here and in [references/orchestrator-tax-and-context-budgets.md](references/orchestrator-tax-and-context-budgets.md).
- **Sub-Agent ("Specialist"):** Restrict periodic topology reviews to a strictly **read-only Orchestration Topology & Context Auditor** persona equipped only with manifest/DAG inspection tools. It analyzes `orchestration.json`, write-scope overlap graphs, and handoff contracts to flag working-memory leaks, and holds zero worker-spawning or code-write tools.

## 3. Verification & Rule-to-Enforcement Ledger

Run the read-only deterministic gate on full repositories or brownfield diffs:

```bash
python3 -B scripts/check_orchestration_budget.py --repo . --strict --json
python3 -B scripts/check_orchestration_budget.py --repo . --diff-only --strict
```

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `ORC01` Concurrent workers have disjoint POSIX `write_scopes` & `repo_wide_git_ops: false` | `W2-Parity` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| `ORC02` Positive worker/dispatch budgets (`max_turns`, `max_tokens`, `timeout_seconds`) | `W3-MonolithLifecycle` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| `ORC03` Acyclic DAG waves, `peak_concurrency <= max_parallel_workers`, bounded loops & recursion depth | `W3-MonolithLifecycle` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| `ORC04` Ban raw transcript/stdout polling or uncompacted dumps into orchestrator state | `W5-AgentHarness` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| `ORC05` Explicit `handoff_schema`/`handoff_artifact` & positive summary size cap per worker | `W1-Contract` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| `ORC06` No inline bulk `os.walk`/`Path.glob`/`rglob`/`listdir` content ingestion in orchestrators | `W5-AgentHarness` | [scripts/check_orchestration_budget.py](scripts/check_orchestration_budget.py) | YES |
| Cognitive locality vs. over-fragmented orientation tax across coupled subsystems | `W5-AgentHarness` | Prose (Section 1) | — |
| Context priming, reflection sufficiency gates & governance proportionality | `W5-AgentHarness` | Prose (Section 1) | — |
