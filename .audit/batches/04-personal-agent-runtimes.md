# Batch Manifest: `04-personal-agent-runtimes`

- **Batch Name:** `04-personal-agent-runtimes`
- **Category:** `personal-agent-runtimes` — Personal agent runtimes (Full category)
- **Category Scope:** Always-on, self-hosted agents you run as a daemon and talk to from chat apps: gateway runtimes, second brains, and self-improving assistants. The agent as a product you operate, not a library you build with.
- **Project Count:** 14
- **Stars Range:** 396,925 – 79 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 60 | **OpenClaw** | [`openclaw/openclaw`](https://github.com/openclaw/openclaw) | complex | open-source | TypeScript/JavaScript | 396,925 | `typescript`, `multi-agent` |
| 2 | 61 | **Hermes** | [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent) | slightly complex | open-source | Python | 276,645 | `memory`, `python`, `provider-agnostic` |
| 3 | 62 | **AnythingLLM** | [`Mintplex-Labs/anything-llm`](https://github.com/Mintplex-Labs/anything-llm) | complex | open-source | TypeScript/JavaScript | 69,690 | `rag`, `typescript` |
| 4 | 63 | **nanobot** | [`HKUDS/nanobot`](https://github.com/HKUDS/nanobot) | mostly simple | unknown | Python | 51,035 | `mcp`, `memory`, `local`, `python` |
| 5 | 64 | **CowAgent** | [`zhayujie/CowAgent`](https://github.com/zhayujie/CowAgent) | slightly complex | unknown | Python | 48,537 | `memory`, `python` |
| 6 | 65 | **Khoj** | [`khoj-ai/khoj`](https://github.com/khoj-ai/khoj) | complex | open-source | Python | 38,552 | `python` |
| 7 | 66 | **OpenJarvis** | [`open-jarvis/OpenJarvis`](https://github.com/open-jarvis/OpenJarvis) | slightly complex | open-source | Python | 24,321 | `memory`, `local`, `python` |
| 8 | 67 | **Agent Zero** | [`agent0ai/agent-zero`](https://github.com/agent0ai/agent-zero) | slightly complex | unknown | Python | 20,241 | `memory`, `multi-agent`, `browser`, `sandbox`, `python` |
| 9 | 68 | **Eliza** | [`elizaOS/eliza`](https://github.com/elizaOS/eliza) | complex | open-source | TypeScript/JavaScript | 20,016 | `memory`, `multi-agent`, `typescript` |
| 10 | 69 | **QM** | [`yc-software/qm`](https://github.com/yc-software/qm) | complex | open-source | TypeScript/JavaScript | 16,721 | `memory`, `sandbox`, `typescript` |
| 11 | 70 | **OpenHarness (HKUDS)** | [`HKUDS/OpenHarness`](https://github.com/HKUDS/OpenHarness) | complex | open-source | unspecified | 16,363 | `memory`, `multi-agent` |
| 12 | 71 | **Ouroboros (razzant)** | [`razzant/ouroboros`](https://github.com/razzant/ouroboros) | slightly complex | open-source | Python | 1,851 | `memory`, `multi-agent`, `browser`, `cli`, `python` |
| 13 | 72 | **AIlice** | [`myshell-ai/AIlice`](https://github.com/myshell-ai/AIlice) | slightly complex | open-source | Python | 1,425 | `sandbox`, `python` |
| 14 | 73 | **Talon** | [`thefalconry/talon`](https://github.com/thefalconry/talon) | slightly complex | open-source | TypeScript/JavaScript | 79 | `mcp`, `memory`, `cli`, `typescript` |

## Project Details

### 1. OpenClaw (`openclaw/openclaw`)
- **Repo URL:** https://github.com/openclaw/openclaw
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (always-on runtime, channels, skill ecosystem — product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 396,925
- **Tags:** `typescript`, `multi-agent`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Agent runtime architecture](https://github.com/openclaw/openclaw/blob/main/docs/agent-runtime-architecture.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Self-hosted, always-on personal agent (formerly Clawdbot/Moltbot): a gateway + event-loop runtime that treats messages, heartbeats, crons, and webhooks as one input queue, persists state to local files, and lives in your chat apps (WhatsApp, Telegram, Slack, Discord). 13,700+ community skills; the fastest-growing repo in GitHub history.

### 2. Hermes (`NousResearch/hermes-agent`)
- **Repo URL:** https://github.com/NousResearch/hermes-agent
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (lean runtime, learning loop, disk-first memory)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 276,645
- **Tags:** `memory`, `python`, `provider-agnostic`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Built-in skills](https://github.com/NousResearch/hermes-agent/tree/main/skills)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Nous Research's self-improving agent: a learning loop turns experience into reusable skills, builds a persistent user model across sessions, and checkpoints state to disk with rollback; lean enough for a $5 VPS, driven from chat, and model-agnostic (Nous Portal, OpenRouter, OpenAI, or any endpoint).

### 3. AnythingLLM (`Mintplex-Labs/anything-llm`)
- **Repo URL:** https://github.com/Mintplex-Labs/anything-llm
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (server + desktop + multi-user; product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 69,690
- **Tags:** `rag`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Project README](https://github.com/Mintplex-Labs/anything-llm#readme)
- **Description:** Self-hosted "AI second brain" **harness**: chat with your documents, run built-in agent skills (web search, code execution, browsing), and manage multi-user workspaces with a bundled vector DB, so there is no separate RAG stack to wire up.

### 4. nanobot (`HKUDS/nanobot`)
- **Repo URL:** https://github.com/HKUDS/nanobot
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (lightweight daemon, chat/MCP)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 51,035
- **Tags:** `mcp`, `memory`, `local`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/HKUDS/nanobot#readme)
- **Description:** Ultra-lightweight, self-hosted personal agent framework: the **harness** is a Python daemon wiring tools, memory, and MCP into chat/webhook front ends (Telegram, Discord, web); minimal footprint alternative to heavier personal-runtime stacks.

### 5. CowAgent (`zhayujie/CowAgent`)
- **Repo URL:** https://github.com/zhayujie/CowAgent
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-channel, self-evolving)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 48,537
- **Tags:** `memory`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/zhayujie/CowAgent#readme)
- **Description:** Self-hosted **harness** (formerly chatgpt-on-wechat) that plans tasks, runs tools/skills, and self-evolves via memory; multi-model, multi-channel (WeChat, Telegram, etc.), one-line install.

### 6. Khoj (`khoj-ai/khoj`)
- **Repo URL:** https://github.com/khoj-ai/khoj
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (server + clients — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 38,552
- **Tags:** `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Feature tour](https://github.com/khoj-ai/khoj#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Self-hostable "AI second brain": answers over your docs and the web, custom agents, scheduled automations, and multi-client reach (web, Obsidian, Emacs, WhatsApp). A personal-agent harness with retrieval at the core.

### 7. OpenJarvis (`open-jarvis/OpenJarvis`)
- **Repo URL:** https://github.com/open-jarvis/OpenJarvis
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (local-first runtime, scheduled and continuous agents)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 24,321
- **Tags:** `memory`, `local`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [YC Paper Club talk (37:20)](https://www.youtube.com/watch?v=n9xKblqyQ28&t=2240s)
- **Description:** Stanford Hazy Research's local-first personal AI **harness**: on-device model inference (Ollama built in), agent execution, memory, and learning as shared primitives, with on-demand, scheduled, and continuous agents and evaluations that count energy, latency, and dollars alongside accuracy; a cloud model can tune the local configuration once so run time stays on your own hardware.

### 8. Agent Zero (`agent0ai/agent-zero`)
- **Repo URL:** https://github.com/agent0ai/agent-zero
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (prompt-defined, Docker + web UI)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 20,241
- **Tags:** `memory`, `multi-agent`, `browser`, `sandbox`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Framework tour](https://github.com/agent0ai/agent-zero#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Organic, prompt-defined personal agent framework: hierarchical sub-agents, persistent memory, browser and code tools, and self-modifying behavior; runs in Docker with a web UI.

### 9. Eliza (`elizaOS/eliza`)
- **Repo URL:** https://github.com/elizaOS/eliza
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (runtime + plugin ecosystem — product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 20,016
- **Tags:** `memory`, `multi-agent`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Agent quickstart](https://github.com/elizaOS/eliza#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open "agentic operating system" (elizaOS): persistent multi-agent runtime with character files, a plugin ecosystem, and social/platform integrations — the harness behind a large share of autonomous social agents.

### 10. QM (`yc-software/qm`)
- **Repo URL:** https://github.com/yc-software/qm
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-tenant runtime, Postgres state, sandboxes; product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 16,721
- **Tags:** `memory`, `sandbox`, `typescript`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [YC Paper Club talk (45:30)](https://www.youtube.com/watch?v=n9xKblqyQ28&t=2730s)
- **Description:** Y Combinator's multiplayer agent **harness** for work, open-sourced from months of internal use: every person and room gets scoped memory, files, credentials, permissions, crons, web apps, and a durable sandbox; sessions, memory, and the work queue live in Postgres, sandboxes are a resource the agent reaches for rather than the place it lives, and Pi, OpenCode, Codex, or Claude Code can drive the same core. Slack and the web app are the shells.

### 11. OpenHarness (HKUDS) (`HKUDS/OpenHarness`)
- **Repo URL:** https://github.com/HKUDS/OpenHarness
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `complex` (rank 4/4) — complex (personal agent + multi-channel — product suite)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 16,363
- **Tags:** `memory`, `multi-agent`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [harness-eval skill](https://github.com/HKUDS/OpenHarness/blob/main/.claude/skills/harness-eval/SKILL.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open agent harness with a built-in personal agent ("Ohmo") that runs across Feishu, Slack, Telegram, and Discord; core tool-use, skills, memory, multi-agent coordination with auto-compaction for multi-day sessions.

### 12. Ouroboros (razzant) (`razzant/ouroboros`)
- **Repo URL:** https://github.com/razzant/ouroboros
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (self-modifying runtime, desktop + headless)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,851
- **Tags:** `memory`, `multi-agent`, `browser`, `cli`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Benchmarks](https://ouroboros-agent.ai/benchmarks/)
- **Description:** Self-modifying personal agent that keeps its identity, durable memory, and history across tasks and restarts. The **harness** owns the agent loop, tool execution, and specialist-subagent coordination, and it changes its own code only through review gates, with restart checks and rollback kept in git history; the desktop app and headless CLI are interfaces to the same runtime.

### 13. AIlice (`myshell-ai/AIlice`)
- **Repo URL:** https://github.com/myshell-ai/AIlice
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (autonomous, one binary)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,425
- **Tags:** `sandbox`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Task showcase](https://github.com/myshell-ai/AIlice#cool-things-we-can-do)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`none`, prompt_optimization=`unknown`, build_vs_buy=`blueprint`
- **Description:** Fully autonomous general-purpose agent; one binary, Docker-ready, for when you want "set goal and walk away" without a framework.

### 14. Talon (`thefalconry/talon`)
- **Repo URL:** https://github.com/thefalconry/talon
- **Category:** `personal-agent-runtimes` (Personal agent runtimes)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-platform, pluggable backends, MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 79
- **Tags:** `mcp`, `memory`, `cli`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Multi-platform setup](https://github.com/thefalconry/talon#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Multi-platform personal agent living in Telegram, Discord, Teams, and the terminal. The **harness** is a pluggable-backend loop (Claude, Kilo, OpenCode, Codex, OpenAI Agents) with full MCP tool access and persistent background agents (Goals, Heartbeat, Dream); the chat apps are shells.
