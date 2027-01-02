# Batch Manifest: `06-multi-agent-p2`

- **Batch Name:** `06-multi-agent-p2`
- **Category:** `multi-agent` — Multi-agent and orchestration (Part 2 of 2)
- **Category Scope:** Harnesses and patterns for multi-agent coordination and handoffs.
- **Project Count:** 14
- **Stars Range:** 5,495 – 122 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 116 | **Orkas** | [`Orkas-AI/Orkas`](https://github.com/Orkas-AI/Orkas) | complex | open-source | TypeScript/JavaScript | 5,495 | `memory`, `multi-agent`, `typescript` |
| 2 | 117 | **AG2** | [`ag2ai/ag2`](https://github.com/ag2ai/ag2) | complex | unknown | Python | 5,153 | `multi-agent`, `python` |
| 3 | 118 | **HarnessRouter** | [`HarnessRouter/harnessrouter`](https://github.com/HarnessRouter/harnessrouter) | complex | open-source | Python | 4,836 | `memory`, `sandbox`, `python` |
| 4 | 119 | **Agent Teams AI** | [`777genius/agent-teams-ai`](https://github.com/777genius/agent-teams-ai) | complex | open-source | TypeScript/JavaScript | 2,711 | `multi-agent`, `ide`, `typescript` |
| 5 | 120 | **zeroshot** | [`the-open-engine/zeroshot`](https://github.com/the-open-engine/zeroshot) | slightly complex | unknown | unspecified | 2,473 | `workflow`, `cli` |
| 6 | 121 | **Desplega Agent Swarm** | [`desplega-ai/agent-swarm`](https://github.com/desplega-ai/agent-swarm) | complex | open-source | TypeScript/JavaScript | 1,282 | `mcp`, `memory`, `multi-agent`, `sandbox`, `typescript` |
| 7 | 122 | **CUGA** | [`cuga-project/cuga-agent`](https://github.com/cuga-project/cuga-agent) | mostly simple | open-source | Python | 1,222 | `mcp`, `multi-agent`, `sandbox`, `python` |
| 8 | 123 | **fractal** | [`plasma-ai/fractal`](https://github.com/plasma-ai/fractal) | slightly complex | open-source | Python | 808 | `python` |
| 9 | 124 | **Claudexor** | [`razzant/claudexor`](https://github.com/razzant/claudexor) | slightly complex | open-source | TypeScript/JavaScript | 552 | `multi-agent`, `sandbox`, `ide`, `typescript` |
| 10 | 125 | **Microsoft Agent Framework** | [`microsoft/agent-framework`](https://github.com/microsoft/agent-framework) | slightly complex | open-source | Python | 518 | `multi-agent`, `workflow`, `python` |
| 11 | 126 | **AgentRL** | [`THUDM/AgentRL`](https://github.com/THUDM/AgentRL) | complex | open-source | Python | 371 | `training`, `python` |
| 12 | 127 | **GraphCode** | [`scgopi/GraphCode`](https://github.com/scgopi/GraphCode) | slightly complex | restricted (FSL-1.1-MIT) | unspecified | 171 | `memory`, `workflow`, `cli` |
| 13 | 128 | **Hub** | [`icons8/hub`](https://github.com/icons8/hub) | slightly complex | open-source | Python | 122 | `memory`, `browser`, `python` |
| 14 | 129 | **Agent Barn** | [`aai-labs/agent-barn`](https://github.com/aai-labs/agent-barn) | complex | open-source | Python | 122 | `python` |

## Project Details

### 1. Orkas (`Orkas-AI/Orkas`)
- **Repo URL:** https://github.com/Orkas-AI/Orkas
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (desktop multi-agent team, product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 5,495
- **Tags:** `memory`, `multi-agent`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Project README](https://github.com/Orkas-AI/Orkas#readme)
- **Description:** Local-first desktop AI team. The **harness** is a Commander agent that turns one chat goal into a plan and runs specialist agents in parallel or in sequence, with tool approvals, session checkpoints, tool-round budgets and idle watchdogs for stalled runs, durable per-agent memory, and support for built-in or external agent runtimes.

### 2. AG2 (`ag2ai/ag2`)
- **Repo URL:** https://github.com/ag2ai/ag2
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (conversable multi-agent, AgentOS — product suite)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 5,153
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/ag2ai/ag2#readme)
- **Description:** AG2 (formerly AutoGen): the community-governed continuation of the original AutoGen project after Microsoft's fork diverged—conversable multi-agent groups, code execution, and human-in-the-loop under an open-source AgentOS banner. Graduated off the radar this cycle.

### 3. HarnessRouter (`HarnessRouter/harnessrouter`)
- **Repo URL:** https://github.com/HarnessRouter/harnessrouter
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (sandbox-per-run router across harnesses, product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 4,836
- **Tags:** `memory`, `sandbox`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Same-task benchmark](https://harnessrouter.ai/benchmarks)
- **Description:** Self-hostable Community Edition of a unified interface for complete agent harnesses. The **harness** contribution is the layer around them: each task runs a full harness (Codex, Claude Code, Hermes, Pi, DeepSeek Harness, and others) in its own on-demand sandbox, the harness is a request parameter behind an OpenAI Responses-compatible API (the open Unified Harness Protocol), and the layer handles sessions, streaming, files, and traces.

### 4. Agent Teams AI (`777genius/agent-teams-ai`)
- **Repo URL:** https://github.com/777genius/agent-teams-ai
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (desktop multi-agent orchestration, product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 2,711
- **Tags:** `multi-agent`, `ide`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Product tour](https://agentteams.live/)
- **Description:** Desktop app that runs a team of coding agents (Claude Code, Codex, OpenCode, Cursor, Copilot, and others) on a kanban board: agents take tasks, message each other, and review each other's work before it is accepted. The **harness** contribution is the team-coordination layer over existing agent CLIs, with per-action approval or full autonomy; the kanban board is the shell.

### 5. zeroshot (`the-open-engine/zeroshot`)
- **Repo URL:** https://github.com/the-open-engine/zeroshot
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (validated agent graph, bounded review loops)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 2,473
- **Tags:** `workflow`, `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/the-open-engine/zeroshot#readme)
- **Description:** Graph engine around existing coding agents (Claude Code, Codex, Copilot CLI, Pi): you declare writer, reviewer, and test steps with bounded loops, and the engine validates the graph before any agent starts. The **harness** contribution is that the engine, not the agent, decides what happens after a review, and failed work is routed back for repair; each agent CLI still owns its loop.

### 6. Desplega Agent Swarm (`desplega-ai/agent-swarm`)
- **Repo URL:** https://github.com/desplega-ai/agent-swarm
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (task queue, isolated workers, shared memory)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 1,282
- **Tags:** `mcp`, `memory`, `multi-agent`, `sandbox`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/desplega-ai/agent-swarm#readme)
- **Description:** Self-hosted multi-agent orchestration service: a lead agent delegates queued tasks to Claude Code, Codex, and other workers in isolated containers. The **harness** contribution is the lead-to-worker hierarchy, the task queue, shared memory, and review gates, with MCP tools and Slack and GitHub integrations; the workers own their inner loops.

### 7. CUGA (`cuga-project/cuga-agent`)
- **Repo URL:** https://github.com/cuga-project/cuga-agent
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (bring tools and policies; the harness runs the loop)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,222
- **Tags:** `mcp`, `multi-agent`, `sandbox`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Example apps](https://github.com/cuga-project/cuga-apps)
- **Description:** Open-source enterprise agent **harness**: a code-act loop in which the model writes Python that calls MCP, OpenAPI, and LangChain tools as functions inside a restricted sandbox, with results kept as variables, pre-execution verification, reflection, and tool shortlisting; CugaSupervisor coordinates multi-agent teams locally or over A2A, and runtime-enforced policies (intent guards, tool approvals, ToolGuard checks) gate what agents may do. Previously ranked #1 on the AppWorld and WebArena leaderboards; runs on open-weight or hosted models, including air-gapped deployments. Maintained by IBM and open to community contributions.

### 8. fractal (`plasma-ai/fractal`)
- **Repo URL:** https://github.com/plasma-ai/fractal
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (recursive loop tree, worktrees, SQLite state)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 808
- **Tags:** `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Getting started](https://docs.plasma.ai/fractal/guide/getting-started.html)
- **Description:** Hierarchical coding-agent **harness**: each autonomous loop works in its own git worktree and can delegate separable subtasks to child loops, so the execution tree grows recursively, with five coding-agent CLIs wired into per-node loops, shared SQLite run state, operator controls, and depth, cost, and time limits.

### 9. Claudexor (`razzant/claudexor`)
- **Repo URL:** https://github.com/razzant/claudexor
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-harness control plane, best-of-N, apply gates)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 552
- **Tags:** `multi-agent`, `sandbox`, `ide`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Quickstart](https://github.com/razzant/claudexor#quickstart)
- **Description:** Local-first control plane that routes one coding thread across Claude Code, Codex, Cursor, and OpenCode. The **harness** contribution is the layer around those agents: quota-aware rotation across isolated subscription profiles, bounded context handoffs between agents and accounts, best-of-N races, cross-family review, and typed apply gates.

### 10. Microsoft Agent Framework (`microsoft/agent-framework`)
- **Repo URL:** https://github.com/microsoft/agent-framework
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (Python/.NET SDK, graph workflows)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 518
- **Tags:** `multi-agent`, `workflow`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Python samples](https://github.com/microsoft/agent-framework/tree/main/python/samples)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Microsoft's convergence of AutoGen and Semantic Kernel: build, orchestrate, and deploy agents and multi-agent workflows in Python and .NET, with graph-based workflows and checkpointing — the designated successor harness for both lines.

### 11. AgentRL (`THUDM/AgentRL`)
- **Repo URL:** https://github.com/THUDM/AgentRL
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (RL, Ray, train agents — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 371
- **Tags:** `training`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Async GRPO trainer](https://github.com/THUDM/AgentRL/blob/main/examples/training/async_trainer.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`unknown`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Multitask, multiturn RL for LLM agents; Ray-based scaling, rollout/actor workers—for teams that want to train agents, not just run them.

### 12. GraphCode (`scgopi/GraphCode`)
- **Repo URL:** https://github.com/scgopi/GraphCode
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (macOS app + daemon, typed loops, graph edges)
- **License Status:** `restricted (FSL-1.1-MIT)`
- **Language:** unspecified
- **Stars:** 171
- **Tags:** `memory`, `workflow`, `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Loop types](https://graphcode.app/#loops)
- **Description:** macOS canvas that runs Claude Code, Codex CLI, Copilot CLI, and OpenCode sessions as nodes on a graph. The **harness** is the graph itself: each loop is typed by what ends it (a turn, a shell predicate or declared goal, a cadence, or a sub-graph), hand-off and spawn edges fire when a loop resolves, and a launchd daemon keeps sessions alive across app quits and reboots; the agent CLIs own their inner loops.

### 13. Hub (`icons8/hub`)
- **Repo URL:** https://github.com/icons8/hub
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (session dispatcher, event journal, watchdog)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 122
- **Tags:** `memory`, `browser`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/icons8/hub#readme)
- **Description:** Self-hosted dispatcher for many Claude Code or Codex sessions, written on the Python standard library. Each session is a real agent process that owns its loop; the **harness** contribution is the layer around them: ordered message delivery (an urgent one gets through mid-turn), short-lived executors in their own git worktrees, questions returned as cards in the browser or Telegram, an event journal as the source of truth, and a watchdog that restarts a fallen session with its conversation.

### 14. Agent Barn (`aai-labs/agent-barn`)
- **Repo URL:** https://github.com/aai-labs/agent-barn
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (Kubernetes control plane, multi-channel, audit, product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 122
- **Tags:** `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Product site](https://agentbarn.dev)
- **Description:** Control plane for teams of agents on your own Kubernetes cluster, deployed with Helm. The **harness** contribution is the layer around runtimes such as Hermes and OpenClaw: chat front ends (Slack, Teams, Telegram, Discord, email), tool wiring to Jira, GitHub, and Confluence, a model key per agent, and an audit record of every conversation, tool call, and cost.
