# Batch Manifest: `02-coding-agent-products-p2`

- **Batch Name:** `02-coding-agent-products-p2`
- **Category:** `coding-agent-products` — Coding agent products (IDEs, CLIs, full suites) (Part 2 of 2)
- **Category Scope:** Turnkey coding agents you install and run: IDE extensions, terminal CLIs, Dockerized workspaces. Each entry notes which part is the harness (the agent loop, tool wiring, approval model) versus the UI shell (VS Code extension, TUI, browser client).
- **Project Count:** 16
- **Stars Range:** 28,415 – 69 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 24 | **Kilo Code** | [`Kilo-Org/kilocode`](https://github.com/Kilo-Org/kilocode) | slightly complex | unknown | TypeScript/JavaScript | 28,415 | `mcp`, `cli`, `ide`, `typescript` |
| 2 | 25 | **Roo Code** *(archived 2026-07-03)* | [`RooCodeInc/Roo-Code`](https://github.com/RooCodeInc/Roo-Code) | slightly complex | open-source | TypeScript/JavaScript | 24,217 | `mcp`, `workflow`, `ide`, `typescript` |
| 3 | 26 | **jcode** | [`1jehuang/jcode`](https://github.com/1jehuang/jcode) | slightly complex | unknown | Rust | 24,175 | `mcp`, `memory`, `provider-agnostic`, `cli`, `rust` |
| 4 | 27 | **Prime Agent** | [`PrimeIntellect-ai/prime-agent`](https://github.com/PrimeIntellect-ai/prime-agent) | slightly complex | open-source | TypeScript/JavaScript | 23,333 | `memory`, `multi-agent`, `cli`, `typescript` |
| 5 | 28 | **Orchestrator** | [`OrchestratorInc/agent-orchestrator`](https://github.com/OrchestratorInc/agent-orchestrator) | slightly complex | open-source | unspecified | 16,234 | `cli` |
| 6 | 29 | **eigent** | [`eigent-ai/eigent`](https://github.com/eigent-ai/eigent) | complex | unknown | unspecified | 16,075 | `multi-agent`, `local` |
| 7 | 30 | **cc-haha** | [`NanmiCoder/cc-haha`](https://github.com/NanmiCoder/cc-haha) | complex | unknown | TypeScript/JavaScript | 15,936 | `memory`, `multi-agent`, `typescript` |
| 8 | 31 | **Empryo** | [`proxysoul/Empryo`](https://github.com/proxysoul/Empryo) | slightly complex | restricted (BUSL-1.1) | TypeScript/JavaScript | 1,715 | `workflow`, `cli`, `typescript` |
| 9 | 32 | **Tianshu Harness** | [`Primordial-Order/Tianshu-harness`](https://github.com/Primordial-Order/Tianshu-harness) | slightly complex | open-source | TypeScript/JavaScript | 1,430 | `cli`, `ide`, `tui`, `typescript` |
| 10 | 33 | **AgentBox** | [`madarco/agentbox`](https://github.com/madarco/agentbox) | slightly complex | open-source | TypeScript/JavaScript | 617 | `sandbox`, `typescript` |
| 11 | 34 | **claw-code-agent** | [`HarnessLab/claw-code-agent`](https://github.com/HarnessLab/claw-code-agent) | slightly complex | unknown | Python, Rust, TypeScript/JavaScript | 553 | `mcp`, `rust`, `python`, `typescript` |
| 12 | 35 | **Proliferate** | [`proliferate-ai/proliferate`](https://github.com/proliferate-ai/proliferate) | complex | open-source | TypeScript/JavaScript | 520 | `multi-agent`, `sandbox`, `ide`, `typescript` |
| 13 | 36 | **rpi** | [`bigfish1913/pi-rust`](https://github.com/bigfish1913/pi-rust) | slightly complex | open-source | Rust | 460 | `memory`, `provider-agnostic`, `cli`, `tui`, `rust` |
| 14 | 37 | **Orbi** | [`orbi-build/orbi`](https://github.com/orbi-build/orbi) | slightly complex | open-source | Python | 275 | `python` |
| 15 | 38 | **intentic** | [`intentic/intentic`](https://github.com/intentic/intentic) | slightly complex | open-source | unspecified | 119 | `mcp`, `browser`, `sandbox` |
| 16 | 39 | **YYLO** | [`yylo-dev/yylo`](https://github.com/yylo-dev/yylo) | slightly complex | open-source | TypeScript/JavaScript | 69 | `multi-agent`, `typescript` |

## Project Details

### 1. Kilo Code (`Kilo-Org/kilocode`)
- **Repo URL:** https://github.com/Kilo-Org/kilocode
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (IDE extension + CLI, MCP)
- **License Status:** `unknown`
- **Language:** TypeScript/JavaScript
- **Stars:** 28,415
- **Tags:** `mcp`, `cli`, `ide`, `typescript`
- **Autonomy / Recovery:** `step-gated` / `resumable`
- **Example Reference:** [Project README](https://github.com/Kilo-Org/kilocode#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** VS Code extension and CLI in the Cline/Roo-Code lineage — a natural pick now that Roo-Code is archived upstream. The **harness** is an approval-gated autonomous-mode loop with a provider/tool marketplace; the IDE is the shell.

### 2. Roo Code (`RooCodeInc/Roo-Code`)
- **Repo URL:** https://github.com/RooCodeInc/Roo-Code
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (IDE extension, MCP-first)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 24,217
- **Tags:** `mcp`, `workflow`, `ide`, `typescript`
- **Autonomy / Recovery:** `step-gated` / `resumable`
- **Archived:** Yes (`2026-07-03`)
- **Example Reference:** [Custom modes guide](https://docs.roocode.com/features/custom-modes)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** VS Code/Cursor extension in the Cline lineage. The **harness** is the approval-gated agent with custom modes and a strong MCP story; the IDE is the UI. Popular community fork when you want that workflow without the upstream extension.

### 3. jcode (`1jehuang/jcode`)
- **Repo URL:** https://github.com/1jehuang/jcode
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (terminal agent, low-memory)
- **License Status:** `unknown`
- **Language:** Rust
- **Stars:** 24,175
- **Tags:** `mcp`, `memory`, `provider-agnostic`, `cli`, `rust`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/1jehuang/jcode#readme)
- **Description:** Rust terminal coding agent pitched as the most RAM-efficient **harness** in its class; MCP support, multi-provider (Claude/OpenAI).

### 4. Prime Agent (`PrimeIntellect-ai/prime-agent`)
- **Repo URL:** https://github.com/PrimeIntellect-ai/prime-agent
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (terminal agent, daemon sessions, RLM + Continual Harness)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 23,333
- **Tags:** `memory`, `multi-agent`, `cli`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [YC Paper Club talk (18:00)](https://www.youtube.com/watch?v=n9xKblqyQ28&t=1080s)
- **Description:** Prime Intellect's self-improving coding and research agent. The **harness** is a recursive language model loop (context as a variable, sub-agents as function calls inside a persistent IPython REPL) plus a Continual Harness that lets the agent create, read, update, and delete its own prompts, skills, memory, and sub-agents mid-run; daemon-backed sessions survive a closed terminal, and autonomous mode runs on turn, token, and time budgets. 95.5% on ARC-AGI-3 with Opus 5; the terminal UI is the shell.

### 5. Orchestrator (`OrchestratorInc/agent-orchestrator`)
- **Repo URL:** https://github.com/OrchestratorInc/agent-orchestrator
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (worktree-per-worker fleet supervisor)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 16,234
- **Tags:** `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/OrchestratorInc/agent-orchestrator#readme)
- **Description:** Supervises fleets of existing coding agents (Claude Code, Codex, and others) from task to merged PR: an orchestrator agent splits the work and starts one worker per piece, each in its own git worktree. The **harness** contribution is the feedback layer that routes failed CI checks, review comments, and merge conflicts back to the worker that owns the PR; the desktop and mobile apps are the shell, and each agent CLI still owns its loop.

### 6. eigent (`eigent-ai/eigent`)
- **Repo URL:** https://github.com/eigent-ai/eigent
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `complex` (rank 4/4) — complex (desktop multi-agent workspace — product suite)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 16,075
- **Tags:** `multi-agent`, `local`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/eigent-ai/eigent#readme)
- **Description:** Open-source desktop **harness** positioned as a local, free alternative to Claude Cowork and Codex: multi-agent workspace orchestration in a self-hosted app rather than a hosted product.

### 7. cc-haha (`NanmiCoder/cc-haha`)
- **Repo URL:** https://github.com/NanmiCoder/cc-haha
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `complex` (rank 4/4) — complex (desktop workspace, multi-agent — product suite)
- **License Status:** `unknown`
- **Language:** TypeScript/JavaScript
- **Stars:** 15,936
- **Tags:** `memory`, `multi-agent`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/NanmiCoder/cc-haha#readme)
- **Description:** Local-first desktop workspace **harness** for Claude Code and other agents: multi-agent sessions, Git worktrees, code diffs, a skill marketplace, and chat-app access (WeChat, Telegram, WhatsApp).

### 8. Empryo (`proxysoul/Empryo`)
- **Repo URL:** https://github.com/proxysoul/Empryo
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (repo map, AST/LSP symbol edits, any model)
- **License Status:** `restricted (BUSL-1.1)`
- **Language:** TypeScript/JavaScript
- **Stars:** 1,715
- **Tags:** `workflow`, `cli`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Repo map concept](https://empryo.com/docs/concepts/genome)
- **Description:** Coding agent for the desktop, the terminal, and CI. The **harness** builds a repo map before each task (tree-sitter symbols, import graph, git co-change), edits by symbol through AST and LSP, then runs typecheck, lint, and tests in the same turn. This repo holds the public SoulForge v2 core under BUSL-1.1; the current Empryo v3 app is developed privately under its own license.

### 9. Tianshu Harness (`Primordial-Order/Tianshu-harness`)
- **Repo URL:** https://github.com/Primordial-Order/Tianshu-harness
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (evidence-gated completion, task contracts, multi-surface)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 1,430
- **Tags:** `cli`, `ide`, `tui`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [English README](https://github.com/Primordial-Order/Tianshu-harness/blob/main/README.en.md)
- **Description:** TypeScript coding-agent runtime shared by a terminal TUI, a desktop app, and a VS Code extension. The **harness** keeps each task's goal, scope, and success criteria in a task contract outside the chat history, blocks a claim of done until tests, a diff, or a verification command back it, and takes a git checkpoint before each turn's first edit. The main README is Chinese; an English README is linked.

### 10. AgentBox (`madarco/agentbox`)
- **Repo URL:** https://github.com/madarco/agentbox
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (VM-per-agent sandbox, parallel fan-out)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 617
- **Tags:** `sandbox`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Parallel agents quick start](https://github.com/madarco/agentbox#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`none`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** Runs multiple coding agents in parallel, each in its own sandboxed VM, locally or in the cloud, from one command. The **harness** contribution is the VM-per-agent isolation and fleet fan-out layer; whichever agent runs inside owns the loop.

### 11. claw-code-agent (`HarnessLab/claw-code-agent`)
- **Repo URL:** https://github.com/HarnessLab/claw-code-agent
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (pure Python, plugin runtime)
- **License Status:** `unknown`
- **Language:** Python, Rust, TypeScript/JavaScript
- **Stars:** 553
- **Tags:** `mcp`, `rust`, `python`, `typescript`
- **Autonomy / Recovery:** `checkpoint-gated` / `none`
- **Example Reference:** [Quick Start guide](https://github.com/HarnessLab/claw-code-agent#-quick-start)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Python reimplementation of the Claude Code agent architecture with zero external dependencies; interactive chat, streaming, plugin runtime, nested agent delegation, cost tracking, MCP transport—portable harness without the Rust/TS toolchain.

### 12. Proliferate (`proliferate-ai/proliferate`)
- **Repo URL:** https://github.com/proliferate-ai/proliferate
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-agent workspace orchestration — product suite)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 520
- **Tags:** `multi-agent`, `sandbox`, `ide`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Product README](https://github.com/proliferate-ai/proliferate#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`strong`, lifecycle_hooks=`unknown`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open-code AI IDE for Claude Code, Codex, OpenCode, and more. The **harness** contribution is the workspace/session orchestration layer: run multiple coding agents in parallel, locally or in the cloud, with isolated workspaces, reusable workflows, and shared team context.

### 13. rpi (`bigfish1913/pi-rust`)
- **Repo URL:** https://github.com/bigfish1913/pi-rust
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (embeddable Rust runtime, terminal agent, native plugins)
- **License Status:** `open-source`
- **Language:** Rust
- **Stars:** 460
- **Tags:** `memory`, `provider-agnostic`, `cli`, `tui`, `rust`
- **Autonomy / Recovery:** `bounded` / `durable`
- **Example Reference:** [Offline embedded agent example](https://github.com/bigfish1913/pi-rust/tree/main/examples/minimal)
- **Description:** Rust coding-agent runtime that began as a reimplementation of Pi and now develops on its own. The embeddable **harness** owns a provider-agnostic streaming agent loop, tool execution, JSONL sessions that resume after a crash from the last committed frame, and a native plugin ABI; the terminal TUI is a shell over the same crates, and a deterministic offline provider covers tests.

### 14. Orbi (`orbi-build/orbi`)
- **Repo URL:** https://github.com/orbi-build/orbi
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (issue-driven runner, review gate, systemd/launchd timer)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 275
- **Tags:** `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [One issue to release, recorded](https://github.com/orbi-build/orbi#the-loop-in-35-seconds)
- **Description:** Self-hosted runner that takes a GitHub issue labeled `ai-ready` to a reviewed, merged pull request and a tagged release: each run gets its own branch and worktree, Pi writes the change, a separate review session checks it against the issue's acceptance criteria, and only the reviewed head merges. The **harness** contribution is the issue-to-release delivery and review gate on top of Pi; it does not own an agent loop.

### 15. intentic (`intentic/intentic`)
- **Repo URL:** https://github.com/intentic/intentic
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (container-per-agent workspace, plan + per-hunk review gates)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 119
- **Tags:** `mcp`, `browser`, `sandbox`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Live demo](https://intentic.dev/demo/)
- **Description:** Self-hosted workspace that runs each coding agent (Claude Code, Codex, Grok, Kimi Code, [redacted-ide], or any ACP agent through a bridge) in its own Docker container and git worktree, and keeps runs going after the browser closes. The **harness** contribution is the layer around the agent: a plan approval and a per-hunk diff review before a change lands, per-agent MCP servers, and automations that start an agent on a schedule, webhook, or event; whichever agent runs inside owns the loop.

### 16. YYLO (`yylo-dev/yylo`)
- **Repo URL:** https://github.com/yylo-dev/yylo
- **Category:** `coding-agent-products` (Coding agent products (IDEs, CLIs, full suites))
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (git-native task fleet, merge queue)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 69
- **Tags:** `multi-agent`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/yylo-dev/yylo#readme)
- **Description:** Command-line orchestrator for coding agents (drives Pi and Codex subagents): every task gets a dedicated branch/worktree and a typed lifecycle — read-only preflight, risk-scaled merge-queue review, release-readiness gates — with receipt-backed changes. The **harness** contribution is the git-native task/merge orchestration layer on top of whichever agent executes; not an agent loop itself.
