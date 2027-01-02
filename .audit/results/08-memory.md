# Audit Results: `08-memory`

- **Batch Name:** `08-memory`
- **Category:** `memory` (Memory and state)
- **Total Projects Evaluated:** `7`
- **Verdict Breakdown:** `ADOPT: 2 | ABSORB: 4 | REJECT: 1`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| **claude-mem** | `thedotmack/claude-mem` | `memory` | `ABSORB` | `High` | Apache-2.0 TypeScript/Bun daemon + Chroma + LLM observer with default-on telemetry/auto-update is too invasive to adopt, but its multi-event `hooks.json` schema and zero-dep `claude-mem-lite` ordered decision recall directly inform our hooks and `mosan-core`. |
| **Mem0** | `mem0ai/mem0` | `memory` | `REJECT` | `High` | Apache-2.0 Python SDK is a 3,916-LOC monolith requiring Qdrant, OpenAI, SQLAlchemy, and PostHog telemetry while gating headline decay/temporal/benchmark features to Mem0's proprietary managed platform. |
| **cognee** | `topoteretes/cognee` | `memory` | `ABSORB` | `High` | Heavy ML/graph/vector stack (`torch`, `litellm`, `huggingface-hub`, `fastmcp`) blocks adoption, but its two-stage deterministic-before-LLM `session_distillation/lesson_gate.py` directly hardens `mosan-core` lesson capture and `factory-postmortem-audit`. |
| **Graphiti (Zep)** | `getzep/graphiti` | `memory` | `ABSORB` | `High` | Requires Neo4j/FalkorDB + LLM + PostHog and ships an explicitly non-production unauthenticated MCP server, but its bi-temporal edge invalidation (`valid_at`/`invalid_at` + `created_at`/`expired_at` + `episodes`) strengthens `mosan-core` OSGM and `event-driven-and-cqrs-boundaries`. |
| **beads** | `gastownhall/beads` | `memory` | `ABSORB` | `High` | Live check verifies MIT (manifest said `unknown`), but embedding the Dolt MySQL engine with one-way schema migrations and single-writer limits makes it heavy to adopt; absorb its base36 hash IDs, atomic `--claim` ready queue, and snapshot-before-compact decay into `po-sm-sharding` and `factory-orchestrator`. |
| **deja** | `vshulcz/deja-vu` | `memory` | `ADOPT` | `High` | MIT zero-dependency pure-Go single binary giving day-zero sub-ms local BM25 recall over existing transcripts across 40+ harnesses, index-time secret redaction, MCP + hooks, and a CI secret gate (`deja doctor --fail-on-secrets`)—mutually exclusive as primary hook injector with `Hippo`. |
| **Hippo** | `kitfunso/hippo-memory` | `memory` | `ADOPT` | `High` | MIT zero-runtime-dep Node 22.16+ (`node:sqlite`) per-repo memory store with committable Markdown mirrors, zero-LLM default capture, append-only raw triggers + HMAC tombstones, pre/post-compaction hooks, and 13-tool MCP—closest runnable counterpart to `mosan-core`, mutually exclusive with `deja` for full hook injection. |

---

## Detailed Per-Project Evaluations

### 1. claude-mem (`thedotmack/claude-mem`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Complete Cross-Harness Lifecycle Hook Topology:** Registers deterministic hooks across `Setup`, `SessionStart` (split by `startup|resume|clear|compact` matchers), `UserPromptSubmit`, `PreToolUse` (narrowed via regex matcher to `Read|Bash|Grep|Glob|memory_search`), async `PostToolUse` + `PostToolUseFailure` observation streaming, and `Stop` — separating non-blocking background capture (`"async": true`) from synchronous pre-action context injection.
  2. **Zero-Dependency Ordered Decision Recall & Explicit Capability Consent (`claude-mem-lite`):** Tracks standing project decisions, revisions, and rollbacks in strict insertion order using a built-in zero-dependency lexical pre-gate (`localBge: false`), starts disabled (`enabledByDefault: false`), requires explicit capability consent (`--accept-capabilities` naming `conversationAccess` and `tools`), leaves existing workspace memory slots untouched, and exposes `list`/`history`/`forget`/`export` operations with verified `0/24` secret-write leakage and `0/246` non-decision false writes.
  3. **Why Not `ADOPT`:** Although Apache-2.0, the full runtime requires Node (`^20.19 || >=22.12`) + Bun (`>=1.2.16`) background workers, SQLite + Chroma, continuous LLM observer calls, default-on usage analytics (`npx claude-mem telemetry disable` is opt-out), a daily background auto-updater (`CLAUDE_MEM_AUTO_UPDATE`), and `$12/month` `cmem.ai` Cloud Sync nudges—conflicting with `.audit/repo-profile.md` §5's zero-dep, zero-leak, deterministic-first ethos and strictly dominated for adoption by zero-dep `deja` and `Hippo`.
- **Where to Look:**
  - `https://github.com/thedotmack/claude-mem/blob/main/plugin/hooks/hooks.json` (full 184-line lifecycle hook registry with `async: true` capture and matcher-scoped `PreToolUse` / `SessionStart` rules)
  - `https://github.com/thedotmack/claude-mem/blob/main/packages/openclaw-claude-mem-lite/README.md` and `packages/openclaw-claude-mem-lite/src` (zero-dep ordered decision tracking, lexical pre-gate, explicit capability consent)
  - `https://github.com/thedotmack/claude-mem/tree/main/src/services/decision` and `src/services/reinforcement`
- **Target Module/Layer in Our Repo:**
  - `scripts/generate_plugins.py` and `coding-agent-harness-engineering/SKILL.md` (blueprint for adding optional, matcher-scoped `hooks.json` manifests to our generated multi-harness bundles, closing `.audit/repo-profile.md` §5's "No Host Hooks" gap)
  - `mosan-core/SKILL.md` and `architecture-decision-records-and-fitness/SKILL.md` (ordered decision-history / rollback tracking without embedding servers, plus explicit capability-consent boundaries)
- **License / Clean-Room Note:** Verified **Apache-2.0** (`gh api repos/thedotmack/claude-mem` `spdx_id: "Apache-2.0"`, `LICENSE`, `NOTICE`, `package.json` v18.4.0; `NOTICE` notes MIT-licensed magpie ports in `src/services/wire-gateway/`). Permissive and Apache-2.0-compatible; absorb architectural patterns into our portable Markdown specs and pure-stdlib Python generators without copying TypeScript/Bun runtime code.

---

### 2. Mem0 (`mem0ai/mem0`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Apache-2.0 Python SDK (`mem0ai` v2.2.1) is a 3,916-LOC `mem0/memory/main.py` monolith requiring heavy infrastructure (`qdrant-client`, `openai`, `sqlalchemy`, `protobuf`) plus `posthog` telemetry (`MEM0_TELEMETRY`), built for conversational/chatbot personalization rather than coding-agent harnesses, and explicitly gates headline decay, temporal, and benchmark optimizations to Mem0's proprietary managed platform (`mem0/memory/notices.py` and `README.md`)—violating `.audit/repo-profile.md` §5's zero-dep ethos while offering no transferable coding-harness mechanism not cleaner in `Hippo`, `Graphiti`, or `cognee`.

---

### 3. cognee (`topoteretes/cognee`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Two-Stage Deterministic-Before-LLM Session Lesson Quality Gate (`lesson_gate.py`):** Before any distilled coding lesson is persisted or recalled, a fast pure-code gate (`check_statement`) enforces five hard structural invariants against the live repository checkout:
     - `REASON_NOT_ONE_SENTENCE` — lesson must be a single concise sentence;
     - `REASON_STARTS_WITH_LABEL` — rejects meta-prefixes like `"Solution:"`;
     - `REASON_NO_SOURCE` — requires a recorded provenance source;
     - `REASON_COPIED_FROM_MARKDOWN` — rejects lessons duplicated from existing project Markdown documentation;
     - `REASON_NAMES_NOTHING` — verifies the lesson names at least one real file, function, command, test, or setting present in the live checkout (verified via `lesson_stamps.py` file/symbol stamps).
     Only lessons passing all five deterministic checks reach the secondary LLM judgment (`REASON_NOT_AN_INSTRUCTION`, `REASON_NO_REASON_OR_SITUATION`).
  2. **Why Not `ADOPT`:** Massive Python/ML dependency footprint (`pyproject.toml` requires `litellm`, `huggingface-hub`, `tokenizers`, `tiktoken`, `aiohttp`, `psutil`; `cognee-mcp/pyproject.toml` adds `fastmcp`, `mcp`, `torch`, `torchvision`, `dateparser`, plus external graph/vector stores)—incompatible with our zero-dep pure-stdlib core (`.audit/repo-profile.md` §2, §5).
- **Where to Look:**
  - `https://github.com/topoteretes/cognee/blob/main/cognee/modules/session_distillation/lesson_gate.py` (`check_statement`, `open_gate`, structured rejection reason constants)
  - `https://github.com/topoteretes/cognee/blob/main/cognee/modules/session_distillation/lesson_stamps.py` (`stamp_files`, `stamp_symbols` for verifying repo symbol grounding)
  - `https://github.com/topoteretes/cognee/blob/main/cognee/modules/memify/skill_improvement.py` (post-run skill refinement pipeline)
- **Target Module/Layer in Our Repo:**
  - `mosan-core/SKILL.md` (add a deterministic pre-write lesson-quality gate ahead of `rt.memory.store_lesson` so generic, unlabeled, doc-duplicated, or hallucinated-symbol lessons cannot pollute the SQLite memory pool)
  - `factory-postmortem-audit/SKILL.md` and `factory-orchestrator/SKILL.md` (noise-free learnings consolidation grounded in verified repo paths/symbols)
  - `coding-agent-harness-engineering/SKILL.md` (exemplar of `HRN05` CPU-before-LLM gating applied to episodic memory curation)
- **License / Clean-Room Note:** Verified **Apache-2.0** (`gh api repos/topoteretes/cognee` `spdx_id: "Apache-2.0"`, `LICENSE`). Permissive and Apache-2.0-compatible; re-implement the 5-check deterministic lesson gate in pure-stdlib Python (`ast`/`pathlib`/`re`) without pulling `enola`, `pydantic`, or `litellm`.

---

### 4. Graphiti (Zep) (`getzep/graphiti`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Bi-Temporal Edge Invalidation & Episode Provenance:** Every fact/relationship edge carries a four-timestamp bi-temporal envelope (`created_at` and `expired_at` for system/ingestion time; `valid_at` and `invalid_at` for real-world/event validity windows, plus `reference_time`) alongside immutable `episodes` provenance links back to the raw ingested source data. When a new fact contradicts an existing edge, Graphiti sets `invalid_at`/`expired_at` on the superseded edge rather than deleting or overwriting it—preserving full point-in-time historical queries ("what was true when") via incremental updates without full graph recomputation.
  2. **Why Not `ADOPT`:** `pyproject.toml` (v1.0.1) requires `neo4j`, `openai`, `pydantic`, `numpy`, `posthog` telemetry, and an external graph database (Neo4j or FalkorDB/Redis); moreover, `mcp_server/README.md` explicitly warns *"Do not use the server as a production deployment. The server has no authentication, no authorization, and no prompt-injection protection."* Unsuitable as an adopted tool around our zero-dep portable skill catalog.
- **Where to Look:**
  - `https://github.com/getzep/graphiti/blob/main/graphiti_core/edges.py` (`ENTITY_EDGE_RESERVED_KEYS`: `created_at`, `expired_at`, `valid_at`, `invalid_at`, `reference_time`, `episodes`)
  - `https://github.com/getzep/graphiti/blob/main/graphiti_core/utils/maintenance/temporal_edge_utils.py` (temporal window comparison & invalidation logic)
  - `https://github.com/getzep/graphiti/blob/main/graphiti_core/utils/maintenance/edge_operations.py` (incremental edge contradiction resolution)
- **Target Module/Layer in Our Repo:**
  - `mosan-core/SKILL.md` (upgrade OSGM graph transition edges and `toolchain_epoch` invalidation to full bi-temporal `(valid_at, invalid_at, created_at, expired_at)` windows with episode provenance so superseded fixes stay auditable without poisoning active recall)
  - `event-driven-and-cqrs-boundaries/SKILL.md` and `event-driven-and-cqrs-boundaries/scripts/check_event_architecture.py` (concrete bi-temporal edge schema reference for append-only temporal history)
- **License / Clean-Room Note:** Verified **Apache-2.0** (`gh api repos/getzep/graphiti` `spdx_id: "Apache-2.0"`, `LICENSE`, `pyproject.toml`). Permissive and Apache-2.0-compatible; absorb the bi-temporal schema and invalidation invariants into SQLite/prose specs without adopting Neo4j/FalkorDB or `graphiti-core`.

---

### 5. beads (`gastownhall/beads`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Collision-Free Base36 Hash IDs + Hierarchical Epic Notation (`internal/idgen/hash.go`):** Replaces sequential integer task IDs with short SHA-256 base36 hashes (`bd-a1b2`, hierarchical children `bd-a1b2.1`, `bd-a1b2.1.1`) so parallel agents on separate Git branches/worktrees never collide on task ID creation during merges.
  2. **Atomic Claim & Blocker-Released Ready Queue (`claim.go`, `README.md`):** Pairs a dependency graph (`dep add <blocked> <blocker>`) with a deterministic `ready` query (tasks with zero open blockers and un-deferred parent chains) and atomic `update <id> --claim` transitions (assignee + `in_progress` in one operation), plus `bd prime` progressive context injection.
  3. **Tiered Snapshot-Before-Compact Decay (`internal/compact/compactor.go`):** Defines a clean storage-agnostic `compactableStore` contract (`CheckEligibility(id, tier)` → `SnapshotIssue(id, tier)` → `UpdateIssue` → `ApplyCompaction(id, tier, originalSize, compactedSize, commitHash)`) that snapshots closed work before summarizing it to bound context growth.
  4. **Why Not `ADOPT`:** Although live inspection confirms **MIT** license (correcting the batch manifest's `unknown`), `beads` embeds the full Dolt SQL engine (`go.mod` is 294 lines pulling `github.com/dolthub/dolt/go`, `go-mysql-server`, `vitess`, `anthropic-sdk-go`), enforces one-way schema migrations (`bd migrate schema`; README warns *"An issue export cannot restore it"*), limits embedded mode to a single writer (requiring `dolt sql-server` for parallel agents), and focuses on Dolt-backed issue tracking rather than lightweight zero-dep memory. (Teams wanting an external MIT task-graph tracker can optionally run `bd init --stealth`, but it should not be a default memory-layer dependency alongside `Hippo`/`deja`.)
- **Where to Look:**
  - `https://github.com/gastownhall/beads/blob/main/internal/idgen/hash.go` (`EncodeBase36` hash ID generation)
  - `https://github.com/gastownhall/beads/blob/main/claim.go` (atomic claim semantics)
  - `https://github.com/gastownhall/beads/blob/main/internal/compact/compactor.go` (`compactableStore` tiered snapshot-and-compact interface)
  - `https://github.com/gastownhall/beads/blob/main/README.md` (hierarchical IDs, deferred-parent hiding rules, stealth/contributor mode separation)
- **Target Module/Layer in Our Repo:**
  - `po-sm-sharding/SKILL.md` (upgrade `tickets.toml` DAG slices to support collision-free hash IDs and hierarchical epic sub-IDs for parallel branches)
  - `factory-orchestrator/SKILL.md` and `orchestrator-working-memory-budget/SKILL.md` (adopt atomic claim transitions, deferred-parent visibility rules, and snapshot-before-compact closed-task decay to keep orchestrator working memory bounded)
- **License / Clean-Room Note:** Verified **MIT** (`gh api repos/gastownhall/beads/license` `spdx_id: "MIT"`, `LICENSE` 21 lines — corrects catalog metadata `unknown`). Permissive and Apache-2.0-compatible; absorb algorithms/contracts cleanly into our prose skills and pure-stdlib Python gates.

---

### 6. deja (`vshulcz/deja-vu`)

- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone zero-dependency Go CLI (`deja`), local stdio MCP server (`deja mcp`, `mcp.json`), native multi-harness plugins/hooks (`claude-plugin/hooks/hooks.json` with `PostToolUseFailure` recall, `[redacted-ide]-plugin/`, `cursor-plugin/`, `codex-plugin/`, `gemini-extension.json`, `.grok-plugin/`), optional Git-backed team memory (`deja team init|sync|join`), and CI GitHub Action (`uses: vshulcz/deja-vu@main` with `args: doctor --fail-on-secrets`).
- **License & Stack Compatibility:** Verified **MIT** (`gh api repos/vshulcz/deja-vu` `spdx_id: "MIT"`, `LICENSE` 21 lines), fully Apache-2.0-compatible. Active maintenance (`archived: false`, `pushed_at: 2026-12-31T20:54:20Z`, 2,066 stars). Built in Go 1.25 with **zero third-party Go dependencies** (`go.mod` is 3 lines: module + `go 1.25`), shipping as a single precompiled binary with zero cloud/LLM requirement and zero impact on `agent-skills`'s pure-stdlib Python core (`.audit/repo-profile.md` §2, §5).
- **What It Replaces or Adds in Our Repo:** Directly fills `.audit/repo-profile.md` §5 ("No Concrete Memory/Context Engine" & "No Host Hooks") with **day-zero retroactive cross-harness recall**: indexes existing on-disk session transcripts across 40+ agents (including every harness `agent-skills` distributes to: Claude Code, Codex, Cursor, Gemini CLI, [redacted-ide], Copilot CLI, Grok Build, Pi) into a local sub-ms BM25 index (`~/.cache/deja/index.db`) with no LLM observer calls, no repo-tree pollution, built-in index-time credential redaction (`internal/redact/` replacing keys/JWTs/PEMs/high-entropy strings with `[redacted:<kind>]`), line-attribution hashing (`deja blame` stores 64-bit hashes rather than source text), and a CI secret check (`deja doctor --fail-on-secrets`) aligned with `scripts/validate_skills.py`'s zero-leak policy.
- **Adoption Risk:**
  1. **Mutual Exclusivity with `Hippo` (`kitfunso/hippo-memory`) — CRITICAL FOR PHASE 3:** Both `deja` and `Hippo` wire lifecycle hooks (`SessionStart`/prompt/tool hooks) and an MCP memory server into the exact same multi-harness matrix. Enabling both full hook suites simultaneously causes redundant context injection and prompt-budget bloat. **Recommended boundary:** choose **one** as the primary hook layer—pick `deja` if you want zero-config, passive, cross-repo/cross-harness transcript search with zero repo files; pick `Hippo` if you want curated, git-reviewable per-repo rules/lessons with decay and `PreCompact`/`PostCompact` hooks. Only pair them if `deja` is installed in **MCP-only / no-hooks mode** (`deja install --all`, disabling `SessionStart` hooks) strictly for retroactive historical search while `Hippo` owns active per-repo rule hooks.
  2. *Security boundary of transcript ingestion:* `deja` reads local harness session logs (including tool outputs and edit spans). Mitigate by auditing `docs/SECURITY-MODEL.md`, using `DEJA_OFFLINE=1` to disable daily version checks, scoping exclusions in `~/.config/deja/exclude`, and toggling `DEJA_INDEX_TOOL_OUTPUT=0` on sensitive repos.
  3. *Maturity / bus factor:* Younger single-maintainer project (v0.27.1, 2,066 stars); mitigate by running strictly as an optional external CLI/MCP tool with no hard dependency inside `agent-skills`.
- **Evidence Checked:**
  - `gh api repos/vshulcz/deja-vu` (`spdx_id: MIT`, `language: Go`, `archived: false`, `pushed_at: 2026-12-31T20:54:20Z`)
  - `https://github.com/vshulcz/deja-vu/blob/main/LICENSE` (MIT License verbatim)
  - `https://github.com/vshulcz/deja-vu/blob/main/go.mod` (3 lines, `go 1.25`, zero external dependencies)
  - `https://github.com/vshulcz/deja-vu/blob/main/mcp.json` (stdio MCP server `deja mcp`)
  - `https://github.com/vshulcz/deja-vu/blob/main/claude-plugin/plugin.json` and `claude-plugin/hooks/hooks.json` (`PostToolUseFailure` hook on `Bash|PowerShell`)
  - `https://github.com/vshulcz/deja-vu/blob/main/docs/SECURITY-MODEL.md` (local index architecture, 64-bit hash attribution, `DEJA_INDEX_*` controls, redaction pass)
  - `https://github.com/vshulcz/deja-vu/tree/main/internal/redact`, `internal/hookengine`, `internal/mcpserver`, `internal/team`

---

### 7. Hippo (`kitfunso/hippo-memory`)

- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone CLI (`hippo`), 13-tool stdio MCP server (`hippo mcp`), native multi-harness plugins and lifecycle hooks (`extensions/claude-code-plugin/hooks/hooks.json` wiring `SessionStart`, `UserPromptSubmit`, `PreCompact`, `PostCompact`, `Stop`/`SessionEnd`; `.claude-plugin/marketplace.json`, `.cursor-plugin/`, `gemini-extension.json`, and `integrations/` guides for Claude Code, Codex, Cursor, Copilot, OpenCode, OpenClaw, Grok Build, [redacted-ide]), plus optional localhost review dashboard (`hippo dashboard`).
- **License & Stack Compatibility:** Verified **MIT** (`gh api repos/kitfunso/hippo-memory` `spdx_id: "MIT"`, `LICENSE` 21 lines, `package.json` v3.46.0 `"license": "MIT"`), fully Apache-2.0-compatible. Active maintenance (`archived: false`, `pushed_at: 2026-12-31T21:22:49Z`, 812 stars). TypeScript/Node.js (`>=22.16.0`) with **zero runtime npm dependencies** (`"dependencies": null`, `"optionalDependencies": null`, using Node's built-in `node:sqlite`), zero LLM calls on the default capture/recall path, and zero impact on `agent-skills`'s pure-stdlib Python core (`.audit/repo-profile.md` §2, §5).
- **What It Replaces or Adds in Our Repo:** Closest runnable, production-tested counterpart to our prose-only `mosan-core/SKILL.md` spec (`.audit/repo-profile.md` §5: "No Concrete Memory/Context Engine"). Adds a per-repo SQLite store with **human-readable, git-reviewable Markdown mirrors (`.hippo/`)**, a hardened `MEMORY_ENVELOPE.md` data model enforcing append-only raw transcripts via SQLite triggers (`trg_memories_raw_append_only` + `archiveRawMemory` SAVEPOINT), privacy-preserving HMAC-SHA256 `forgotten_values` tombstones preventing deleted memories from being re-captured, explicit outcome feedback (`hippo outcome --bad` weakening bad rules), consolidation/decay (`hippo sleep`), git-commit lesson mining (`hippo learn --git`), and `PreCompact`/`PostCompact` compaction-resume hooks—validated by pre-registered 29-repo evals showing an 87% drop in repeated corrected mistakes (`docs/evals/2026-12-20-z0-round5-result.md`).
- **Adoption Risk:**
  1. **Mutual Exclusivity with `deja` (`vshulcz/deja-vu`) — CRITICAL FOR PHASE 3:** Directly competes with `deja` for the coding-agent memory MCP + lifecycle hook layer (and with `claude-mem` / `beads`'s `bd prime` if installed together). Do **not** run both `Hippo` and `deja` with active `SessionStart`/`UserPromptSubmit` hooks simultaneously; pick `Hippo` as primary if curated per-repo rules, Markdown reviewability, outcome decay, and `PreCompact`/`PostCompact` snapshots matter most (optionally keeping `deja` MCP-only for historical transcript search).
  2. *Install side effects & Node floor:* Requires Node.js `>=22.16.0` (for built-in `node:sqlite`). Default `hippo init` installs a ~480 MB global Transformers.js embedder (`@huggingface/transformers`), registers a 6:15am scheduled job, creates `.hippo/`, and injects a block into `CLAUDE.md`/`AGENTS.md`. Mitigate in clean/CI-validated repos by passing `hippo init --no-embeddings --no-schedule` (using pure keyword recall with zero model downloads), using either the Claude plugin OR `hippo init` hooks (never both, per README), and verifying `.hippo/` Markdown mirrors against `scripts/validate_skills.py` zero-leak hygiene.
  3. *Schema velocity & smaller community:* Young project (812 stars) with rapid schema churn (`MEMORY_ENVELOPE.md` already at schema v73); mitigate by treating `.hippo/` Markdown mirrors as the portable human-auditable source and keeping `hippo` strictly out-of-process.
- **Evidence Checked:**
  - `gh api repos/kitfunso/hippo-memory` (`spdx_id: MIT`, `language: TypeScript`, `archived: false`, `pushed_at: 2026-12-31T21:22:49Z`)
  - `https://github.com/kitfunso/hippo-memory/blob/master/LICENSE` (MIT License verbatim)
  - `https://github.com/kitfunso/hippo-memory/blob/master/package.json` (v3.46.0, `node >=22.16.0`, `"dependencies": null`, `"optionalDependencies": null`)
  - `https://github.com/kitfunso/hippo-memory/blob/master/MEMORY_ENVELOPE.md` (schema v14/v15/v44/v73: `trg_memories_raw_append_only`, `archiveRawMemory`, HMAC-SHA256 `forgotten_values` tombstones)
  - `https://github.com/kitfunso/hippo-memory/blob/master/extensions/claude-code-plugin/hooks/hooks.json` (`SessionStart`, `UserPromptSubmit`, `PreCompact`, `PostCompact`)
  - `https://github.com/kitfunso/hippo-memory/blob/master/.claude-plugin/marketplace.json` and `integrations/`
  - `https://github.com/kitfunso/hippo-memory/tree/master/src/store/sqlite` and `src/domain/consolidate` (`decay.ts`, `sleep.ts`, `conflicts.ts`, `tombstones.ts`)
  - `https://github.com/kitfunso/hippo-memory/blob/master/README.md` (29-repo pre-registered eval tables referencing `docs/evals/`)

---

## Competing Memory-Layer Comparison (For Phase 3 Synthesis)

Both `ADOPT` candidates in `08-memory` are **MIT-licensed, zero-runtime-dependency, local-first, LLM-free on the default path**, and cover our exact multi-harness matrix—making them **mutually exclusive as primary lifecycle-hook injectors** (and only safely paired if `deja` is constrained to MCP-only historical search):

| Dimension | **deja** (`ADOPT`) | **Hippo** (`ADOPT`) | **beads** (`ABSORB` / optional task CLI) | **claude-mem** (`ABSORB`) |
|---|---|---|---|---|
| **Primary Role** | Passive retroactive transcript search across 40+ harnesses | Active per-repo curated rule/lesson store + compaction hooks | Dolt-backed issue/task dependency DAG + `bd prime` | Active LLM-compressed session observer daemon |
| **Runtime & Deps** | Single Go binary (**0 deps**) | Node `>=22.16` `node:sqlite` (**0 npm deps**) | Go binary w/ embedded Dolt MySQL server | Node + Bun worker + SQLite + Chroma + LLM calls |
| **Day-Zero Recall** | Yes (indexes existing transcripts on disk) | Partial (`hippo learn --git` / `hippo import`) | No (forward-only task graph) | No (starts empty; forward-only) |
| **Repo Artifacts** | None (index in `~/.cache/deja/`) | `.hippo/` SQLite + git-committable Markdown mirrors | `.beads/` Dolt DB (or `--stealth`) | `~/.claude-mem/` daemon DB |
| **Compaction / Decay** | Passive retrieval (`PostToolUseFailure`, `deja ctx`) | `PreCompact`/`PostCompact` hooks + `hippo outcome` + `hippo sleep` decay | Tiered LLM `compactor.go` on closed tasks | AI observation compression |
| **Secret Hygiene** | Index-time redaction + `deja doctor --fail-on-secrets` CI gate | Append-only raw archive + HMAC-SHA256 `forgotten_values` tombstones | Env-only credential guidance | Redaction in `claude-mem-lite`; opt-out telemetry in full runtime |
| **Overlap with `mosan-core`** | Complementary (cross-repo raw transcript archive) | Direct runnable counterpart to `mosan-core` SQLite lesson memory | Complementary task-DAG layer (`po-sm-sharding` / `factory-orchestrator`) | Patterns only (hooks & `claude-mem-lite` decision history) |
