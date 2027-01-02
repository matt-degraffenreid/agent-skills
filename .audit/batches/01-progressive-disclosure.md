# Batch Manifest: `01-progressive-disclosure`

- **Batch Name:** `01-progressive-disclosure`
- **Category:** `progressive-disclosure` — Progressive disclosure harnesses (Full category)
- **Category Scope:** Formats, runtimes, and patterns that reveal context, tools, or instructions in layers—index first, details on demand—to control tokens and improve agent focus (the "map, not encyclopedia" principle).
- **Project Count:** 7
- **Stars Range:** 82,663 – 35 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 1 | **Headroom** | [`headroomlabs-ai/headroom`](https://github.com/headroomlabs-ai/headroom) | mostly simple | open-source | unspecified | 82,663 | `mcp`, `rag` |
| 2 | 2 | **context-mode** | [`mksglu/context-mode`](https://github.com/mksglu/context-mode) | mostly simple | restricted (Elastic-2.0) | unspecified | 44,832 | `mcp`, `memory`, `sandbox` |
| 3 | 3 | **awesome-cursorrules** | [`PatrickJS/awesome-cursorrules`](https://github.com/PatrickJS/awesome-cursorrules) | super simple | open-source | unspecified | 41,281 | `ide` |
| 4 | 4 | **agents.md** | [`agentsmd/agents.md`](https://github.com/agentsmd/agents.md) | super simple | open-source | TypeScript/JavaScript | 26,239 | `ide`, `typescript` |
| 5 | 5 | **MCP-Zero** | [`xfey/MCP-Zero`](https://github.com/xfey/MCP-Zero) | complex | open-source | unspecified | 519 | `tool-discovery` |
| 6 | 6 | **ToolGen** | [`Reason-Wang/ToolGen`](https://github.com/Reason-Wang/ToolGen) | complex | unknown | Python | 186 | `tool-discovery`, `python` |
| 7 | 7 | **ToolRAG** | [`antl3x/ToolRAG`](https://github.com/antl3x/ToolRAG) | mostly simple | open-source | unspecified | 35 | `mcp`, `tool-discovery` |

## Project Details

### 1. Headroom (`headroomlabs-ai/headroom`)
- **Repo URL:** https://github.com/headroomlabs-ai/headroom
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (compression library/proxy/MCP server)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 82,663
- **Tags:** `mcp`, `rag`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/headroomlabs-ai/headroom#readme)
- **Description:** Compresses tool outputs, logs, files, and RAG chunks with content-aware compressors before they reach the model—claimed 20% fewer tokens for coding agents and 60–95% fewer for JSON, same answers. Ships as a library, HTTP proxy, or MCP server, so it drops in front of whatever harness you already run.

### 2. context-mode (`mksglu/context-mode`)
- **Repo URL:** https://github.com/mksglu/context-mode
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (output sandboxing, cross-platform)
- **License Status:** `restricted (Elastic-2.0)`
- **Language:** unspecified
- **Stars:** 44,832
- **Tags:** `mcp`, `memory`, `sandbox`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/mksglu/context-mode#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** Context-window optimization layer that sandboxes tool output before it reaches the model (claimed 98% reduction) and persists session memory across 17 agent platforms via MCP and hooks—progressive disclosure applied to tool results, not just instructions.

### 3. awesome-cursorrules (`PatrickJS/awesome-cursorrules`)
- **Repo URL:** https://github.com/PatrickJS/awesome-cursorrules
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (content bundle)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 41,281
- **Tags:** `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [PyTorch cursorrules](https://github.com/PatrickJS/awesome-cursorrules/blob/main/rules/pytorch-scikit-learn-cursorrules-prompt-file.mdc)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`none`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Curated .cursorrules and skills that leverage Cursor's index-then-load model; the canonical collection for rules-as-progressive-disclosure in the IDE.

### 4. agents.md (`agentsmd/agents.md`)
- **Repo URL:** https://github.com/agentsmd/agents.md
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (format only)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 26,239
- **Tags:** `ide`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Self-hosting AGENTS.md](https://github.com/agentsmd/agents.md/blob/main/AGENTS.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`none`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open format for repo-scoped agent briefings; nested AGENTS.md files scope instructions per directory, so agents get a map of what exists and load only what's relevant. Read by 20+ tools including Codex, Cursor, and Copilot.

### 5. MCP-Zero (`xfey/MCP-Zero`)
- **Repo URL:** https://github.com/xfey/MCP-Zero
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (3k tools, full routing)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 519
- **Tags:** `tool-discovery`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [APIBank experiment](https://github.com/xfey/MCP-Zero/blob/master/MCP-zero/experiment_apibank.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`basic`, lifecycle_hooks=`unknown`, prompt_optimization=`none`, build_vs_buy=`build`
- **Description:** Active tool discovery for autonomous agents: model requests tools by requirement; hierarchical semantic routing over 308 servers / 2,797 tools with ~98% token reduction (APIBank).

### 6. ToolGen (`Reason-Wang/ToolGen`)
- **Repo URL:** https://github.com/Reason-Wang/ToolGen
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (47k+ tools)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 186
- **Tags:** `tool-discovery`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Full eval pipeline](https://github.com/Reason-Wang/ToolGen/blob/master/scripts/eval_full_pipeline.sh)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`basic`, lifecycle_hooks=`none`, prompt_optimization=`none`, build_vs_buy=`build`
- **Description:** ICLR 2025: unified tool retrieval and calling via generation; 47k+ tools without context stuffing—retrieval and invocation in one generative step.

### 7. ToolRAG (`antl3x/ToolRAG`)
- **Repo URL:** https://github.com/antl3x/ToolRAG
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (query-driven retrieval)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 35
- **Tags:** `mcp`, `tool-discovery`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [MCP server retrieval](https://github.com/antl3x/ToolRAG/blob/main/packages/%40antl3x-toolrag/README.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`basic`, lifecycle_hooks=`none`, prompt_optimization=`none`, build_vs_buy=`build`
- **Description:** Semantic tool retrieval for LLMs; serves only the tools the user query demands (MCP-compatible), unlimited tool sets with zero context penalty.
