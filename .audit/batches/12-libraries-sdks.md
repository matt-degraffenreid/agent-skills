# Batch Manifest: `12-libraries-sdks`

- **Batch Name:** `12-libraries-sdks`
- **Category:** `libraries-sdks` — Libraries and SDKs (Full category)
- **Category Scope:** Lightweight runtimes, tool loops, and provider-agnostic harness primitives.
- **Project Count:** 15
- **Stars Range:** 71,048 – 19 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 184 | **Daytona** *(archived 2026-10-04)* | [`daytonaio/daytona`](https://github.com/daytonaio/daytona) | slightly complex | open-source | unspecified | 71,048 | `sandbox` |
| 2 | 185 | **LiteLLM** | [`BerriAI/litellm`](https://github.com/BerriAI/litellm) | mostly simple | open-source | Python | 66,224 | `provider-agnostic`, `python` |
| 3 | 186 | **deepagents** | [`langchain-ai/deepagents`](https://github.com/langchain-ai/deepagents) | slightly complex | open-source | Python, TypeScript/JavaScript | 32,274 | `multi-agent`, `sandbox`, `python`, `typescript` |
| 4 | 187 | **Composio** | [`ComposioHQ/composio`](https://github.com/ComposioHQ/composio) | complex | open-source | Python, TypeScript/JavaScript | 31,771 | `sandbox`, `tool-discovery`, `python`, `typescript` |
| 5 | 188 | **smolagents** | [`huggingface/smolagents`](https://github.com/huggingface/smolagents) | mostly simple | open-source | Python | 31,009 | `sandbox`, `python` |
| 6 | 189 | **vercel/ai** | [`vercel/ai`](https://github.com/vercel/ai) | slightly complex | open-source | TypeScript/JavaScript | 28,750 | `provider-agnostic`, `typescript` |
| 7 | 190 | **pydantic-ai** | [`pydantic/pydantic-ai`](https://github.com/pydantic/pydantic-ai) | slightly complex | open-source | Python | 21,965 | `mcp`, `typed`, `provider-agnostic`, `python` |
| 8 | 191 | **E2B** | [`e2b-dev/E2B`](https://github.com/e2b-dev/E2B) | slightly complex | open-source | Python | 15,392 | `sandbox`, `python` |
| 9 | 192 | **strands-agents** | [`strands-agents/harness-sdk`](https://github.com/strands-agents/harness-sdk) | mostly simple | open-source | Python | 9,573 | `mcp`, `multi-agent`, `typed`, `python` |
| 10 | 193 | **Steel** | [`steel-dev/steel-browser`](https://github.com/steel-dev/steel-browser) | slightly complex | open-source | unspecified | 8,159 | `memory`, `browser`, `local` |
| 11 | 194 | **Cloudflare Agents** | [`cloudflare/agents`](https://github.com/cloudflare/agents) | slightly complex | open-source | TypeScript/JavaScript | 6,337 | `memory`, `typescript` |
| 12 | 195 | **Agent Sandbox** | [`kubernetes-sigs/agent-sandbox`](https://github.com/kubernetes-sigs/agent-sandbox) | slightly complex | open-source | unspecified | 5,018 | `memory`, `sandbox`, `local` |
| 13 | 196 | **openai-agents-js** | [`openai/openai-agents-js`](https://github.com/openai/openai-agents-js) | slightly complex | open-source | TypeScript/JavaScript | 4,170 | `multi-agent`, `voice`, `typescript` |
| 14 | 197 | **open-harness** | [`MaxGfeller/open-harness`](https://github.com/MaxGfeller/open-harness) | slightly complex | open-source | TypeScript/JavaScript | 629 | `mcp`, `multi-agent`, `typescript` |
| 15 | 198 | **Community-curated agent lists** | [`awelist/awesome-ai-agents`](https://github.com/awelist/awesome-ai-agents) | super simple | unknown | unspecified | 19 | — |

## Project Details

### 1. Daytona (`daytonaio/daytona`)
- **Repo URL:** https://github.com/daytonaio/daytona
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (dev env API, isolation)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 71,048
- **Tags:** `sandbox`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Archived:** Yes (`2026-10-04`)
- **Example Reference:** [Charts in sandbox](https://github.com/daytonaio/daytona/tree/main/examples/python/charts)
- **Description:** Elastic dev environments for AI-generated code: workspaces, Git, previews—infra harness between "the model wrote a patch" and "it ran in a real machine." ⚠️ Public repo unmaintained since June 2026: core development moved to a private codebase (final open release v0.190.0, AGPL-3.0).

### 2. LiteLLM (`BerriAI/litellm`)
- **Repo URL:** https://github.com/BerriAI/litellm
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (LLM pipe only)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 66,224
- **Tags:** `provider-agnostic`, `python`
- **Autonomy / Recovery:** `n/a` / `retry`
- **Example Reference:** [Anthropic Agent SDK gateway](https://github.com/BerriAI/litellm/blob/main/cookbook/anthropic_agent_sdk/main.py)
- **Description:** One interface to 100+ LLMs; routing, caching, budgets. Not an agent framework—the pipe every agent framework uses.

### 3. deepagents (`langchain-ai/deepagents`)
- **Repo URL:** https://github.com/langchain-ai/deepagents
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (planning, files, sub-agents)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript
- **Stars:** 32,274
- **Tags:** `multi-agent`, `sandbox`, `python`, `typescript`
- **Autonomy / Recovery:** `bounded` / `durable`
- **Example Reference:** [Deep research agent](https://github.com/langchain-ai/deepagents/tree/main/examples/deep_research)
- **Description:** LangChain's Python+TypeScript agent harness on top of LangGraph: planning tool, virtual filesystem, shell sandbox, sub-agent spawning—the "Claude Code-style" harness as a reusable library.

### 4. Composio (`ComposioHQ/composio`)
- **Repo URL:** https://github.com/ComposioHQ/composio
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `complex` (rank 4/4) — complex (1k+ tools, auth, search — product suite)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript
- **Stars:** 31,771
- **Tags:** `sandbox`, `tool-discovery`, `python`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [HackerNews agent quickstart](https://github.com/ComposioHQ/composio#quick-start)
- **Description:** 1,000+ toolkits with auth, tool search, and a sandboxed workbench—drop-in tool layer so agents stop reinventing OAuth + integrations. Python and TypeScript.

### 5. smolagents (`huggingface/smolagents`)
- **Repo URL:** https://github.com/huggingface/smolagents
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (code-as-action, ~1k LOC)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 31,009
- **Tags:** `sandbox`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [RAG code agent](https://github.com/huggingface/smolagents/blob/main/examples/rag.py)
- **Description:** Code-as-action agents: model outputs Python executed in sandbox (E2B, Modal, etc.); ~1k LOC core.

### 6. vercel/ai (`vercel/ai`)
- **Repo URL:** https://github.com/vercel/ai
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (React/Node SDK, provider-agnostic)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 28,750
- **Tags:** `provider-agnostic`, `typescript`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Next.js agent example](https://github.com/vercel/ai/tree/main/examples/next-agent)
- **Description:** React and Node SDK for streaming, tool calls, and agent-style UIs; provider-agnostic.

### 7. pydantic-ai (`pydantic/pydantic-ai`)
- **Repo URL:** https://github.com/pydantic/pydantic-ai
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (type-safe, MCP, Logfire)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 21,965
- **Tags:** `mcp`, `typed`, `provider-agnostic`, `python`
- **Autonomy / Recovery:** `bounded` / `durable`
- **Example Reference:** [Bank support agent](https://github.com/pydantic/pydantic-ai/blob/main/examples/pydantic_ai_examples/bank_support.py)
- **Description:** Type-safe Python agents with Pydantic I/O; multi-provider, MCP, Logfire observability, and human-in-the-loop.

### 8. E2B (`e2b-dev/E2B`)
- **Repo URL:** https://github.com/e2b-dev/E2B
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (sandbox API, code execution)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 15,392
- **Tags:** `sandbox`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Claude Code in sandbox](https://github.com/e2b-dev/e2b-cookbook/tree/main/examples/anthropic-claude-code-in-sandbox-python)
- **Description:** Firecracker sandboxes for executing agent-generated code; the hosted isolation layer many tool-calling demos use instead of running arbitrary LLM output on your laptop.

### 9. strands-agents (`strands-agents/harness-sdk`)
- **Repo URL:** https://github.com/strands-agents/harness-sdk
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (decorators, MCP, minimal code)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 9,573
- **Tags:** `mcp`, `multi-agent`, `typed`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [First agent tutorial](https://github.com/strands-agents/samples/tree/main/python/01-learn/01-first-agent)
- **Description:** Model-driven Python SDK; decorators for tools, native MCP, multi-agent; "minimal code" without sacrificing provider choice.

### 10. Steel (`steel-dev/steel-browser`)
- **Repo URL:** https://github.com/steel-dev/steel-browser
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (browser sessions API, self-hostable)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 8,159
- **Tags:** `memory`, `browser`, `local`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Sessions API docs](https://docs.steel.dev)
- **Description:** Open-source browser API for agents: cloud or self-hosted Chrome sessions with stealth, residential proxies, CAPTCHA solving, and persistent profiles. The only open-source core in the hosted browser-infrastructure lane (Browserbase and Hyperbrowser are closed).

### 11. Cloudflare Agents (`cloudflare/agents`)
- **Repo URL:** https://github.com/cloudflare/agents
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (Durable Objects, stateful)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 6,337
- **Tags:** `memory`, `typescript`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [SDK playground app](https://github.com/cloudflare/agents/tree/main/examples/playground)
- **Description:** Persistent, stateful agents on Durable Objects: state, websockets, scheduling, and AI chat baked in. The serverless answer to "where does the agent live?"

### 12. Agent Sandbox (`kubernetes-sigs/agent-sandbox`)
- **Repo URL:** https://github.com/kubernetes-sigs/agent-sandbox
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (Kubernetes resource, warm pools)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 5,018
- **Tags:** `memory`, `sandbox`, `local`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Sandbox resource quickstart](https://github.com/kubernetes-sigs/agent-sandbox#readme)
- **Description:** Kubernetes-native sandbox primitive for agent runtimes: a Sandbox resource plus warm pools and claims for fast-start, isolated, stateful workloads. The self-hosted answer to hosted sandbox APIs, from the Kubernetes SIGs org.

### 13. openai-agents-js (`openai/openai-agents-js`)
- **Repo URL:** https://github.com/openai/openai-agents-js
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (handoffs, guardrails, voice)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 4,170
- **Tags:** `multi-agent`, `voice`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Financial research agent](https://github.com/openai/openai-agents-js/tree/main/examples/financial-research-agent)
- **Description:** Official OpenAI Agents SDK for Node/TS: handoffs, guardrails, voice; the JS counterpart to openai-agents-python.

### 14. open-harness (`MaxGfeller/open-harness`)
- **Repo URL:** https://github.com/MaxGfeller/open-harness
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (streaming, tools, subagents)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 629
- **Tags:** `mcp`, `multi-agent`, `typescript`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Terminal CLI agent](https://github.com/MaxGfeller/open-harness/tree/main/examples/cli)
- **Description:** TypeScript Agent class on Vercel AI SDK; streaming events, filesystem/bash tools, MCP, and subagent delegation.

### 15. Community-curated agent lists (`awelist/awesome-ai-agents`)
- **Repo URL:** https://github.com/awelist/awesome-ai-agents
- **Category:** `libraries-sdks` (Libraries and SDKs)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (curated lists)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 19
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Frameworks section](https://github.com/awelist/awesome-ai-agents#frameworks)
- **Description:** Broader directories: e.g. [brandonhimpfen/awesome-ai-agents](https://github.com/brandonhimpfen/awesome-ai-agents), [axioma-ai-labs/awesome-ai-agent-frameworks](https://github.com/axioma-ai-labs/awesome-ai-agent-frameworks), [mb-mal/awesome-ai-agents-frameworks](https://github.com/mb-mal/awesome-ai-agents-frameworks)—differ by scope and update cadence.
