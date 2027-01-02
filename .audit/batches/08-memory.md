# Batch Manifest: `08-memory`

- **Batch Name:** `08-memory`
- **Category:** `memory` — Memory and state (Full category)
- **Category Scope:** Persistent memory layers that give agents recall across turns and sessions: knowledge graphs, vector stores, and session-capture tools that survive a restart. The state a harness needs but rarely ships with.
- **Project Count:** 7
- **Stars Range:** 124,313 – 810 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 148 | **claude-mem** | [`thedotmack/claude-mem`](https://github.com/thedotmack/claude-mem) | slightly complex | open-source | unspecified | 124,313 | `memory` |
| 2 | 149 | **Mem0** | [`mem0ai/mem0`](https://github.com/mem0ai/mem0) | slightly complex | open-source | Python | 71,040 | `memory`, `python` |
| 3 | 150 | **cognee** | [`topoteretes/cognee`](https://github.com/topoteretes/cognee) | slightly complex | open-source | Python | 34,225 | `memory`, `rag`, `workflow`, `python` |
| 4 | 151 | **Graphiti (Zep)** | [`getzep/graphiti`](https://github.com/getzep/graphiti) | slightly complex | open-source | Python | 33,966 | `memory`, `rag`, `workflow`, `python` |
| 5 | 152 | **beads** | [`gastownhall/beads`](https://github.com/gastownhall/beads) | mostly simple | unknown | unspecified | 29,892 | `memory` |
| 6 | 153 | **deja** | [`vshulcz/deja-vu`](https://github.com/vshulcz/deja-vu) | mostly simple | open-source | unspecified | 2,026 | `mcp`, `ide` |
| 7 | 154 | **Hippo** | [`kitfunso/hippo-memory`](https://github.com/kitfunso/hippo-memory) | mostly simple | open-source | unspecified | 810 | `mcp`, `memory`, `ide` |

## Project Details

### 1. claude-mem (`thedotmack/claude-mem`)
- **Repo URL:** https://github.com/thedotmack/claude-mem
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (session capture + compression)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 124,313
- **Tags:** `memory`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Lifecycle hooks config](https://github.com/thedotmack/claude-mem/blob/main/plugin/hooks/hooks.json)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`none`, build_vs_buy=`blueprint`
- **Description:** Session-memory plugin for Claude Code, Codex, OpenClaw, Gemini, Copilot, and more: captures everything an agent does during a session, AI-compresses it, and injects the relevant context into future sessions. Session-to-session memory as a drop-in.

### 2. Mem0 (`mem0ai/mem0`)
- **Repo URL:** https://github.com/mem0ai/mem0
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (memory layer, multi-platform)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 71,040
- **Tags:** `memory`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Next.js memory demo](https://github.com/mem0ai/mem0/tree/main/examples/mem0-demo)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`build`
- **Description:** Universal memory layer for AI agents: stores user/org/session memory, retrieves on demand. Apache-2.0; the de-facto memory primitive paired with most harnesses in 2026.

### 3. cognee (`topoteretes/cognee`)
- **Repo URL:** https://github.com/topoteretes/cognee
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (graph + vector memory)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 34,225
- **Tags:** `memory`, `rag`, `workflow`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Quickstart](https://github.com/topoteretes/cognee#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Open-source memory layer for agents: an extract–cognify–load pipeline that turns your data into a queryable knowledge graph plus vector store, so agents recall facts and relationships across sessions instead of re-reading context.

### 4. Graphiti (Zep) (`getzep/graphiti`)
- **Repo URL:** https://github.com/getzep/graphiti
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (temporal knowledge graph)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 33,966
- **Tags:** `memory`, `rag`, `workflow`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Temporal graph quickstart](https://github.com/getzep/graphiti#readme)
- **Description:** Zep's open-source memory engine: real-time temporal knowledge graphs that track how facts about users and entities change over time, so agents can answer "what was true when." The layer behind Zep's hosted memory platform.

### 5. beads (`gastownhall/beads`)
- **Repo URL:** https://github.com/gastownhall/beads
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (portable memory store)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 29,892
- **Tags:** `memory`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/gastownhall/beads#readme)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`none`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Portable persistent-memory layer for coding agents: tracks decisions and task state outside the harness's own context window so it survives session resets and model swaps.

### 6. deja (`vshulcz/deja-vu`)
- **Repo URL:** https://github.com/vshulcz/deja-vu
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (single Go binary, local index, hooks + MCP)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 2,026
- **Tags:** `mcp`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/vshulcz/deja-vu#readme)
- **Description:** Memory layer built from the session transcripts that Claude Code, Codex, Cursor, and 39 other agents already write to disk, so recall starts with history from before it was installed. It wires recall into each **harness** the way that harness supports: hooks at session start, before an edit or command, and after a command fails, plus an MCP tool; local BM25 search in one Go binary, with credentials redacted as the index is built.

### 7. Hippo (`kitfunso/hippo-memory`)
- **Repo URL:** https://github.com/kitfunso/hippo-memory
- **Category:** `memory` (Memory and state)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (per-repo SQLite store, hooks + MCP)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 810
- **Tags:** `mcp`, `memory`, `ide`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Follow one memory](https://github.com/kitfunso/hippo-memory#follow-one-memory)
- **Description:** Local memory layer for coding agents: one SQLite store per repo with markdown copies you can commit and review, written without a model call on the default path. It wires that store into each **harness** the way the harness allows: hooks in Claude Code (rules at session start, matching memories on each prompt, a snapshot before compaction), AGENTS.md plus hooks in Codex, a rule plus MCP tools in Cursor, and an MCP server for any other client.
