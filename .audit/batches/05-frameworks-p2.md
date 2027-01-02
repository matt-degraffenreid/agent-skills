# Batch Manifest: `05-frameworks-p2`

- **Batch Name:** `05-frameworks-p2`
- **Category:** `frameworks` — Frameworks (Part 2 of 2)
- **Category Scope:** General-purpose agent and LLM application frameworks (the app layer, not harnesses per se).
- **Project Count:** 13
- **Stars Range:** 25,837 – 212 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 88 | **letta** | [`letta-ai/letta`](https://github.com/letta-ai/letta) | mostly simple | open-source | Python | 25,837 | `memory`, `python` |
| 2 | 89 | **Google ADK** | [`google/adk-python`](https://github.com/google/adk-python) | complex | open-source | Python | 22,853 | `evals`, `sandbox`, `python` |
| 3 | 90 | **rasa** | [`RasaHQ/rasa`](https://github.com/RasaHQ/rasa) | complex | open-source | Python | 21,424 | `voice`, `python` |
| 4 | 91 | **botpress** | [`botpress/botpress`](https://github.com/botpress/botpress) | complex | open-source | TypeScript/JavaScript | 15,035 | `low-code`, `typescript` |
| 5 | 92 | **R2R** | [`ehl-markets/R2R`](https://github.com/ehl-markets/R2R) | complex | open-source | Python | 8,155 | `vision`, `rag`, `workflow`, `python` |
| 6 | 93 | **agent-squad** | [`2FastLabs/agent-squad`](https://github.com/2FastLabs/agent-squad) | slightly complex | open-source | unspecified | 7,824 | `multi-agent` |
| 7 | 94 | **AgentVerse** | [`OpenBMB/AgentVerse`](https://github.com/OpenBMB/AgentVerse) | complex | open-source | Python | 5,184 | `multi-agent`, `python` |
| 8 | 95 | **youtu-agent** | [`TencentCloudADP/youtu-agent`](https://github.com/TencentCloudADP/youtu-agent) | mostly simple | unknown | unspecified | 4,643 | — |
| 9 | 96 | **Bee Agent Framework** | [`i-am-bee/beeai-framework`](https://github.com/i-am-bee/beeai-framework) | complex | open-source | Python, TypeScript/JavaScript | 3,471 | `mcp`, `multi-agent`, `python`, `typescript` |
| 10 | 97 | **AgentStack** | [`agentstack-ai/AgentStack`](https://github.com/agentstack-ai/AgentStack) | slightly complex | open-source | unspecified | 2,198 | — |
| 11 | 98 | **AgentSilex** | [`howl-anderson/agentsilex`](https://github.com/howl-anderson/agentsilex) | super simple | open-source | Python | 461 | `python` |
| 12 | 99 | **Ailoy** | [`brekkylab/ailoy`](https://github.com/brekkylab/ailoy) | slightly complex | open-source | Python, TypeScript/JavaScript, Rust | 343 | `sandbox`, `rust`, `python`, `typescript` |
| 13 | 100 | **SuperAgentX** | [`superagentxai/superagentx`](https://github.com/superagentxai/superagentx) | mostly simple | open-source | Python | 212 | `multi-agent`, `python` |

## Project Details

### 1. letta (`letta-ai/letta`)
- **Repo URL:** https://github.com/letta-ai/letta
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (lean API)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 25,837
- **Tags:** `memory`, `python`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [Loop .af agent file](https://github.com/letta-ai/agent-file/tree/main/agents/%40letta-ai/loop)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Python agent runtime with tool use and control flow; lean API; stateful agents with long-horizon memory.

### 2. Google ADK (`google/adk-python`)
- **Repo URL:** https://github.com/google/adk-python
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (official Google SDK, eval, deploy — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 22,853
- **Tags:** `evals`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Travel concierge agent](https://github.com/google/adk-samples/tree/main/python/agents/travel-concierge)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Google's official Agent Development Kit: code-first Python toolkit for building, evaluating, and deploying agents. Optimized for Gemini but model-agnostic; deploys to Cloud Run / Vertex AI; ships a dev UI with eval and a code-execution sandbox.

### 3. rasa (`RasaHQ/rasa`)
- **Repo URL:** https://github.com/RasaHQ/rasa
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (full stack — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 21,424
- **Tags:** `voice`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Sara conversational demo](https://github.com/RasaHQ/rasa-demo)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Conversational AI stack (NLU, dialogue, actions); long-standing OSS choice for chat and voice bots.

### 4. botpress (`botpress/botpress`)
- **Repo URL:** https://github.com/botpress/botpress
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (visual builder, multi-channel — product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 15,035
- **Tags:** `low-code`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Inter-bot delegation](https://github.com/botpress/v12/tree/master/examples/interbot)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`managed`
- **Description:** Visual bot builder and runtime; multi-channel, open-source alternative to commercial bot platforms.

### 5. R2R (`ehl-markets/R2R`)
- **Repo URL:** https://github.com/ehl-markets/R2R
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (production RAG — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 8,155
- **Tags:** `vision`, `rag`, `workflow`, `python`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [hello_r2r RAG example](https://github.com/ehl-markets/R2R/blob/main/py/core/examples/hello_r2r.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`strong`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** RAG-first: hybrid search, knowledge graphs, multimodal; the framework for "production RAG" when you care more about retrieval than chat UI.

### 6. agent-squad (`2FastLabs/agent-squad`)
- **Repo URL:** https://github.com/2FastLabs/agent-squad
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (squad orchestration)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 7,824
- **Tags:** `multi-agent`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [E-commerce support sim](https://github.com/2FastLabs/agent-squad/tree/main/examples/ecommerce-support-simulator)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** AWS-originated orchestrator (now under 2FastLabs): intent classification, streaming, SupervisorAgent; "agent-as-tools" so one agent delegates to a squad.

### 7. AgentVerse (`OpenBMB/AgentVerse`)
- **Repo URL:** https://github.com/OpenBMB/AgentVerse
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (simulation envs, multi-agent — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 5,184
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [NLP classroom sim](https://github.com/OpenBMB/AgentVerse/blob/main/agentverse/tasks/simulation/nlp_classroom_9players/config.yaml)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Task-solving and simulation envs for multi-LLM agents; deploy many agents in custom environments without building infra from scratch.

### 8. youtu-agent (`TencentCloudADP/youtu-agent`)
- **Repo URL:** https://github.com/TencentCloudADP/youtu-agent
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (minimal loop, open-model focus)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 4,643
- **Tags:** none
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Project README](https://github.com/TencentCloudADP/youtu-agent#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`basic`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Tencent Cloud's agent framework: a minimal tool-calling **harness** designed to perform well with open-weight models, positioned as a lighter alternative to heavier orchestration frameworks.

### 9. Bee Agent Framework (`i-am-bee/beeai-framework`)
- **Repo URL:** https://github.com/i-am-bee/beeai-framework
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (production multi-agent — product suite)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript
- **Stars:** 3,471
- **Tags:** `mcp`, `multi-agent`, `python`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [ReAct agent example](https://github.com/i-am-bee/beeai-framework/blob/main/python/examples/agents/react.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`basic`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Python + TypeScript, LF AI–backed; MCP/ACP, workflows, Requirement Agent; the one that pushes "production multi-agent" without LangChain.

### 10. AgentStack (`agentstack-ai/AgentStack`)
- **Repo URL:** https://github.com/agentstack-ai/AgentStack
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (scaffold, multi-backend)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 2,198
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Research assistant crew](https://github.com/agentstack-ai/AgentStack/tree/main/examples/research_assistant)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`unknown`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Scaffolds full agent projects; plugs in CrewAI, LangGraph, OpenAI Swarm, LlamaStack and wires AgentOps observability from day one.

### 11. AgentSilex (`howl-anderson/agentsilex`)
- **Repo URL:** https://github.com/howl-anderson/agentsilex
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (~300 LOC)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 461
- **Tags:** `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Simple weather agent](https://github.com/howl-anderson/agentsilex/blob/main/demo/simple_agent.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** ~300 lines of readable agent code on top of LiteLLM; the "I want to see the whole loop" option for learning or minimal production.

### 12. Ailoy (`brekkylab/ailoy`)
- **Repo URL:** https://github.com/brekkylab/ailoy
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (agent SDK, microVM per agent)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript, Rust
- **Stars:** 343
- **Tags:** `sandbox`, `rust`, `python`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/brekkylab/ailoy#readme)
- **Description:** Agent SDK with Python, Node.js, and Rust bindings that runs the agent loop and tool calls for you and gives every agent its own Linux microVM, so installs, code execution, and GPU use stay isolated from the host.

### 13. SuperAgentX (`superagentxai/superagentx`)
- **Repo URL:** https://github.com/superagentxai/superagentx
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (minimal surface)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 212
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Parallel marketing agents](https://github.com/superagentxai/superagentx/blob/master/examples/agents/parallel_agents.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Lightweight multi-agent orchestrator with an AGI-angle; minimal surface, docs-first, for teams that want orchestration without the kitchen sink.
