# Batch Manifest: `07-plugins-mcp-cli`

- **Batch Name:** `07-plugins-mcp-cli`
- **Category:** `plugins-mcp-cli` — Plugins, MCPs, CLI tools (Full category)
- **Category Scope:** IDE plugins, concrete MCP servers, and CLI tools that give agents tools and context.
- **Project Count:** 18
- **Stars Range:** 93,237 – 1 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 130 | **MCP Servers** | [`modelcontextprotocol/servers`](https://github.com/modelcontextprotocol/servers) | mostly simple | open-source | TypeScript/JavaScript | 93,237 | `mcp`, `memory`, `typescript` |
| 2 | 131 | **Context7** | [`upstash/context7`](https://github.com/upstash/context7) | super simple | open-source | TypeScript/JavaScript | 67,021 | `mcp`, `training`, `typescript` |
| 3 | 132 | **chrome-devtools-mcp** | [`ChromeDevTools/chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp) | mostly simple | open-source | TypeScript/JavaScript | 64,849 | `mcp`, `browser`, `typescript` |
| 4 | 133 | **aider** | [`Aider-AI/aider`](https://github.com/Aider-AI/aider) | slightly complex | open-source | Python | 50,624 | `mcp`, `cli`, `python` |
| 5 | 134 | **Playwright MCP** | [`microsoft/playwright-mcp`](https://github.com/microsoft/playwright-mcp) | mostly simple | open-source | TypeScript/JavaScript | 41,528 | `mcp`, `vision`, `browser`, `typescript` |
| 6 | 135 | **continue** | [`continuedev/continue`](https://github.com/continuedev/continue) | complex | open-source | TypeScript/JavaScript | 36,742 | `ide`, `typescript` |
| 7 | 136 | **github-mcp-server** | [`github/github-mcp-server`](https://github.com/github/github-mcp-server) | slightly complex | open-source | unspecified | 35,591 | `mcp` |
| 8 | 137 | **MCP Python SDK** | [`modelcontextprotocol/python-sdk`](https://github.com/modelcontextprotocol/python-sdk) | mostly simple | open-source | Python | 25,281 | `mcp`, `python` |
| 9 | 138 | **MCP TypeScript SDK** | [`modelcontextprotocol/typescript-sdk`](https://github.com/modelcontextprotocol/typescript-sdk) | mostly simple | open-source | TypeScript/JavaScript | 14,008 | `mcp`, `typescript` |
| 10 | 139 | **MCP Inspector** | [`modelcontextprotocol/inspector`](https://github.com/modelcontextprotocol/inspector) | super simple | open-source | TypeScript/JavaScript | 11,572 | `mcp`, `typescript` |
| 11 | 140 | **MCP Registry** | [`modelcontextprotocol/registry`](https://github.com/modelcontextprotocol/registry) | slightly complex | open-source | unspecified | 7,607 | `mcp` |
| 12 | 141 | **Agent Governance Toolkit** | [`microsoft/agent-governance-toolkit`](https://github.com/microsoft/agent-governance-toolkit) | slightly complex | open-source | Python | 6,866 | `sandbox`, `python` |
| 13 | 142 | **mcp-context-forge** | [`IBM/mcp-context-forge`](https://github.com/IBM/mcp-context-forge) | complex | unknown | Python | 5,083 | `mcp`, `python` |
| 14 | 143 | **cocoindex-code** | [`cocoindex-io/cocoindex-code`](https://github.com/cocoindex-io/cocoindex-code) | mostly simple | unknown | unspecified | 3,025 | `mcp`, `cli` |
| 15 | 144 | **agent-vault** | [`Infisical/agent-vault`](https://github.com/Infisical/agent-vault) | mostly simple | unknown | unspecified | 2,670 | — |
| 16 | 145 | **puppeteer-real-browser-mcp** | [`withLinda/puppeteer-real-browser-mcp-server`](https://github.com/withLinda/puppeteer-real-browser-mcp-server) | mostly simple | unknown | TypeScript/JavaScript | 27 | `mcp`, `browser`, `typescript` |
| 17 | 146 | **Better-OpenCodeMCP** | [`ajhcs/Better-OpenCodeMCP`](https://github.com/ajhcs/Better-OpenCodeMCP) | mostly simple | open-source | TypeScript/JavaScript | 9 | `mcp`, `typescript` |
| 18 | 147 | **agentlog** | [`RyanAlberts/agentlog`](https://github.com/RyanAlberts/agentlog) | super simple | open-source | Python | 1 | `memory`, `cli`, `python` |

## Project Details

### 1. MCP Servers (`modelcontextprotocol/servers`)
- **Repo URL:** https://github.com/modelcontextprotocol/servers
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (reference servers)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 93,237
- **Tags:** `mcp`, `memory`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Server catalog](https://github.com/modelcontextprotocol/servers#readme)
- **Description:** The official reference collection of Model Context Protocol servers (filesystem, git, fetch, memory, time, and more)—the canonical, vetted toolset agents connect to, and the pattern every other MCP server is measured against.

### 2. Context7 (`upstash/context7`)
- **Repo URL:** https://github.com/upstash/context7
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (drop-in MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 67,021
- **Tags:** `mcp`, `training`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Docs](https://context7.com)
- **Description:** MCP server that injects up-to-date, version-specific library docs into an agent's context on demand; kills the stale-training-data hallucinations that plague codegen.

### 3. chrome-devtools-mcp (`ChromeDevTools/chrome-devtools-mcp`)
- **Repo URL:** https://github.com/ChromeDevTools/chrome-devtools-mcp
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (official browser-debug MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 64,849
- **Tags:** `mcp`, `browser`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/ChromeDevTools/chrome-devtools-mcp#readme)
- **Description:** Google's official Chrome DevTools MCP server: exposes console, network, and performance-trace inspection as tool calls agents can drive directly, instead of a human clicking through the DevTools panel.

### 4. aider (`Aider-AI/aider`)
- **Repo URL:** https://github.com/Aider-AI/aider
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (CLI, git-aware, MCP)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 50,624
- **Tags:** `mcp`, `cli`, `python`
- **Autonomy / Recovery:** `checkpoint-gated` / `resumable`
- **Example Reference:** [Repo map source](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py)
- **Description:** Git-aware CLI pair programmer; edits in-repo, supports multiple models and MCP so agents see version control and tools.

### 5. Playwright MCP (`microsoft/playwright-mcp`)
- **Repo URL:** https://github.com/microsoft/playwright-mcp
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (browser MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 41,528
- **Tags:** `mcp`, `vision`, `browser`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Setup & config](https://github.com/microsoft/playwright-mcp#readme)
- **Description:** Playwright's official MCP server: structured browser control (navigate, click, fill, extract) via the accessibility tree rather than screenshots, so web tasks stay fast and deterministic.

### 6. continue (`continuedev/continue`)
- **Repo URL:** https://github.com/continuedev/continue
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `complex` (rank 4/4) — complex (IDE extension, multi-editor — product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 36,742
- **Tags:** `ide`, `typescript`
- **Autonomy / Recovery:** `checkpoint-gated` / `resumable`
- **Example Reference:** [VS Code extension demos](https://github.com/continuedev/continue/blob/main/extensions/vscode/README.md)
- **Description:** Open-source IDE extension (VS Code, JetBrains); in-editor completion and chat with local or API models.

### 7. github-mcp-server (`github/github-mcp-server`)
- **Repo URL:** https://github.com/github/github-mcp-server
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (official GitHub MCP)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 35,591
- **Tags:** `mcp`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Remote server toolsets](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)
- **Description:** GitHub's official MCP server (Go): repos, issues, PRs, code search, Actions. Replaces the older community `cyanheads/github-mcp-server` as the canonical way to give agents GitHub access.

### 8. MCP Python SDK (`modelcontextprotocol/python-sdk`)
- **Repo URL:** https://github.com/modelcontextprotocol/python-sdk
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (SDK only)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 25,281
- **Tags:** `mcp`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Website fetcher server](https://github.com/modelcontextprotocol/python-sdk/blob/main/examples/servers/simple-tool/mcp_simple_tool/server.py)
- **Description:** Official SDK to build and consume MCP servers/clients in Python; stdio and SSE transports.

### 9. MCP TypeScript SDK (`modelcontextprotocol/typescript-sdk`)
- **Repo URL:** https://github.com/modelcontextprotocol/typescript-sdk
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (protocol reference)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 14,008
- **Tags:** `mcp`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Streamable HTTP server](https://github.com/modelcontextprotocol/typescript-sdk/blob/main/examples/server/src/simpleStreamableHttp.ts)
- **Description:** Official MCP implementation for Node/TS; reference for the protocol.

### 10. MCP Inspector (`modelcontextprotocol/inspector`)
- **Repo URL:** https://github.com/modelcontextprotocol/inspector
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (debug GUI)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 11,572
- **Tags:** `mcp`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Inspector UI walkthrough](https://github.com/modelcontextprotocol/inspector/blob/main/README.md)
- **Description:** GUI to test and debug MCP servers; inspect tools, resources, and prompts.

### 11. MCP Registry (`modelcontextprotocol/registry`)
- **Repo URL:** https://github.com/modelcontextprotocol/registry
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (official discovery layer)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 7,607
- **Tags:** `mcp`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Registry seed entries](https://github.com/modelcontextprotocol/registry/blob/main/data/seed.json)
- **Description:** Official, community-driven registry for MCP servers—the "app store" MCP clients use to discover servers. Maintained by Anthropic + ecosystem maintainers; v0.1 API frozen, production-grade.

### 12. Agent Governance Toolkit (`microsoft/agent-governance-toolkit`)
- **Repo URL:** https://github.com/microsoft/agent-governance-toolkit
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (policy engine, zero-trust, sandboxing)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 6,866
- **Tags:** `sandbox`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/microsoft/agent-governance-toolkit#readme)
- **Description:** Microsoft's policy-enforcement layer for autonomous agents: zero-trust identity, execution sandboxing, and OWASP Agentic Top-10 coverage sit in front of the agent loop as a **harness** security layer—the governance counterpart to Infisical's agent-vault.

### 13. mcp-context-forge (`IBM/mcp-context-forge`)
- **Repo URL:** https://github.com/IBM/mcp-context-forge
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `complex` (rank 4/4) — complex (gateway, federation, guardrails — product suite)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 5,083
- **Tags:** `mcp`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/IBM/mcp-context-forge#readme)
- **Description:** IBM's official AI gateway/registry/proxy that sits in front of any MCP, A2A, or REST/gRPC API: unified endpoint, centralized discovery, guardrails, and plugin support—the enterprise front door for **harness** tool calling. Graduated off the radar this cycle.

### 14. cocoindex-code (`cocoindex-io/cocoindex-code`)
- **Repo URL:** https://github.com/cocoindex-io/cocoindex-code
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (embedded CLI + MCP server)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 3,025
- **Tags:** `mcp`, `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/cocoindex-io/cocoindex-code#readme)
- **Description:** Embedded, tree-sitter/AST-based code-search CLI and MCP server that gives coding agents fast semantic lookups over a repo instead of grepping or re-reading whole files into context.

### 15. agent-vault (`Infisical/agent-vault`)
- **Repo URL:** https://github.com/Infisical/agent-vault
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (credential proxy)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 2,670
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/Infisical/agent-vault#readme)
- **Description:** Infisical's HTTP credential proxy that fronts secrets for Claude Code, OpenClaw, and other agent harnesses so the agent's tool calls never see raw credentials—a **harness** security layer, not an agent loop itself.

### 16. puppeteer-real-browser-mcp (`withLinda/puppeteer-real-browser-mcp-server`)
- **Repo URL:** https://github.com/withLinda/puppeteer-real-browser-mcp-server
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (real browser, anti-detect)
- **License Status:** `unknown`
- **Language:** TypeScript/JavaScript
- **Stars:** 27
- **Tags:** `mcp`, `browser`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [11 anti-detection tools](https://github.com/withLinda/puppeteer-real-browser-mcp-server/blob/main/README.md)
- **Description:** Puppeteer MCP with real-browser and anti-detection; for agents that need to drive sites that block headless.

### 17. Better-OpenCodeMCP (`ajhcs/Better-OpenCodeMCP`)
- **Repo URL:** https://github.com/ajhcs/Better-OpenCodeMCP
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (MCP server, model bridging)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 9
- **Tags:** `mcp`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [opencode delegate tool](https://github.com/ajhcs/Better-OpenCodeMCP/blob/main/src/tools/opencode.tool.ts)
- **Description:** MCP server for OpenCode/Crush: async task execution, model bridging (e.g. Claude→Gemini), process pooling.

### 18. agentlog (`RyanAlberts/agentlog`)
- **Repo URL:** https://github.com/RyanAlberts/agentlog
- **Category:** `plugins-mcp-cli` (Plugins, MCPs, CLI tools)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (one file, three commands)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1
- **Tags:** `memory`, `cli`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Sample decisions.jsonl](https://github.com/RyanAlberts/agentlog/blob/main/example-log/decisions.jsonl)
- **Description:** Persistent decision memory for any project: `remember`, `recall`, `reflect`. Single-file Python CLI that stores decisions as JSONL and uses Claude or Gemini to retrieve and synthesize patterns—Karpathy's LLM Wiki concept as a CLI.
