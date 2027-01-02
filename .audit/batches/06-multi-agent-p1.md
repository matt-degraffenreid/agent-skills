# Batch Manifest: `06-multi-agent-p1`

- **Batch Name:** `06-multi-agent-p1`
- **Category:** `multi-agent` — Multi-agent and orchestration (Part 1 of 2)
- **Category Scope:** Harnesses and patterns for multi-agent coordination and handoffs.
- **Project Count:** 15
- **Stars Range:** 71,872 – 5,548 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 101 | **MetaGPT** | [`FoundationAgents/MetaGPT`](https://github.com/FoundationAgents/MetaGPT) | complex | open-source | Python | 71,872 | `multi-agent`, `python` |
| 2 | 102 | **crewAI** | [`crewAIInc/crewAI`](https://github.com/crewAIInc/crewAI) | complex | open-source | Python | 62,309 | `python` |
| 3 | 103 | **autogen** *(archived 2026-11-22)* | [`microsoft/autogen`](https://github.com/microsoft/autogen) | complex | open-source | Python | 62,044 | `multi-agent`, `python` |
| 4 | 104 | **OpenManus** | [`FoundationAgents/OpenManus`](https://github.com/FoundationAgents/OpenManus) | complex | open-source | Python | 59,120 | `multi-agent`, `python` |
| 5 | 105 | **herdr** | [`herdrdev/herdr`](https://github.com/herdrdev/herdr) | slightly complex | unknown | unspecified | 56,620 | `cli` |
| 6 | 106 | **ChatDev** | [`OpenBMB/ChatDev`](https://github.com/OpenBMB/ChatDev) | slightly complex | open-source | Python | 35,014 | `python` |
| 7 | 107 | **openai-agents-python** | [`openai/openai-agents-python`](https://github.com/openai/openai-agents-python) | mostly simple | open-source | Python | 31,610 | `python` |
| 8 | 108 | **cmux** | [`manaflow-ai/cmux`](https://github.com/manaflow-ai/cmux) | mostly simple | unknown | unspecified | 29,336 | `cli` |
| 9 | 109 | **RocketRide** | [`rocketride-org/rocketride-server`](https://github.com/rocketride-org/rocketride-server) | complex | open-source | Python, TypeScript/JavaScript | 19,780 | `mcp`, `cli`, `ide`, `python`, `typescript` |
| 10 | 110 | **omnigent** | [`omnigent-ai/omnigent`](https://github.com/omnigent-ai/omnigent) | complex | unknown | Python | 11,952 | `sandbox`, `ide`, `python` |
| 11 | 111 | **hive** | [`aden-hive/hive`](https://github.com/aden-hive/hive) | complex | unknown | Python | 11,250 | `multi-agent`, `python` |
| 12 | 112 | **PraisonAI** | [`MervinPraison/PraisonAI`](https://github.com/MervinPraison/PraisonAI) | mostly simple | open-source | Python | 10,634 | `multi-agent`, `python` |
| 13 | 113 | **Open Multi-Agent** | [`open-multi-agent/open-multi-agent`](https://github.com/open-multi-agent/open-multi-agent) | slightly complex | open-source | TypeScript/JavaScript | 7,203 | `multi-agent`, `low-code`, `workflow`, `typescript` |
| 14 | 114 | **Raven** | [`EverMind-AI/Raven`](https://github.com/EverMind-AI/Raven) | complex | open-source | Python | 6,494 | `mcp`, `memory`, `multi-agent`, `cli`, `python` |
| 15 | 115 | **Switch** | [`sandbox-quantum/switch`](https://github.com/sandbox-quantum/switch) | slightly complex | restricted (Commons Clause) | unspecified | 5,548 | `mcp`, `cli`, `ide` |

## Project Details

### 1. MetaGPT (`FoundationAgents/MetaGPT`)
- **Repo URL:** https://github.com/FoundationAgents/MetaGPT
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (role pipeline, SOPs — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 71,872
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Build a customized agent](https://github.com/FoundationAgents/MetaGPT/blob/main/examples/build_customized_agent.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** The "AI software company" multi-agent framework: role-played PM, architect, and engineer agents turn a one-line requirement into specs, designs, and code along an SOP assembly line. The landmark of the genre; development pace has slowed in 2026.

### 2. crewAI (`crewAIInc/crewAI`)
- **Repo URL:** https://github.com/crewAIInc/crewAI
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (roles, Flows, production — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 62,309
- **Tags:** `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Trip planner crew](https://github.com/crewAIInc/crewAI-examples/blob/main/crews/trip_planner/trip_agents.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Role-based agents (roles, goals, backstories) in Crews; Flows add event-driven and hierarchical control for production.

### 3. autogen (`microsoft/autogen`)
- **Repo URL:** https://github.com/microsoft/autogen
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (group chat, code exec, AG2 — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 62,044
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Archived:** Yes (`2026-11-22`)
- **Example Reference:** [Distributed group chat](https://github.com/microsoft/autogen/tree/main/python/samples/core_distributed-group-chat)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Conversable agents and group chats; code execution and human-in-the-loop; Microsoft origin, AG2 ecosystem. ⚠️ In maintenance mode since late 2025: no new features, and Microsoft directs new users to Agent Framework.

### 4. OpenManus (`FoundationAgents/OpenManus`)
- **Repo URL:** https://github.com/FoundationAgents/OpenManus
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-agent + tools)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 59,120
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Quickstart](https://github.com/FoundationAgents/OpenManus#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`basic`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open, invite-free general agent from the MetaGPT team: planning plus tool use over a multi-agent loop, aimed at reproducing Manus-style autonomous task completion on your own keys.

### 5. herdr (`herdrdev/herdr`)
- **Repo URL:** https://github.com/herdrdev/herdr
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (terminal runtime for parallel CLI agents)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 56,620
- **Tags:** `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/herdrdev/herdr#readme)
- **Description:** Terminal runtime for running many coding agents in parallel: the **harness** is whichever CLI agent you run (Claude Code, Codex, etc.), and herdr supplies the session, pane, and orchestration shell around them.

### 6. ChatDev (`OpenBMB/ChatDev`)
- **Repo URL:** https://github.com/OpenBMB/ChatDev
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (chat-chain simulation)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 35,014
- **Tags:** `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [Company simulation quickstart](https://github.com/OpenBMB/ChatDev#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Multi-agent software-company simulation (CEO, CTO, programmer, tester) built on chat chains with communicative dehallucination; ChatDev 2.0 continues the line. MetaGPT's conversational sibling.

### 7. openai-agents-python (`openai/openai-agents-python`)
- **Repo URL:** https://github.com/openai/openai-agents-python
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (minimal surface)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 31,610
- **Tags:** `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Airline customer service handoffs](https://github.com/openai/openai-agents-python/blob/main/examples/customer_service/main.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Handoffs, guardrails, and multi-LLM routing; minimal surface so you own the loop.

### 8. cmux (`manaflow-ai/cmux`)
- **Repo URL:** https://github.com/manaflow-ai/cmux
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (terminal shell, macOS)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 29,336
- **Tags:** `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/manaflow-ai/cmux#readme)
- **Description:** Ghostty-based macOS terminal with vertical tabs and notifications for running many coding agents side by side. Pure UI shell: the agent **harness** is whichever CLI (Claude Code, Codex, Gemini, OpenCode) you launch inside it.

### 9. RocketRide (`rocketride-org/rocketride-server`)
- **Repo URL:** https://github.com/rocketride-org/rocketride-server
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (C++ pipeline runtime, canvas + SDKs + MCP)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript
- **Stars:** 19,780
- **Tags:** `mcp`, `cli`, `ide`, `python`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [RAG pipeline example](https://docs.rocketride.ai/examples/rag-pipeline/)
- **Description:** C++ pipeline engine in which agent nodes (CrewAI, LangChain, LlamaIndex, Deep Agents, or its own agent) call other nodes as tools in a loop, alongside non-agent steps such as OCR, PII redaction, and vector stores, with every node traced for tokens, calls, and latency. The **harness** is the engine that runs the pipeline file; the VS Code canvas is the shell, and the same file runs from the CLI, the Python and TypeScript SDKs, or the built-in MCP server.

### 10. omnigent (`omnigent-ai/omnigent`)
- **Repo URL:** https://github.com/omnigent-ai/omnigent
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (meta-harness, policy + sandboxing — product suite)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 11,952
- **Tags:** `sandbox`, `ide`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/omnigent-ai/omnigent#readme)
- **Description:** Open-source meta-**harness**: orchestrates Claude Code, Codex, Cursor, Pi, and custom agents behind one policy/sandboxing layer so teams swap harnesses without rewriting workflows.

### 11. hive (`aden-hive/hive`)
- **Repo URL:** https://github.com/aden-hive/hive
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-agent, human-in-the-loop — product suite)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 11,250
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Project README](https://github.com/aden-hive/hive#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`native`, build_vs_buy=`blueprint`
- **Description:** Self-hosted multi-agent **harness** aimed at production workloads: human-in-the-loop checkpoints and a self-improving agent loop, distinct from single-session coding-agent shells.

### 12. PraisonAI (`MervinPraison/PraisonAI`)
- **Repo URL:** https://github.com/MervinPraison/PraisonAI
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (single entry, minimal config)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 10,634
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Orchestrator-workers pattern](https://github.com/MervinPraison/PraisonAI/blob/main/examples/python/general/orchestrator-workers.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Autonomous multi-agent teams with a single entry point; emphasis on minimal config.

### 13. Open Multi-Agent (`open-multi-agent/open-multi-agent`)
- **Repo URL:** https://github.com/open-multi-agent/open-multi-agent
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (TypeScript runtime, task DAGs, durable approvals)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 7,203
- **Tags:** `multi-agent`, `low-code`, `workflow`, `typescript`
- **Autonomy / Recovery:** `checkpoint-gated` / `durable`
- **Example Reference:** [Quick start](https://open-multi-agent.com/getting-started/quick-start/)
- **Description:** Self-hosted TypeScript multi-agent runtime. The **harness** is a coordinator that plans a task DAG from one goal at runtime and a deterministic scheduler that runs specialized agents, with durable approvals that pause before a plan, task, or tool call, PostgreSQL-backed checkpoints for restart recovery, and a verifiable run journal for replay; `runTasks()` keeps the graph fixed when the topology must not change.

### 14. Raven (`EverMind-AI/Raven`)
- **Repo URL:** https://github.com/EverMind-AI/Raven
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `complex` (rank 4/4) — complex (host agent, multi-agent DAGs, ACP/MCP, product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 6,494
- **Tags:** `mcp`, `memory`, `multi-agent`, `cli`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [Documentation](https://evermind-ai.github.io/Raven/)
- **Description:** EverMind's host agent, with its loop split into memory, planning, capability, and action modules. The **harness** plans complex tasks as DAGs and orchestrates built-in research, coding, design, and on-call agents plus third-party agents (Claude Code, Codex, OpenClaw, Hermes Agent) over ACP, CLI, or OpenAI-compatible APIs, with long-term memory; labeled pre-alpha, with tagged releases since v0.1.0.

### 15. Switch (`sandbox-quantum/switch`)
- **Repo URL:** https://github.com/sandbox-quantum/switch
- **Category:** `multi-agent` (Multi-agent and orchestration)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (chat-room layer for agent CLIs)
- **License Status:** `restricted (Commons Clause)`
- **Language:** unspecified
- **Stars:** 5,548
- **Tags:** `mcp`, `cli`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/sandbox-quantum/switch#readme)
- **Description:** Self-hosted AI teammates that join Slack, Teams, Discord, Telegram, or Mattermost channels over a WebSocket bridge, so people and several agents share one channel and its history. The **harness** contribution is the room layer (room tools over MCP, an ACP adapter for Cursor and [redacted-ide]); each agent CLI still owns its loop.
