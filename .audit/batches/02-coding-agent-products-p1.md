# Batch Manifest: `02-coding-agent-products-p1`

- **Batch Name:** `02-coding-agent-products-p1`
- **Category:** `coding-agent-products` — Coding agent products (IDEs, CLIs, full suites) (Part 1 of 2)
- **Category Scope:** Turnkey coding agents you install and run: IDE extensions, terminal CLIs, Dockerized workspaces. Each entry notes which part is the harness (the agent loop, tool wiring, approval model) versus the UI shell (VS Code extension, TUI, browser client).
- **Project Count:** 16
- **Stars Range:** 301,109 – 28,430 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 8 | **DeepSeek Harness** | [`deepseek-ai/deepseek-harness`](https://github.com/deepseek-ai/deepseek-harness) | slightly complex | open-source | TypeScript/JavaScript | 301,109 | `browser`, `sandbox`, `typescript` |
| 2 | 9 | **opencode** | [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | slightly complex | open-source | TypeScript/JavaScript | 236,853 | `mcp`, `provider-agnostic`, `cli`, `tui`, `typescript` |
| 3 | 10 | **Codex** | [`openai/codex`](https://github.com/openai/codex) | slightly complex | open-source | unspecified | 140,282 | `sandbox`, `provider-agnostic`, `cli` |
| 4 | 11 | **pi** | [`earendil-works/pi`](https://github.com/earendil-works/pi) | slightly complex | unknown | Rust | 129,973 | `provider-agnostic`, `tui`, `rust` |
| 5 | 12 | **Gemini CLI** | [`google-gemini/gemini-cli`](https://github.com/google-gemini/gemini-cli) | slightly complex | open-source | TypeScript/JavaScript | 110,310 | `mcp`, `cli`, `typescript` |
| 6 | 13 | **OpenHands** | [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands) | complex | restricted ((multi-license)) | Python | 96,497 | `memory`, `browser`, `sandbox`, `python` |
| 7 | 14 | **Cline** | [`cline/cline`](https://github.com/cline/cline) | slightly complex | open-source | TypeScript/JavaScript | 72,394 | `ide`, `typescript` |
| 8 | 15 | **Open Interpreter** | [`openinterpreter/openinterpreter`](https://github.com/openinterpreter/openinterpreter) | mostly simple | open-source | Python | 69,129 | `cli`, `python` |
| 9 | 16 | **goose** | [`aaif-goose/goose`](https://github.com/aaif-goose/goose) | slightly complex | open-source | Rust | 58,277 | `mcp`, `rust` |
| 10 | 17 | **oh-my-pi** | [`can1357/oh-my-pi`](https://github.com/can1357/oh-my-pi) | slightly complex | open-source | Rust, Python | 42,074 | `browser`, `provider-agnostic`, `cli`, `ide`, `rust`, `python` |
| 11 | 18 | **Codewhale** | [`codewhale-hq/Codewhale`](https://github.com/codewhale-hq/Codewhale) | slightly complex | open-source | Rust | 41,313 | `mcp`, `sandbox`, `cli`, `tui`, `rust` |
| 12 | 19 | **qwen-code** | [`QwenLM/qwen-code`](https://github.com/QwenLM/qwen-code) | slightly complex | unknown | TypeScript/JavaScript | 31,617 | `sandbox`, `cli`, `typescript` |
| 13 | 20 | **crush** | [`charmbracelet/crush`](https://github.com/charmbracelet/crush) | slightly complex | restricted (FSL-1.1-MIT) | unspecified | 29,878 | `memory`, `cli`, `tui` |
| 14 | 21 | **vibe-kanban** | [`BloopAI/vibe-kanban`](https://github.com/BloopAI/vibe-kanban) | slightly complex | unknown | unspecified | 29,087 | — |
| 15 | 22 | **Symphony** | [`openai/symphony`](https://github.com/openai/symphony) | complex | unknown | unspecified | 28,699 | `sandbox` |
| 16 | 23 | **Grok Build** | [`xai-org/grok-build`](https://github.com/xai-org/grok-build) | slightly complex | open-source | Rust | 28,430 | `browser`, `cli`, `tui`, `rust` |

## Project Details

### 1. DeepSeek Harness (`deepseek-ai/deepseek-harness`)
- **Repo URL:** https://github.com/deepseek-ai/deepseek-harness
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (plugin-tree runtime, Web UI, headless, SDK)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 301,109
- **Tags:** `browser`, `sandbox`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Plugin architecture](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/architecture.md)
- **Description:** DeepSeek's official open-source agent **harness** (`dsh`), built so that everything is a plugin: the model adapter, tool registry, session log, sandbox and approval policy, and the agent loop itself are Cordis plugins you replace from configuration, and one plugin tree boots as a Web UI, a headless runner, a desktop app, an SDK server, or an ACP server. Developer preview, with breaking changes expected.

### 2. opencode (`anomalyco/opencode`)
- **Repo URL:** https://github.com/anomalyco/opencode
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-provider, plugins, MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 236,853
- **Tags:** `mcp`, `provider-agnostic`, `cli`, `tui`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Agent system page](https://opencode.ai/docs/agents/)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open-source terminal coding agent (formerly `sst/opencode`; transferred to anomalyco). The **harness** is a multi-provider tool-call loop (Claude, OpenAI, Gemini, local) with strong plugin and MCP support; the TUI is the shell. 100% OSS, very actively shipped.

### 3. Codex (`openai/codex`)
- **Repo URL:** https://github.com/openai/codex
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (reference CLI, sandboxed)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 140,282
- **Tags:** `sandbox`, `provider-agnostic`, `cli`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Sandboxing concept](https://developers.openai.com/codex/concepts/sandboxing)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** OpenAI's terminal coding agent. The **harness** is the sandboxed tool-call loop with multi-provider support; the CLI is the shell. Reference implementation for "official CLI that ships code."

### 4. pi (`earendil-works/pi`)
- **Repo URL:** https://github.com/earendil-works/pi
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-provider agent loop, TUI)
- **License Status:** `unknown`
- **Language:** Rust
- **Stars:** 129,973
- **Tags:** `provider-agnostic`, `tui`, `rust`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Project README](https://github.com/earendil-works/pi#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** The upstream AI agent toolkit behind this list's oh-my-pi fork: a unified multi-provider LLM API, agent loop, and TUI shell providing the **harness** that oh-my-pi's Rust rewrite builds on.

### 5. Gemini CLI (`google-gemini/gemini-cli`)
- **Repo URL:** https://github.com/google-gemini/gemini-cli
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (official CLI, plugins, MCP)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 110,310
- **Tags:** `mcp`, `cli`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [MCP server setup](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Google's first-party terminal agent for Gemini. The **harness** is the plugin/MCP tool-call loop; the terminal is the shell—Google's parallel to Claude Code / Codex, not just an API.

### 6. OpenHands (`OpenHands/OpenHands`)
- **Repo URL:** https://github.com/OpenHands/OpenHands
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `complex` (rank 4/4) — complex (Docker runtime, multi-surface agent — product suite)
- **License Status:** `restricted ((multi-license))`
- **Language:** Python
- **Stars:** 96,497
- **Tags:** `memory`, `browser`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Repository microagents](https://docs.all-hands.dev/usage/prompting/microagents-repo)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Dockerized software-engineering agent. The **harness** is the bash/editor/browser toolset with micro-agents and event-stream session bridging; Docker is the sandbox. Main OSS choice for teams self-hosting autonomous repo work.

### 7. Cline (`cline/cline`)
- **Repo URL:** https://github.com/cline/cline
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (plan-then-act, approval gates)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 72,394
- **Tags:** `ide`, `typescript`
- **Autonomy / Recovery:** `step-gated` / `resumable`
- **Example Reference:** [Plan & Act mode](https://docs.cline.bot/features/plan-and-act)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** VS Code extension whose **harness** is a plan-then-act loop with per-step human approval and cost transparency; the VS Code integration is the UI shell. Open-source counterweight to Cursor.

### 8. Open Interpreter (`openinterpreter/openinterpreter`)
- **Repo URL:** https://github.com/openinterpreter/openinterpreter
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (lean code-exec loop)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 69,129
- **Tags:** `cli`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Quick start](https://github.com/openinterpreter/openinterpreter#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Lightweight terminal coding agent oriented to open models (DeepSeek, Kimi, Qwen). The **harness** is a code-execution loop — the model writes code, the harness executes it with confirmation gates; the CLI is the shell. The original "let the LLM run code on my machine" project, reborn for open weights.

### 9. goose (`aaif-goose/goose`)
- **Repo URL:** https://github.com/aaif-goose/goose
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (extensions, MCP/ACP)
- **License Status:** `open-source`
- **Language:** Rust
- **Stars:** 58,277
- **Tags:** `mcp`, `rust`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Goose recipes guide](https://block.github.io/goose/docs/guides/recipes/)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Block-originated Rust agent, now stewarded by the Linux Foundation's Agentic AI Foundation (`aaif-goose/goose`). The **harness** is the MCP/ACP extension model with recipes and provider choice; there's no fixed UI slot—you bolt it into whatever shell you use.

### 10. oh-my-pi (`can1357/oh-my-pi`)
- **Repo URL:** https://github.com/can1357/oh-my-pi
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (terminal agent, LSP/DAP, multi-provider)
- **License Status:** `open-source`
- **Language:** Rust, Python
- **Stars:** 42,074
- **Tags:** `browser`, `provider-agnostic`, `cli`, `ide`, `rust`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [LSP wired into edits](https://github.com/can1357/oh-my-pi/blob/main/docs/lsp-config.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Terminal coding agent (fork of Pi) that wires the IDE into the **harness**: hash-anchored edits, a 32-tool loop tuned per-model, LSP rename/references/diagnostics on every write, a real DAP debugger (lldb/dlv/debugpy), long-lived Python + Bun execution kernels that call back into the agent's tools, browser control, and 40+ providers (Claude/OpenAI/Gemini/local). ~55k-line Rust core.

### 11. Codewhale (`codewhale-hq/Codewhale`)
- **Repo URL:** https://github.com/codewhale-hq/Codewhale
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (Rust CLI, any model, permission modes, MCP)
- **License Status:** `open-source`
- **Language:** Rust
- **Stars:** 41,313
- **Tags:** `mcp`, `sandbox`, `cli`, `tui`, `rust`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Modes and permissions](https://github.com/codewhale-hq/Codewhale/blob/main/docs/MODES.md)
- **Description:** Open-source Rust terminal coding agent for any model (40+ providers, local models included). The **harness** pairs a goal-driven work loop with permission modes (Ask, Auto-Review by a reviewer model, Full Access) and an optional workspace-write sandbox, and `/receipts` lists every file it changed, command it ran, and web or MCP call it made; the TUI is the shell.

### 12. qwen-code (`QwenLM/qwen-code`)
- **Repo URL:** https://github.com/QwenLM/qwen-code
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (official CLI, Gemini-CLI fork)
- **License Status:** `unknown`
- **Language:** TypeScript/JavaScript
- **Stars:** 31,617
- **Tags:** `sandbox`, `cli`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Project README](https://github.com/QwenLM/qwen-code#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Alibaba's official terminal coding agent, forked from Gemini CLI's agent loop and retuned for Qwen models. The **harness** is the same sandboxed tool-call loop as its upstream; the terminal is the shell.

### 13. crush (`charmbracelet/crush`)
- **Repo URL:** https://github.com/charmbracelet/crush
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (terminal agent, TUI)
- **License Status:** `restricted (FSL-1.1-MIT)`
- **Language:** unspecified
- **Stars:** 29,878
- **Tags:** `memory`, `cli`, `tui`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Crush launch post](https://charm.land/blog/crush-comes-home/)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Charm's terminal coding agent (Charm's fork of the original OpenCode). The **harness** is the tool-calling loop with session persistence; the Bubble Tea TUI is the shell.

### 14. vibe-kanban (`BloopAI/vibe-kanban`)
- **Repo URL:** https://github.com/BloopAI/vibe-kanban
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (task-fleet manager)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 29,087
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/BloopAI/vibe-kanban#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** Kanban-style fleet manager for running Claude Code, Codex, or any coding agent across many tasks at once. The **harness** contribution is the task-queue/review layer on top of whichever agent executes; not an agent loop itself.

### 15. Symphony (`openai/symphony`)
- **Repo URL:** https://github.com/openai/symphony
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `complex` (rank 4/4) — complex (parallel isolated runs — product suite)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 28,699
- **Tags:** `sandbox`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Project README](https://github.com/openai/symphony#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`none`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** OpenAI's harness for fanning a task out into many isolated, autonomous coding-agent implementation runs and surfacing the ones that pass, so a team manages outcomes instead of supervising each session.

### 16. Grok Build (`xai-org/grok-build`)
- **Repo URL:** https://github.com/xai-org/grok-build
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (official CLI, Rust runtime, headless and ACP)
- **License Status:** `open-source`
- **Language:** Rust
- **Stars:** 28,430
- **Tags:** `browser`, `cli`, `tui`, `rust`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Project README](https://github.com/xai-org/grok-build#readme)
- **Description:** SpaceXAI's terminal coding agent. The **harness** is a Rust agent runtime that edits files, runs shell commands, searches the web, and keeps workspace checkpoints; it runs in a full-screen TUI, headless for scripts and CI, or inside editors over the Agent Client Protocol. The public repo is synced from the company monorepo.
