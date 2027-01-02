# Batch Manifest: `03-coding-harness-configs`

- **Batch Name:** `03-coding-harness-configs`
- **Category:** `coding-harness-configs` — Coding harness configs and SDKs (Full category)
- **Category Scope:** Skill packs, slash-command libraries, meta-prompting frameworks, and official SDKs that give you the harness (the agent loop, planning, memory, hooks) without bundling a specific IDE or CLI shell.
- **Project Count:** 20
- **Stars Range:** 344,450 – 13 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 40 | **superpowers** | [`obra/superpowers`](https://github.com/obra/superpowers) | complex | open-source | unspecified | 344,450 | `memory`, `cli`, `ide` |
| 2 | 41 | **Anthropic Skills** | [`anthropics/skills`](https://github.com/anthropics/skills) | mostly simple | restricted (Anthropic terms) | unspecified | 212,765 | — |
| 3 | 42 | **GStack** | [`garrytan/gstack`](https://github.com/garrytan/gstack) | slightly complex | open-source | TypeScript/JavaScript | 146,045 | `typescript` |
| 4 | 43 | **addyosmani/agent-skills** | [`addyosmani/agent-skills`](https://github.com/addyosmani/agent-skills) | mostly simple | open-source | unspecified | 126,988 | `workflow`, `ide` |
| 5 | 44 | **oh-my-openagent** | [`code-yeongyu/oh-my-openagent`](https://github.com/code-yeongyu/oh-my-openagent) | slightly complex | unknown | TypeScript/JavaScript | 71,649 | `tui`, `typescript` |
| 6 | 45 | **awesome-claude-code** | [`hesreallyhim/awesome-claude-code`](https://github.com/hesreallyhim/awesome-claude-code) | super simple | unknown | unspecified | 60,887 | — |
| 7 | 46 | **wshobson/agents** | [`wshobson/agents`](https://github.com/wshobson/agents) | super simple | open-source | unspecified | 44,170 | `multi-agent`, `cli`, `ide` |
| 8 | 47 | **planning-with-files** | [`OthmanAdi/planning-with-files`](https://github.com/OthmanAdi/planning-with-files) | mostly simple | unknown | unspecified | 28,825 | `memory` |
| 9 | 48 | **SWE-agent** | [`SWE-agent/SWE-agent`](https://github.com/SWE-agent/SWE-agent) | slightly complex | open-source | Python | 21,046 | `memory`, `evals`, `python` |
| 10 | 49 | **get-shit-done** | [`open-gsd/gsd-core`](https://github.com/open-gsd/gsd-core) | mostly simple | open-source | Python | 12,656 | `cli`, `python` |
| 11 | 50 | **Claude Agent SDK** | [`anthropics/claude-agent-sdk-python`](https://github.com/anthropics/claude-agent-sdk-python) | complex | open-source | Python, TypeScript/JavaScript | 8,882 | `mcp`, `memory`, `python`, `typescript` |
| 12 | 51 | **agents-cli** | [`google/agents-cli`](https://github.com/google/agents-cli) | mostly simple | unknown | unspecified | 6,655 | `evals`, `cli` |
| 13 | 52 | **Ouroboros (Q00)** | [`Q00/ouroboros`](https://github.com/Q00/ouroboros) | slightly complex | open-source | Python | 6,463 | `mcp`, `cli`, `python` |
| 14 | 53 | **skillhub** | [`iflytek/skillhub`](https://github.com/iflytek/skillhub) | mostly simple | unknown | unspecified | 5,620 | `local`, `cli`, `ide` |
| 15 | 54 | **Meta-Harness** | [`stanford-iris-lab/meta-harness`](https://github.com/stanford-iris-lab/meta-harness) | slightly complex | unknown | unspecified | 1,927 | — |
| 16 | 55 | **AI-Driven Dev** | [`ai-driven-dev/framework`](https://github.com/ai-driven-dev/framework) | mostly simple | unknown | unspecified | 614 | `cli`, `ide` |
| 17 | 56 | **RepoMaster** | [`QuantaAlpha/RepoMaster`](https://github.com/QuantaAlpha/RepoMaster) | slightly complex | unknown | Python | 561 | `workflow`, `python` |
| 18 | 57 | **AutoHarness** | [`aiming-lab/AutoHarness`](https://github.com/aiming-lab/AutoHarness) | super simple | open-source | Python | 476 | `memory`, `multi-agent`, `provider-agnostic`, `python` |
| 19 | 58 | **LoopTroop** | [`looptroop-ai/LoopTroop`](https://github.com/looptroop-ai/LoopTroop) | mostly simple | open-source | TypeScript/JavaScript | 189 | `typescript` |
| 20 | 59 | **pmstack** | [`RyanAlberts/pmstack`](https://github.com/RyanAlberts/pmstack) | super simple | open-source | unspecified | 13 | `evals` |

## Project Details

### 1. superpowers (`obra/superpowers`)
- **Repo URL:** https://github.com/obra/superpowers
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-IDE skill stack — product suite)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 344,450
- **Tags:** `memory`, `cli`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [TDD skill](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Performance-oriented harness pack for Claude Code and 13 other harnesses (Codex, Cursor, OpenCode, Gemini CLI, more): skills, instincts, memory, security, research-first workflows. Treats harness engineering itself as the performance lever.

### 2. Anthropic Skills (`anthropics/skills`)
- **Repo URL:** https://github.com/anthropics/skills
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (official skills format)
- **License Status:** `restricted (Anthropic terms)`
- **Language:** unspecified
- **Stars:** 212,765
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [docx skill](https://github.com/anthropics/skills/blob/main/skills/docx/SKILL.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`none`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Anthropic's official Agent Skills repository: SKILL.md-based folders (instructions, scripts, resources) Claude dynamically loads on Claude Code, Claude.ai, and the API. The reference for progressive-disclosure skill packs in 2026.

### 3. GStack (`garrytan/gstack`)
- **Repo URL:** https://github.com/garrytan/gstack
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (multi-role slash-command harness)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 146,045
- **Tags:** `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [/ship SKILL.md](https://github.com/garrytan/gstack/blob/main/ship/SKILL.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Garry Tan's Claude Code skill stack: 23 slash-command modes (CEO/eng/design review, QA, ship, browse, retro, …) that structure one assistant as a virtual engineering team. Daily driver while running YC.

### 4. addyosmani/agent-skills (`addyosmani/agent-skills`)
- **Repo URL:** https://github.com/addyosmani/agent-skills
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (skills bundle, cross-agent)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 126,988
- **Tags:** `workflow`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/addyosmani/agent-skills#readme)
- **Description:** Addy Osmani's production-grade skill pack: 24 engineering skills and 4 specialist agent personas that encode senior-dev workflows (spec through deploy) across 70+ coding agents including Claude Code, Cursor, and Copilot. The **harness** contribution is the skill/workflow layer, not a new agent loop.

### 5. oh-my-openagent (`code-yeongyu/oh-my-openagent`)
- **Repo URL:** https://github.com/code-yeongyu/oh-my-openagent
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (config + orchestration over OpenCode)
- **License Status:** `unknown`
- **Language:** TypeScript/JavaScript
- **Stars:** 71,649
- **Tags:** `tui`, `typescript`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Project README](https://github.com/code-yeongyu/oh-my-openagent#readme)
- **Description:** Orchestration layer over OpenCode: multi-model agent roles, skills, and an ultrawork ("ulw") keyword that fans a prompt into planned, parallel agent runs. The **harness** contribution is the role/skill pipeline; OpenCode's TUI is the shell.

### 6. awesome-claude-code (`hesreallyhim/awesome-claude-code`)
- **Repo URL:** https://github.com/hesreallyhim/awesome-claude-code
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (curated resource index)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 60,887
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/hesreallyhim/awesome-claude-code#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`none`, lifecycle_hooks=`none`, prompt_optimization=`none`, build_vs_buy=`build`
- **Description:** Large community-curated index of Claude Code skills, slash commands, status lines, and plugins—resources for extending the harness, not a harness itself, but the most-followed catalog of the genre.

### 7. wshobson/agents (`wshobson/agents`)
- **Repo URL:** https://github.com/wshobson/agents
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (drop-in agent packs)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 44,170
- **Tags:** `multi-agent`, `cli`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Agent catalog](https://github.com/wshobson/agents#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`basic`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Cross-harness marketplace of drop-in subagents and skills for Claude Code, Codex CLI, Cursor, OpenCode, and Copilot; specialized, production-ready agent definitions you install rather than hand-write.

### 8. planning-with-files (`OthmanAdi/planning-with-files`)
- **Repo URL:** https://github.com/OthmanAdi/planning-with-files
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (skill, file-based state)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 28,825
- **Tags:** `memory`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/OthmanAdi/planning-with-files#readme)
- **Description:** Skill for persistent, file-based planning across long-running coding-agent sessions: crash-proof markdown plans, session recovery after `/clear`/compaction, and a deterministic completion gate—Manus-style planning as a drop-in **harness** layer via the Agent Skills standard.

### 9. SWE-agent (`SWE-agent/SWE-agent`)
- **Repo URL:** https://github.com/SWE-agent/SWE-agent
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (SWE-bench pairing, stateful edits)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 21,046
- **Tags:** `memory`, `evals`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Default agent config](https://github.com/SWE-agent/SWE-agent/blob/main/config/default.yaml)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`strong`, context_memory=`basic`, lifecycle_hooks=`none`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** LM-driven harness built for SWE-bench: edit state, command execution, and issue-focused loop—the reference agent stack next to the benchmark itself.

### 10. get-shit-done (`open-gsd/gsd-core`)
- **Repo URL:** https://github.com/open-gsd/gsd-core
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (meta-prompting, you own stack)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 12,656
- **Tags:** `cli`, `python`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [gsd:ship command](https://github.com/open-gsd/gsd-core/blob/next/commands/gsd/ship.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Goal-backward planning and wave-based execution over fresh context windows; avoids context rot by design. Python/JS meta-prompting for Claude Code, OpenCode, Gemini CLI.

### 11. Claude Agent SDK (`anthropics/claude-agent-sdk-python`)
- **Repo URL:** https://github.com/anthropics/claude-agent-sdk-python
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `complex` (rank 4/4) — complex (full SDK, session bridging — product suite)
- **License Status:** `open-source`
- **Language:** Python, TypeScript/JavaScript
- **Stars:** 8,882
- **Tags:** `mcp`, `memory`, `python`, `typescript`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Research agent demo](https://github.com/anthropics/claude-agent-sdk-demos/blob/main/research-agent/research_agent/agent.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`full`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Official Anthropic SDK (Python + [TypeScript](https://github.com/anthropics/claude-agent-sdk-typescript), [demos](https://github.com/anthropics/claude-agent-sdk-demos), [quickstarts](https://github.com/anthropics/claude-quickstarts)): built-in tools, MCP, long-running coding agents with session bridging.

### 12. agents-cli (`google/agents-cli`)
- **Repo URL:** https://github.com/google/agents-cli
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (skills/CLI layer, no new runtime)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 6,655
- **Tags:** `evals`, `cli`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/google/agents-cli#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`unknown`, lifecycle_hooks=`unknown`, prompt_optimization=`native`, build_vs_buy=`build`
- **Description:** Google's official CLI and skill pack that layers agent-creation, evaluation, and deployment skills on top of whatever coding assistant you already run, rather than shipping its own agent loop—the **harness** as a config/skills add-on, not a new runtime.

### 13. Ouroboros (Q00) (`Q00/ouroboros`)
- **Repo URL:** https://github.com/Q00/ouroboros
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (MCP server, spec, run, evaluate, evolve loop)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 6,463
- **Tags:** `mcp`, `cli`, `python`
- **Autonomy / Recovery:** `headless` / `durable`
- **Example Reference:** [Project README](https://github.com/Q00/ouroboros#readme)
- **Description:** Spec-first layer that wraps an existing coding agent (Claude Code, Codex CLI, OpenCode, and ten more runtime families) instead of replacing it. The **harness** pins an acceptance spec before the run and checks it afterwards itself, keeps verify commands and expected outputs out of the worker's contract so the agent is asked for the outcome rather than handed the test, and runs its evolution loop unattended, with lineage kept in an event store that survives restarts.

### 14. skillhub (`iflytek/skillhub`)
- **Repo URL:** https://github.com/iflytek/skillhub
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (skill registry/governance)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 5,620
- **Tags:** `local`, `cli`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/iflytek/skillhub#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`none`, lifecycle_hooks=`none`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** iFlytek's self-hosted registry for publishing, versioning, and governing agent skill packages—the **harness** config layer treated as an enterprise artifact store rather than a CLI or IDE shell.

### 15. Meta-Harness (`stanford-iris-lab/meta-harness`)
- **Repo URL:** https://github.com/stanford-iris-lab/meta-harness
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (research reference implementation)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 1,927
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/stanford-iris-lab/meta-harness#readme)
- **Description:** Reference implementation from the Meta-Harness paper: an academic testbed for harness-engineering research, not a product—useful as a citation-grade baseline rather than something you'd run in production.

### 16. AI-Driven Dev (`ai-driven-dev/framework`)
- **Repo URL:** https://github.com/ai-driven-dev/framework
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (skills + hooks pack, spec-to-PR orchestrator)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 614
- **Tags:** `cli`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Guides](https://github.com/ai-driven-dev/framework/blob/main/docs/GUIDES.md)
- **Description:** Skills, agents, and hooks installed natively into nine coding tools (Claude Code, Cursor, Copilot, OpenCode, Kilo Code, Codex, [redacted-ide] CLI, Kiro, Kimi Code CLI). The **harness** contribution is an orchestrator that runs spec, plan, implement, independent review, and draft PR in order with optional human approval gates, plus turn-end hooks that check the spec and review files; each tool still owns its loop.

### 17. RepoMaster (`QuantaAlpha/RepoMaster`)
- **Repo URL:** https://github.com/QuantaAlpha/RepoMaster
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (graph-based exploration)
- **License Status:** `unknown`
- **Language:** Python
- **Stars:** 561
- **Tags:** `workflow`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [PDF-parse case study](https://github.com/QuantaAlpha/RepoMaster/blob/main/example/pdf_parse.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`unknown`, context_memory=`strong`, lifecycle_hooks=`unknown`, prompt_optimization=`unknown`, build_vs_buy=`blueprint`
- **Description:** Repo-scoped research harness: builds function-call and module-dependency graphs to explore only what's needed; large relative gains on MLE-bench and GitTaskBench with lower token use.

### 18. AutoHarness (`aiming-lab/AutoHarness`)
- **Repo URL:** https://github.com/aiming-lab/AutoHarness
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (2-line wrapper, YAML gov)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 476
- **Tags:** `memory`, `multi-agent`, `provider-agnostic`, `python`
- **Autonomy / Recovery:** `bounded` / `none`
- **Example Reference:** [Full pipeline demo](https://github.com/aiming-lab/AutoHarness/blob/main/examples/full_pipeline_demo.py)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`unknown`, build_vs_buy=`build`
- **Description:** Lightweight governance harness: wraps any LLM client in ~2 lines for automated harness engineering—6–14 step pipeline, YAML constitution, risk-pattern matching, session persistence with cost tracking, multi-agent profiles.

### 19. LoopTroop (`looptroop-ai/LoopTroop`)
- **Repo URL:** https://github.com/looptroop-ai/LoopTroop
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (config pipeline over OpenCode)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 189
- **Tags:** `typescript`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Council → loop → worktree pipeline](https://github.com/looptroop-ai/LoopTroop#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** Config layer that chains LLM councils for planning, Ralph loops for iterative refinement, and OpenCode worktrees for shipping. The **harness** contribution is the council → loop → worktree pipeline; OpenCode underneath executes.

### 20. pmstack (`RyanAlberts/pmstack`)
- **Repo URL:** https://github.com/RyanAlberts/pmstack
- **Category:** `coding-harness-configs` (Coding harness configs and SDKs)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (skills bundle, PM-focused)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 13
- **Tags:** `evals`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [PRD-from-signal skill](https://github.com/RyanAlberts/pmstack/blob/main/skills/prd-from-signal.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Claude Code config for AI product managers: CLAUDE.md plus skills for competitive analysis, PRD-from-signal, metric frameworks, stakeholder briefs, and agent eval design. "GStack for PMs."
