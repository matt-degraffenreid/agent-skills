# Batch Manifest: `05-frameworks-p1`

- **Batch Name:** `05-frameworks-p1`
- **Category:** `frameworks` — Frameworks (Part 1 of 2)
- **Category Scope:** General-purpose agent and LLM application frameworks (the app layer, not harnesses per se).
- **Project Count:** 14
- **Stars Range:** 215,731 – 26,428 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 74 | **n8n** | [`n8n-io/n8n`](https://github.com/n8n-io/n8n) | complex | restricted (Fair-code) | TypeScript/JavaScript | 215,731 | `workflow`, `local`, `typescript` |
| 2 | 75 | **AutoGPT** | [`Significant-Gravitas/AutoGPT`](https://github.com/Significant-Gravitas/AutoGPT) | complex | restricted (Polyform-SU) | Python | 188,767 | `memory`, `evals`, `python` |
| 3 | 76 | **Dify** | [`langgenius/dify`](https://github.com/langgenius/dify) | complex | restricted (Fair-code) | Python | 163,819 | `low-code`, `rag`, `python` |
| 4 | 77 | **langflow** | [`langflow-ai/langflow`](https://github.com/langflow-ai/langflow) | complex | open-source | Python | 157,551 | `low-code`, `python` |
| 5 | 78 | **langchain** | [`langchain-ai/langchain`](https://github.com/langchain-ai/langchain) | complex | open-source | Python | 151,250 | `python` |
| 6 | 79 | **browser-use** | [`browser-use/browser-use`](https://github.com/browser-use/browser-use) | slightly complex | open-source | Python | 124,496 | `browser`, `python` |
| 7 | 80 | **Flowise** *(archived 2026-08-16)* | [`FlowiseAI/Flowise`](https://github.com/FlowiseAI/Flowise) | complex | restricted (Apache+CLA) | TypeScript/JavaScript | 55,630 | `low-code`, `typescript` |
| 8 | 81 | **llama-index** | [`run-llama/llama_index`](https://github.com/run-llama/llama_index) | complex | open-source | Python | 53,412 | `rag`, `python` |
| 9 | 82 | **langgraph** | [`langchain-ai/langgraph`](https://github.com/langchain-ai/langgraph) | slightly complex | open-source | Python | 46,869 | `workflow`, `python` |
| 10 | 83 | **agno** | [`agno-agi/agno`](https://github.com/agno-agi/agno) | complex | open-source | Python | 43,633 | `memory`, `evals`, `python` |
| 11 | 84 | **mastra** | [`mastra-ai/mastra`](https://github.com/mastra-ai/mastra) | slightly complex | restricted (Elastic-2.0) | TypeScript/JavaScript | 30,391 | `typed`, `typescript` |
| 12 | 85 | **semantic-kernel** | [`microsoft/semantic-kernel`](https://github.com/microsoft/semantic-kernel) | complex | open-source | Python | 28,918 | `python` |
| 13 | 86 | **Haystack** | [`deepset-ai/haystack`](https://github.com/deepset-ai/haystack) | complex | open-source | Python | 27,334 | `memory`, `rag`, `python` |
| 14 | 87 | **Stagehand** | [`browserbase/stagehand`](https://github.com/browserbase/stagehand) | slightly complex | open-source | TypeScript/JavaScript | 26,428 | `browser`, `typescript` |

## Project Details

### 1. n8n (`n8n-io/n8n`)
- **Repo URL:** https://github.com/n8n-io/n8n
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (400+ nodes, workflow engine — product suite)
- **License Status:** `restricted (Fair-code)`
- **Language:** TypeScript/JavaScript
- **Stars:** 215,731
- **Tags:** `workflow`, `local`, `typescript`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [Agent vs chain workflow](https://github.com/n8n-io/n8n-docs/blob/main/docs/advanced-ai/examples/agent-chain-comparison.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Fair-code workflow engine with 400+ nodes and native AI nodes; the self-hosted Zapier that actually does agents and LangChain.

### 2. AutoGPT (`Significant-Gravitas/AutoGPT`)
- **Repo URL:** https://github.com/Significant-Gravitas/AutoGPT
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (autonomous loop, tools, memory — product suite)
- **License Status:** `restricted (Polyform-SU)`
- **Language:** Python
- **Stars:** 188,767
- **Tags:** `memory`, `evals`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Medium blogger graph](https://github.com/Significant-Gravitas/AutoGPT/blob/master/autogpt_platform/graph_templates/Medium%20Blogger_v28.json)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** The original autonomous loop: goal in, agent iterates with tools and memory; Forge is the dev framework, Benchmark the eval harness.

### 3. Dify (`langgenius/dify`)
- **Repo URL:** https://github.com/langgenius/dify
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (one-stop platform — product suite)
- **License Status:** `restricted (Fair-code)`
- **Language:** Python
- **Stars:** 163,819
- **Tags:** `low-code`, `rag`, `python`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [Customer-service bot](https://github.com/langgenius/dify-docs/blob/main/en/use-dify/tutorials/customer-service-bot.mdx)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`native`, build_vs_buy=`blueprint`
- **Description:** One-stop LLM app platform: visual workflows, RAG pipeline, 50+ tools, model management; "ship from prototype to prod" in a single UI.

### 4. langflow (`langflow-ai/langflow`)
- **Repo URL:** https://github.com/langflow-ai/langflow
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (low-code, visual — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 157,551
- **Tags:** `low-code`, `python`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [Chat with RAG flow](https://github.com/langflow-ai/langflow/blob/main/docs/docs/Tutorials/chat-with-rag.mdx)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Low-code UI to build and deploy LangChain/LangGraph flows; visual DAG editor and one-click run.

### 5. langchain (`langchain-ai/langchain`)
- **Repo URL:** https://github.com/langchain-ai/langchain
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (kitchen-sink ecosystem — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 151,250
- **Tags:** `python`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Build an agent notebook](https://github.com/langchain-ai/langchain-academy/blob/main/module-1/agent.ipynb)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Chains, tools, retrievers, and agents; the usual entry point for "add tools to an LLM" in Python/JS.

### 6. browser-use (`browser-use/browser-use`)
- **Repo URL:** https://github.com/browser-use/browser-use
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (LLM + browser, CDP)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 124,496
- **Tags:** `browser`, `python`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Grocery shopping agent](https://github.com/browser-use/browser-use/blob/main/examples/use-cases/shopping.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Python web-agent **harness**: natural-language goals become browser actions, driven directly over the Chrome DevTools Protocol (it dropped Playwright in August 2025). The biggest community in the browser-agent category.

### 7. Flowise (`FlowiseAI/Flowise`)
- **Repo URL:** https://github.com/FlowiseAI/Flowise
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (low-code, drag-drop — product suite)
- **License Status:** `restricted (Apache+CLA)`
- **Language:** TypeScript/JavaScript
- **Stars:** 55,630
- **Tags:** `low-code`, `typescript`
- **Autonomy / Recovery:** `headless` / `retry`
- **Archived:** Yes (`2026-08-16`)
- **Example Reference:** [Agentic RAG flow](https://github.com/FlowiseAI/Flowise/blob/main/packages/server/marketplaces/agentflowsv2/Agentic%20RAG.json)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Drag-and-drop LangChain UI; deploy flows without code. The low-code sibling to Langflow, with a different component and hosting story.

### 8. llama-index (`run-llama/llama_index`)
- **Repo URL:** https://github.com/run-llama/llama_index
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (RAG + agents — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 53,412
- **Tags:** `rag`, `python`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Research assistant workflow](https://github.com/run-llama/llama_index/blob/main/docs/examples/agent/agent_workflow_research_assistant.ipynb)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Data-centric: indexing, RAG, and query engines; agent abstractions sit on top of your data pipelines.

### 9. langgraph (`langchain-ai/langgraph`)
- **Repo URL:** https://github.com/langchain-ai/langgraph
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (graphs, checkpointing, durable exec)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 46,869
- **Tags:** `workflow`, `python`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [Customer support agent](https://github.com/langchain-ai/langgraph/blob/main/examples/customer-support/customer-support.ipynb)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** State-machine graphs over LLM steps; checkpointing, human-in-the-loop, and durable execution so workflows survive restarts.

### 10. agno (`agno-agi/agno`)
- **Repo URL:** https://github.com/agno-agi/agno
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (memory, KB, observability — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 43,633
- **Tags:** `memory`, `evals`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Agent with tools](https://github.com/agno-agi/agno/blob/main/cookbook/02_agents/01_quickstart/agent_with_tools.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Python agents with memory, knowledge bases, tools, and structured outputs; continues the PhiData-era product line under the Agno name—production apps, evals, and pipelines.

### 11. mastra (`mastra-ai/mastra`)
- **Repo URL:** https://github.com/mastra-ai/mastra
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (TS-first, minimal boilerplate)
- **License Status:** `restricted (Elastic-2.0)`
- **Language:** TypeScript/JavaScript
- **Stars:** 30,391
- **Tags:** `typed`, `typescript`
- **Autonomy / Recovery:** `bounded` / `durable`
- **Example Reference:** [Durable research agent](https://github.com/mastra-ai/mastra/tree/main/examples/durable-agents)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** TypeScript-first; agents, tools, and workflows with a single runtime and minimal boilerplate.

### 12. semantic-kernel (`microsoft/semantic-kernel`)
- **Repo URL:** https://github.com/microsoft/semantic-kernel
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (enterprise, multi-language — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 28,918
- **Tags:** `python`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Chat completion agent](https://github.com/microsoft/semantic-kernel/blob/main/python/samples/getting_started_with_agents/chat_completion/step01_chat_completion_agent_simple.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Microsoft's plugin and planner layer for LLMs; C#, Python, Java; strong on enterprise auth and orchestration.

### 13. Haystack (`deepset-ai/haystack`)
- **Repo URL:** https://github.com/deepset-ai/haystack
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `complex` (rank 4/4) — complex (modular pipelines, RAG + agents — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 27,334
- **Tags:** `memory`, `rag`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/deepset-ai/haystack#readme)
- **Description:** Open-source orchestration framework for context-engineered LLM apps: modular pipelines and agent workflows with explicit control over retrieval, routing, memory, and generation—closer to LangChain's territory than a coding-agent harness.

### 14. Stagehand (`browserbase/stagehand`)
- **Repo URL:** https://github.com/browserbase/stagehand
- **Category:** `frameworks` (Frameworks)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (NL + code browser SDK)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 26,428
- **Tags:** `browser`, `typescript`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Act/extract/observe quickstart](https://github.com/browserbase/stagehand#readme)
- **Description:** Browserbase's SDK for browser agents: natural-language actions (act, extract, observe) and deterministic Playwright code mix in one script, so agent flexibility and repeatable automation live in the same **harness**.
