# Audit Results: `01-progressive-disclosure`

- **Batch Name:** `01-progressive-disclosure`
- **Category:** `progressive-disclosure` (Progressive disclosure harnesses)
- **Total Projects Evaluated:** `7`
- **Verdict Breakdown:** `ADOPT: 1 | ABSORB: 2 | REJECT: 4`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| **Headroom** | `headroomlabs-ai/headroom` | `progressive-disclosure` | `ADOPT` | `High` | Apache-2.0 standalone CLI/MCP/proxy runtime providing reversible tool-output compression (`SmartCrusher`, `CodeCompressor`, CCR) and `CacheAligner` outside our zero-dep stdlib core. |
| **context-mode** | `mksglu/context-mode` | `progressive-disclosure` | `ABSORB` | `High` | Elastic-2.0 license blocks `ADOPT`, but its multi-harness `hooks.json` policy gate, SQLite FTS5+RRF output index, and `PreCompress` snapshot directly close our §5 hook/memory gaps via clean-room stdlib Python. |
| **awesome-cursorrules** | `PatrickJS/awesome-cursorrules` | `progressive-disclosure` | `REJECT` | `High` | Static framework `.cursorrules`/`.mdc` prompt pack that duplicates our 47 portable `SKILL.md` skills and 27 deterministic Python gates without adding any mechanism. |
| **agents.md** | `agentsmd/agents.md` | `progressive-disclosure` | `REJECT` | `High` | Repo is solely a Next.js marketing site for a schema-less Markdown convention already recognized as `agents_md_router` in `sdd-execution-kickoff` and `codebase-recon`, with no CLI, parser, or linter to adopt or absorb. |
| **MCP-Zero** | `xfey/MCP-Zero` | `progressive-disclosure` | `ABSORB` | `Medium` | MIT research harness whose active LLM-initiated `<tool_assistant>` blocks and two-stage `(server/collection -> tool)` score fusion map cleanly to a future unified MCP bridge over our 4 collections and 27 CLI gates. |
| **ToolGen** | `Reason-Wang/ToolGen` | `progressive-disclosure` | `REJECT` | `High` | Unlicensed (`NONE`) academic ICLR 2025 training pipeline requiring 47k vocabulary-token expansion and 3-stage SFT weight fine-tuning of Llama-3/Qwen2.5, incompatible with model-agnostic static skills. |
| **ToolRAG** | `antl3x/ToolRAG` | `progressive-disclosure` | `REJECT` | `High` | Stagnant (last pushed 2025-03-29, 36 stars) TypeScript LibSQL wrapper doing single-stage flat cosine RAG over legacy SSE MCP servers via external OpenAI/Google embedding APIs; superseded by `MCP-Zero`. |

---

## Detailed Per-Project Evaluations

### 1. Headroom (`headroomlabs-ai/headroom`)

- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI (`uv tool install "headroom-ai[all]"`), zero-code agent wrapper (`headroom wrap claude|codex|cursor|copilot|grok`), stdio MCP server (`uvx --from "headroom-ai[mcp]" headroom mcp serve` exposing `headroom_compress`, `headroom_retrieve`, `headroom_stats`), local HTTP proxy (`headroom proxy --port 8787`), and optional Claude/GitHub plugin hook bundle (`plugins/headroom-agent-hooks/hooks/hooks.json`).
- **License & Stack Compatibility:** Verified **Apache-2.0** (`gh api repos/headroomlabs-ai/headroom` `spdx_id: "Apache-2.0"`, `LICENSE`, and `pyproject.toml`: `license = "Apache-2.0"`), matching `agent-skills`'s Apache-2.0 license. Active maintenance (`archived: false`, `pushed_at: 2026-12-31T19:43:14Z`, 82,858 stars). Written in Python 3.11+ with a compiled Rust PyO3 core (`crates/headroom-core`, `crates/headroom-py`, built via `maturin`). Must be adopted strictly as an **out-of-process external CLI/MCP/proxy tool** (e.g., via `uvx` or isolated `uv tool` environment) — never imported into `agent-skills`'s pure-stdlib Python scripts — thereby preserving our zero-dependency core (`repo-profile.md` §2, §5).
- **What It Replaces or Adds in Our Repo:** Directly fills the `.audit/repo-profile.md` §5 gap ("No Concrete Memory/Context Engine: No runnable compaction, episodic memory store, or dynamic context-budget manager"). When coding agents run our 47 skills and invoke our 27 verbose JSON/AST CLI gates (`--json` diagnostics, test logs, large file reads), Headroom adds an offline-capable (`HEADROOM_OFFLINE=1`), reversible compression layer (`ContentRouter` -> `SmartCrusher` for JSON, `CodeCompressor` for AST, `CacheAligner` detector for prompt-cache stability without mutating system prefixes, plus CCR `headroom_retrieve` for lossless hash-based slice recovery) without modifying any skill or gate script.
- **Adoption Risk:**
  1. *Heavy isolated dependency surface:* `pyproject.toml` pulls `tiktoken`, `pydantic`, `litellm`, `click`, `rich`, `markdown-it-py`, `opentelemetry-api`, `ast-grep-cli` (explicitly excluding compromised supply-chain version `!=0.44.1`), plus a mandatory compiled Rust extension (`headroom._core` has no pure-Python fallback, requiring prebuilt wheels or a Rust toolchain). Mitigate by running only in an isolated `uvx`/`uv tool` environment and preferring the slimmer `headroom-ai[mcp]` extra over `[all]` / HuggingFace `kompress-v2-base` weights.
  2. *Prompt-path interception:* `headroom wrap` / `headroom proxy` sits inline on LLM API traffic; mitigate by starting with MCP-only mode (`headroom mcp serve`) and enforcing `HEADROOM_OFFLINE=1`.
  3. *Repo hygiene drift:* `headroom learn` (`headroom/learn/writer.py`) can write managed comment blocks into `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`; if enabled in `agent-skills`, restrict it to gitignored `CLAUDE.local.md` so it never triggers `scripts/validate_skills.py` zero-leak or manifest parity failures.
- **Evidence Checked:**
  - `gh api repos/headroomlabs-ai/headroom` (`spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T19:43:14Z`, `language: Python`)
  - `LICENSE` (Apache License 2.0 verbatim)
  - `pyproject.toml` (v0.47.0, `maturin` build, `license = "Apache-2.0"`, dependencies & supply-chain pins)
  - `server.json` (MCP stdio registry manifest: `uvx --from headroom-ai[mcp] headroom mcp serve`)
  - `headroom/ccr/mcp_server.py` (`headroom_compress`, `headroom_retrieve`, `headroom_stats`)
  - `headroom/transforms/smart_crusher.py` (Rust PyO3 `headroom._core.SmartCrusher`, CCR markers)
  - `headroom/transforms/cache_aligner.py` (detector-only prefix stability observability without prompt mutation)
  - `headroom/learn/writer.py` (CommonMark managed-block writer for `CLAUDE.md`/`AGENTS.md`)
  - `plugins/headroom-agent-hooks/hooks/hooks.json` (`SessionStart`/`PreToolUse` hook launcher)

---

### 2. context-mode (`mksglu/context-mode`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete, high-leverage architectural mechanisms directly closing `repo-profile.md` §5 gaps:
  1. **Multi-Harness Lifecycle Hook Adapter & Pure-Policy PreToolUse Gate:** Normalizes host hook events (`BeforeTool`/`PreToolUse`, `AfterTool`/`PostToolUse`, `BeforeAgent`, `PreCompress`) across 11 coding-agent harnesses (Claude Code, Codex, Gemini CLI, Copilot CLI, Pi, OpenCode, etc.) via a declarative adapter table and a deterministic, regex-free shell lexer/parser policy evaluator (`decide(event, adapterRow, userDeny) -> allow | deny`) that intercepts context-flooding raw reads/dumps and routes the agent toward bounded queries.
  2. **Local SQLite FTS5 + Reciprocal Rank Fusion (RRF) Progressive Output Store:** Indexes raw tool/command outputs into a per-project SQLite database (`sources` + `chunks` FTS5 tables) and returns only bounded snippets ranked by BM25 (`bm25(chunks, ...)`) plus recency RRF (`1/(k+rank_a) + 1/(k+rank_b)`) scoped by `session` / `worktree` / `project`, fetching chunk bodies by `rowid` only for the final result page. Because Python 3.11+ stdlib includes `sqlite3` with FTS5, this entire mechanism can be implemented in **100% pure-stdlib Python** with zero external dependencies.
  3. **Pre-Compaction Continuity Snapshot (`PreCompress`):** Ranks active session events/files and renders a compact (~2 KB) deterministic recovery block injected before host context compaction so agents retain invariants and active worktree state across resets.
- **Where to Look:**
  - `hooks/hooks.json` and `gemini-extension.json` (multi-harness hook + MCP extension wiring)
  - `src/adapters/table.ts`, `src/adapters/{claude-code,codex,copilot-cli,gemini,pi,opencode}.ts` (cross-harness event normalization)
  - `src/core/policy/decide.ts`, `src/core/policy/lexer.ts`, `src/core/policy/parse.ts` (deterministic PreToolUse routing policy without brittle regexes)
  - `src/core/store/fts.ts`, `src/core/store/schema.ts`, `src/core/index/chunk.ts` (SQLite FTS5 BM25 + RRF narrow-column ranking and `rowid` late materialization)
  - `src/core/compaction/{candidates,score,recall,render}.ts` (structured pre-compaction state recall)
- **Target Module/Layer in Our Repo:**
  - `scripts/generate_plugins.py` and `plugins/*/` (emit optional `hooks/hooks.json` pre/post-tool deterministic gate wiring alongside existing Claude/Codex/Gemini/Cursor/Pi manifests — closing §5 "No Host Hooks").
  - `coding-agent-harness-engineering/SKILL.md` and `coding-agent-harness-engineering/scripts/audit_harness.py` (document and validate PreToolUse/PostToolUse hook wiring and PreCompress state-preservation sensors).
  - `mosan-core/SKILL.md` and `orchestrator-working-memory-budget/SKILL.md` (clean-room stdlib `sqlite3` FTS5 + RRF progressive output indexing and `PreCompress` continuity snapshots for `ORC04`/`ORC05` compaction safety).
- **License / Clean-Room Note:** Verified **Elastic License 2.0 (ELv2)** (`gh api repos/mksglu/context-mode` returns `spdx_id: "NOASSERTION"`; verified verbatim in `LICENSE` and `package.json`: `"license": "Elastic-2.0"`, restricting hosted/managed service distribution). **Disallowed for `ADOPT`** under our Apache-2.0 license policy (`repo-profile.md` §4). All patterns above must be re-implemented strictly **clean-room** in prose and pure-stdlib Python — **zero code, SQL statement, or prompt copying** from `mksglu/context-mode`.

---

### 3. awesome-cursorrules (`PatrickJS/awesome-cursorrules`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Curated static collection of framework-specific `.cursorrules`/`.mdc` prompt files (`CC0-1.0`, last pushed `2026-05-30`, 41,281 stars) that duplicates our 47 portable `SKILL.md` skills and 27 deterministic Python gates (`repo-profile.md` §5 explicitly rejects redundant prompt packs) while providing no novel hook protocol, runtime, or static verification mechanism.

---

### 4. agents.md (`agentsmd/agents.md`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Live tree inspection (`pages/`, `components/FAQSection.tsx`, `components/HowToUseSection.tsx`, `AGENTS.md`, `MIT`, pushed `2026-09-10`) confirms the repo is solely a Next.js landing website describing a schema-less plain-Markdown nearest-directory convention with zero CLI, schema validator, or executable tooling; `agent-skills` already recognizes `AGENTS.md` as `agents_md_router` (`sdd-execution-kickoff/scripts/sdd_kickoff_tool.py:535`, `codebase-recon/SKILL.md:32`) and uses `SKILL.md` frontmatter for structured progressive disclosure across all target harnesses (`repo-profile.md` §2).

---

### 5. MCP-Zero (`xfey/MCP-Zero`)

- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete progressive tool-discovery mechanisms verified in the arXiv:2506.01056 reference code:
  1. **Active LLM-Initiated Capability Requests:** Instead of passive single-turn retrieval from the initial user prompt (which misses downstream subtask tools) or eager schema stuffing, the agent emits a compact structured request specifying both domain/server and operation/tool (`<tool_assistant> server: ... tool: ... </tool_assistant>`), triggering on-demand schema injection only when a capability gap arises.
  2. **Two-Stage Hierarchical Retrieval with Non-Linear Joint Scoring & Strict Schema Normalization:** Stage 1 narrows across coarse server/collection metadata using `max(description_score, summary_score)` to select top-K domains; Stage 2 scores candidate tools only inside those top-K domains via `final_score = (server_score * tool_score) * max(server_score, tool_score)` (suppressing cross-domain false positives), then normalizes parameter definitions into strict `additionalProperties: False` JSON Schema before returning them. (In `agent-skills`, replace MCP-Zero's Azure OpenAI `text-embedding-3-large` + `numpy` calls with pure-stdlib lexical/BM25/SQLite-FTS5 matching to stay zero-dependency.)
- **Where to Look:**
  - `MCP-zero/prompt_guide/system_ours_mcptools.prompt` (structured `<tool_assistant>` active server+tool request contract)
  - `MCP-zero/matcher.py` (`ToolMatcher.match_servers` lines 135–183 and `ToolMatcher.match_tools` lines 185–238 implementing two-stage matching and joint score fusion)
  - `MCP-zero/reformatter.py` (`format_parameters` emitting strict `additionalProperties: False` JSON Schema)
  - `MCP-tools/build_data/server_summary.prompt` (extracting coarse domain summaries for stage-1 routing)
- **Target Module/Layer in Our Repo:**
  - Future unified pure-stdlib CLI/MCP gate bridge (closing `repo-profile.md` §5 "No Host Hooks or Unified Tool/MCP Bridge") routing hierarchically from our **4 collections** (`.claude-plugin/marketplace.json` / `scripts/listings.json`) down to our **47 skills / 27 CLI gates**.
  - `agent-authoring/SKILL.md` and `orchestrator-working-memory-budget/SKILL.md` (documenting active two-stage tool/skill discovery over eager tool-list injection when catalogs scale).
  - `llm-dsl-and-structured-boundaries/SKILL.md` (reinforcing `additionalProperties: False` lazy schema injection).
- **License / Clean-Room Note:** Verified **MIT** (`gh api repos/xfey/MCP-Zero` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2025-07-02T11:54:21Z`, 519 stars). Permissive license, but the repo itself is a research benchmark harness hardcoded to Azure OpenAI embeddings and static Google Drive datasets (not adoptable as a runtime dependency); absorb only the active two-stage routing protocol and scoring formula into pure-stdlib Python/Markdown.

---

### 6. ToolGen (`Reason-Wang/ToolGen`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Unlicensed (`spdx_id: "NONE"`, no `LICENSE` file; disallowed for `ADOPT` per `repo-profile.md` §4) ICLR 2025 research repo (`pushed_at: 2025-03-26`, 186 stars) whose core mechanism expands an open-weights LLM's tokenizer with 47k virtual tool tokens (`model.resize_token_embeddings`) and runs 3-stage SFT fine-tuning on Llama-3-8B/Qwen2.5-3B—fundamentally incompatible with `agent-skills`'s training-free, model-agnostic Markdown and stdlib-Python catalog (`repo-profile.md` §2).

---

### 7. ToolRAG (`antl3x/ToolRAG`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Stagnant (`pushed_at: 2025-03-29`, 36 stars, committed binary `toolreg.db`) TypeScript/LibSQL wrapper (`packages/@antl3x-toolrag/source/ToolRAG.ts`, `Apache-2.0`) implementing single-stage flat cosine similarity over legacy SSE-only MCP servers (`SSEClientTransport`) using external paid OpenAI/Google embedding APIs and OpenAI Responses tool output—wrong ecosystem for our zero-dep Python/Markdown repo (`repo-profile.md` §2) and strictly superseded in discovery architecture by `MCP-Zero`'s active two-stage routing.
