# Agent Harness Ecosystem Audit Report: `matt-degraffenreid/agent-skills`

- **Target Repository:** `matt-degraffenreid/agent-skills` (`v1.1.0`, `Apache-2.0`)
- **Baseline Profile:** [`.audit/repo-profile.md`](./repo-profile.md) — **47** canonical `SKILL.md` skills, **43** `references/` + **4** `lenses/` files, **27** bundled pure-stdlib Python 3.11+ CLI gates, **5** repo scripts (`scripts/`), **24** `unittest` files (`tests/`), **0** third-party runtime dependencies.
- **Source Catalog Audited:** [`RyanAlberts/best-of-Agent-Harnesses`](https://github.com/RyanAlberts/best-of-Agent-Harnesses) (commit `50e8fcd02e9902a95e226ccd979971105f4924c0`, stars snapshot `2026-12-27`, **198** projects across **12** categories and **15** evaluated batches in `.audit/results/*.md`).
- **Audit Date (UTC):** `2026-12-31`

---

## Executive Summary

### Scope, Methodology & Decision Lens
Every one of the **198** repositories in `.audit/catalog.json` was evaluated against `.audit/repo-profile.md` using a strict two-pass filter across 15 category-partitioned batches:
- **Pass 1 (Fast Triage):** Screened catalog metadata, license compatibility, stack alignment, maintenance status, and overlap against our 47 existing skills, immediately **REJECT**ing wrong-ecosystem UI/low-code suites, redundant prompt packs, archived/dead repos, and unlicensed/incompatible tools.
- **Pass 2 (Deep Check):** Inspected live GitHub repositories, `LICENSE` files, package manifests, architecture docs, and source modules for every surviving candidate before assigning **ADOPT** (standalone external CLI/MCP/sandbox/eval companion strictly preserving our zero-dependency stdlib core and Apache-2.0 license policy) or **ABSORB** (concrete architectural mechanism, schema, or algorithm worth porting into our Markdown skills, pure-stdlib Python gates, or optional proposed layers).

### Verdict Breakdown by Category (198 / 198 Reconciled)

| # | Category | Total | `ADOPT` | `ABSORB` | `REJECT` | Key Signal |
|---:|---|---:|---:|---:|---:|---|
| 1 | `progressive-disclosure` | 7 | 1 | 2 | 4 | Reversible tool-output compression (`Headroom`) + FTS5/two-stage tool discovery |
| 2 | `coding-agent-products` | 32 | 2 | 18 | 12 | Highest density of hook protocols, holdout skill evals, sandboxes & durable sessions |
| 3 | `coding-harness-configs` | 20 | 0 | 12 | 8 | Zero-dep skill-trigger evals, supply-chain safety scanners, cross-IDE `hooks.json` |
| 4 | `personal-agent-runtimes` | 14 | 0 | 8 | 6 | Compaction checkpoints, Lethal-Trifecta taint/egress gates, A/B skill benchmarks |
| 5 | `frameworks` | 27 | 0 | 11 | 16 | Composable middleware hooks, delta checkpoints, HMAC replay, stdlib overlap linter |
| 6 | `multi-agent` | 29 | 2 | 12 | 15 | Detached multi-CLI runtime (`herdr`), verified graph runner (`zeroshot`), pure-stdlib `icons8/hub` |
| 7 | `plugins-mcp-cli` | 18 | 4 | 5 | 9 | Highest `ADOPT` concentration: MCP bridge/inspector, Microsoft AGT hooks, AST search |
| 8 | `memory` | 7 | 2 | 4 | 1 | Zero-dep runnable memory companions (`Hippo`, `deja`) + bi-temporal/lesson-gate patterns |
| 9 | `evaluation` | 19 | 1 | 9 | 9 | Clear eval runner winner (`inspect_ai` w/ native `SKILL.md`), judge calibration & TRAIL taxonomy |
| 10 | `observability` | 4 | 0 | 4 | 0 | No live prod traffic to monitor; high-value tree digests, paired stats & Open→Axial analysis |
| 11 | `research-task` | 6 | 0 | 4 | 2 | Skill static scanner + expiring SHA-256 waivers (`DeerFlow`), perturbation meta-testing |
| 12 | `libraries-sdks` | 15 | 2 | 5 | 8 | Production sandboxes (`E2B`, `kubernetes-sigs/agent-sandbox`) + `pydantic-ai`/`Cloudflare` patterns |
| | **TOTAL** | **198** | **14 (7.1%)** | **94 (47.5%)** | **90 (45.5%)** | **100% coverage; 0 missing, 0 duplicates, 0 disallowed licenses in `ADOPT`** |

### Strategic Roadmap (Closing `.audit/repo-profile.md` §5 Gaps Without Breaking Stdlib Purity)
`matt-degraffenreid/agent-skills` has a major competitive advantage: **zero external runtime dependencies** across 56 canonical Python files and portable multi-harness packaging. Every adopted tool MUST stay strictly **out-of-process** (external CLI, isolated `uvx`/`uv tool` env, optional plugin, or cluster CRD) so core scripts and `scripts/validate_skills.py` remain 100% pure stdlib Python 3.11+.

1. **Wave 0 — Zero-Dep Core Hygiene & $0 Static Evals (Immediate, Pure Stdlib):**
   - Port pure-stdlib TF-IDF pairwise skill-description collision checks (`agent-squad`, `addyosmani/agent-skills`), supply-chain safety scanning (`wshobson/agents`), length-framed SHA-256 skill-tree digests (`MLflow`), expiring SHA-256 waivers (`DeerFlow`), and README/CLI-flag parity (`inspect_evals`) into `scripts/validate_skills.py`.
   - Backfill missing unit tests (`tests/`) for the 4 currently untested scripts (`check_atomic_commit.py`, `check_doc_style.py`, `sdd_kickoff_tool.py`, `check_sdd_spec.py`) using seeded AST mutation fixtures (`swe-smith`) and monotonic perturbation meta-tests (`gpt-researcher`).
2. **Wave 1 — Portable Host Hooks & Optional MCP Bridge (High Leverage):**
   - Introduce a *proposed* `hooks/` layer generated by `scripts/generate_plugins.py` and `scripts/build_gemini_extension.py`, porting pure-stdlib fail-closed `PreToolUse`/`PostToolUse`/`Stop` guards (`icons8/hub`, `Gemini CLI`, `planning-with-files`, `GStack`, `get-shit-done`) alongside optional companion adoption of **Agent Governance Toolkit** (`microsoft/agent-governance-toolkit`).
   - Stand up an isolated optional `mcp-bridge/` *(proposed)* built on **MCP Python SDK** (`modelcontextprotocol/python-sdk`, verified with **MCP Inspector**) exposing our 27 stdlib gates as typed MCP tools and our 47 skills as `skill://` resources.
3. **Wave 2 — Live Skill Evals & Runnable Memory/Context Layer:**
   - Stand up an isolated `evals/` *(proposed)* workflow powered by **Inspect AI** (`UKGovernmentBEIS/inspect_ai`) using native `agentskills.io` `SKILL.md` support, paired-run holdout discipline (`Codewhale`, `Anthropic Skills`), and our 27 stdlib gates as hard Stage-1 reward gates (`letta-evals`, `Ouroboros (Q00)`).
   - Pick **one** primary memory/context companion (**Hippo** for curated per-repo Markdown rules + compaction hooks, or **deja** for zero-config cross-harness transcript recall) and optionally pair **Headroom** (`uvx headroom mcp serve`) + **cocoindex-code** (`ccc mcp`) for lossless compression and multi-language AST search.
4. **Wave 3 — Execution Sandboxing & Autonomous SDLC Orchestration:**
   - Pair our 10 prose-only `autonomous-sdlc-skills` with **herdr** (fast local multi-CLI PTY/worktree supervisor) or **zeroshot** (statically verified typed cyclic graph runner wrapping our 27 CLI gates as zero-token script nodes), backed by **one** chosen sandbox tier (**AgentBox** for local Docker/VZ + host credential proxy, **E2B** for turnkey Firecracker microVMs, or **kubernetes-sigs/agent-sandbox** for K8s CI/enterprise fleets).

---

## 1. Top ADOPT Candidates

All **14 `ADOPT` candidates** across the 15 audited batches have been license-verified as **Apache-2.0-compatible** (`MIT`, `Apache-2.0`, or dual `Apache-2.0 / MIT`), actively maintained, and integrable strictly out-of-process without adding a single third-party dependency to `agent-skills`'s pure-stdlib Python core.

### Master Ranking Table (Impact vs. Integration Effort)

| Rank | Project | Category | Verified License | Impact | Integration Effort | Integration Surface | `.audit/repo-profile.md` §5 Gap Closed | Primary Adoption Risk |
|---:|---|---|---|---|---|---|---|---|
| 1 | [**inspect_ai**](https://github.com/UKGovernmentBEIS/inspect_ai) | `evaluation` | `MIT` | Critical | Low–Medium | Isolated `uvx`/venv CLI (`inspect eval/score/view`) + `SandboxAgentBridge` | Live agent/skill-trigger & trajectory evals (native `agentskills.io` `SKILL.md` tool) | Transitive deps must stay quarantined in `evals/` *(proposed)*; live API cost/variance in CI |
| 2 | [**Agent Governance Toolkit**](https://github.com/microsoft/agent-governance-toolkit) | `plugins-mcp-cli` | `MIT` | High | Low | Native `hooks.json` plugins (Claude/Codex/Copilot/[redacted-ide]) + Python `agent-sandbox` | Host hooks (`PreToolUse`/`UserPromptSubmit`) + runtime YAML policy & sandbox enforcement | Rapid v4→v5 `agent-control-spec` churn; split Node (`.mjs`) hooks vs. Python sandbox install |
| 3 | [**MCP Python SDK**](https://github.com/modelcontextprotocol/python-sdk) | `plugins-mcp-cli` | `MIT` | High | Medium | Isolated optional `mcp-bridge/` *(proposed)* stdio/HTTP server (`uvx --with "mcp[skills]"`) | Unified MCP bridge exposing all 27 stdlib gates + 47 `skill://` resources | Must never be imported by core `scripts/`; `mcp.extensions.skills` is provisional/Beta in v2.x |
| 4 | [**Hippo**](https://github.com/kitfunso/hippo-memory) | `memory` | `MIT` | High | Low | Zero-npm-dep Node ≥22.16 CLI + 13-tool stdio MCP + `PreCompact`/`PostCompact` hooks | Concrete runnable memory/context engine (closest counterpart to `mosan-core`) | **Mutually exclusive** w/ `deja` hooks; pass `--no-embeddings --no-schedule` to avoid 480 MB download; fast schema velocity (v73) |
| 5 | [**deja**](https://github.com/vshulcz/deja-vu) | `memory` | `MIT` | High | Low | Zero-dep single Go binary CLI + `deja mcp` + hooks + `deja doctor --fail-on-secrets` | Day-zero retroactive transcript recall across 40+ harnesses + CI secret gate | **Mutually exclusive** w/ `Hippo` hooks; reads local session transcripts (use `DEJA_OFFLINE=1` & exclusions) |
| 6 | [**Headroom**](https://github.com/headroomlabs-ai/headroom) | `progressive-disclosure` | `Apache-2.0` | High | Low | Out-of-process `uvx headroom mcp serve`, CLI wrapper, or local HTTP proxy (`HEADROOM_OFFLINE=1`) | Concrete context-budget / reversible tool-output compression (`SmartCrusher`, `CodeCompressor`, CCR) | Compiled Rust PyO3 wheel requirement; keep `headroom learn` restricted to gitignored `CLAUDE.local.md` |
| 7 | [**cocoindex-code**](https://github.com/cocoindex-io/cocoindex-code) | `plugins-mcp-cli` | `Apache-2.0` | High | Low–Medium | Standalone `uv tool` CLI + stdio MCP (`ccc mcp`) + multi-harness `hooks.json` bundle | Multi-language tree-sitter/AST semantic code search beyond Python-only gates | Alpha classifier; `[full]` pulls ~1 GB local embeddings; `.cocoindex_code/` needs `.gitignore` hygiene |
| 8 | [**herdr**](https://github.com/herdrdev/herdr) | `multi-agent` | `Apache-2.0` | High | Low | Single zero-Electron Rust daemon CLI + JSON-schema socket `wait` API | Detached multi-agent PTY runtime & git worktree lanes across 22 coding CLIs | PTY + worktree isolation only (no kernel/network sandbox); TUI detection manifests can drift |
| 9 | [**zeroshot**](https://github.com/the-open-engine/zeroshot) | `multi-agent` | `MIT` | High | Medium | Standalone Rust CLI (`*.graph.json` + `runtime.json`) with zero-token `script` nodes | Live verified graph runner for our 10 prose-only `autonomous-sdlc-skills` + 27 CLI gates | Fast-evolving `openengine.graph.full/v1` schema; requires authoring companion graph templates |
| 10 | [**AgentBox**](https://github.com/madarco/agentbox) | `coding-agent-products` | `MIT` | High | Medium | Standalone Node ≥22.15 CLI wrapping local Docker/Apple VZ or cloud boxes + host-tool proxy | Local execution sandbox mounting synced skills + credential-free box-to-host CLI proxy | **Mutually exclusive** w/ `E2B` & K8s `agent-sandbox`; requires Docker/VZ + Node ≥22.15; young repo (617 stars) |
| 11 | [**MCP Inspector**](https://github.com/modelcontextprotocol/inspector) | `plugins-mcp-cli` | `Apache-2.0 / MIT` | Medium | Low | Standalone `npx @modelcontextprotocol/inspector --cli` black-box protocol tester | Deterministic wire-protocol conformance testing for our proposed MCP bridge | Conditional on building `mcp-bridge/` *(proposed)*; needs Node ≥22 in optional CI job; avoid headless secret storage |
| 12 | [**YYLO**](https://github.com/yylo-dev/yylo) | `coding-agent-products` | `MIT` | Medium | Low–Medium | Zero-dep static Rust CLI (`yylo`/`yy`, `yylo-flow`) wrapping Git hooks/checkpoints/merge-tree | Native zero-token Git safeguard hooks, `AGENTS.md` token checks & Merkle check receipts | Early-stage (69 stars, v0.4); requires Git ≥2.38 + Rust build; launcher shortcuts favor `pi`/`codex`/`agy` |
| 13 | [**E2B**](https://github.com/e2b-dev/E2B) | `libraries-sdks` | `Apache-2.0` (`MIT` CLI) | High | Medium | Standalone `@e2b/cli` + optional out-of-band Python ACP Firecracker microVM bridge | Turnkey hardware-virtualized microVM sandbox for untrusted code & live evals | **Mutually exclusive** w/ `AgentBox` & K8s `agent-sandbox`; default cloud workflow requires metered `E2B_API_KEY` |
| 14 | [**Agent Sandbox**](https://github.com/kubernetes-sigs/agent-sandbox) | `libraries-sdks` | `Apache-2.0` | High (at scale) | High | Self-hosted Kubernetes CRD controller (`SandboxWarmPool`, `RuntimeClass` gVisor/Kata) | Cluster-scale multi-tenant sandbox orchestration for autonomous SDLC/eval fleets | **Mutually exclusive** w/ `AgentBox` & `E2B`; requires K8s cluster with gVisor/Kata + `NetworkPolicy` ops overhead |

### Mutually Exclusive Options & Decision Matrix

Do **not** adopt overlapping tools simultaneously—running duplicate hook injectors, sandboxes, or eval runners causes prompt-budget bloat, conflicting policies, and maintenance drift. Use the decision matrices below to pick **one** winner per layer:

#### A. Competing Memory & Recall Layers (`Hippo` vs. `deja`)
Both are MIT-licensed, zero-runtime-dependency, local-first, and LLM-free on the default path, and both wire `SessionStart`/prompt hooks + MCP servers into our exact multi-harness matrix. **Never enable both hook suites simultaneously.**

| Decision Criterion | **Hippo** (`kitfunso/hippo-memory`) | **deja** (`vshulcz/deja-vu`) | Recommendation |
|---|---|---|---|
| **Best For** | Curated, git-reviewable per-repo rules/lessons + `PreCompact`/`PostCompact` recovery + outcome decay | Day-zero passive search across existing transcripts from 40+ harnesses with zero repo artifacts | **Default Primary:** Choose **Hippo** (`hippo init --no-embeddings --no-schedule`) as the runnable counterpart to `mosan-core` when per-repo learning & compaction hooks matter most. |
| **Runtime Footprint** | Node `>=22.16` built-in `node:sqlite` (0 npm deps) | Single Go 1.25 binary (0 Go deps) | **Low-Friction / Zero-Repo-Artifact Alternative:** Choose **deja** if you want zero repo files (`.hippo/` absent) and CI secret scanning (`deja doctor --fail-on-secrets`). |
| **Safe Hybrid Composition** | Active lifecycle hooks + `.hippo/` Markdown mirror | **MCP-only / hooks disabled** (`deja mcp`) strictly for retroactive cross-repo transcript search | Only combine them if **Hippo** owns all lifecycle hooks and **deja** runs strictly in **MCP-only** mode. |

#### B. Competing Execution Sandboxes (`AgentBox` vs. `E2B` vs. `kubernetes-sigs/agent-sandbox` vs. `agent-governance-toolkit`'s `agent-sandbox`)
Pick **one** primary isolation boundary matched to your deployment topology:

| Sandbox Option | Isolation Mechanism | Best Deployment Topology | Credential / Egress Story | Trade-off vs. Alternatives |
|---|---|---|---|---|
| **AgentBox** (`MIT`) | Local Docker / Apple VZ (plus optional cloud backends) | Solo developer workstation & local multi-harness runs (Claude/Codex/Pi/[redacted-ide]) | Built-in **box-to-host CLI proxy** (`docs/host-tools.md`) keeps `gh`/`aws`/`kubectl` secrets on host | Easiest local multi-harness mount for our synced skills; depends on Docker/VZ + Node ≥22.15 |
| **E2B** (`Apache-2.0` / `MIT` CLI) | Hardware-virtualized Firecracker microVMs (ACP bridge) | Fast-start CI eval jobs & untrusted code runs with zero cluster ops | Programmatic tool-permission callbacks via `e2b-acp`; full VM isolation | Stronger kernel boundary than Docker without K8s ops, but metered SaaS (`E2B_API_KEY`) unless self-hosting `e2b-dev/infra` |
| **Agent Sandbox** (`kubernetes-sigs/agent-sandbox`, `Apache-2.0`) | Kubernetes CRDs (`SandboxWarmPool`) + `RuntimeClass` (gVisor/Kata) | Enterprise / self-hosted Kubernetes SDLC worker & eval fleets | Cluster `NetworkPolicy` + RBAC (`docs/security/threat_model.md`); app-layer egress sits above | Best self-hosted multi-tenant scale & pause/resume persistence; overkill for a laptop |
| **AGT `agent-sandbox`** (`microsoft/agent-governance-toolkit`, `MIT`) | Python policy-enforced execution wrapper + host `hooks.json` | Lightweight host-level policy enforcement when full VM/container isolation isn't active | Declarative YAML `policy-engine` / `agent-control-spec` across Claude/Codex/Copilot/[redacted-ide] | **Complements** VM/container sandboxes as a host hook/policy layer, but does **not** replace Firecracker/gVisor/Docker kernel isolation |

#### C. Competing CLI Orchestrators & Git Safeguards (`herdr` vs. `zeroshot` vs. `YYLO`)
These three standalone Rust CLIs solve adjacent but overlapping pieces of local multi-agent orchestration:

| Tool | Primary Job | Overlap / Exclusivity | When to Pick |
|---|---|---|---|
| **herdr** (`Apache-2.0`) | Detached PTY session daemon, per-lane git worktrees, blocking socket `wait`, 22-CLI live status detection | Competes with `zeroshot` for outer CLI session/worktree ownership | Pick **herdr** for **interactive/ad-hoc multi-agent swarming** where a lead agent supervises parallel Claude/Codex/Cursor/Gemini/Pi panes. |
| **zeroshot** (`MIT`) | Statically verified typed cyclic graphs (`*.graph.json`), zero-token `script` gate nodes, finite-enum verifier reducers, SQLite checkpoints | Competes with `herdr` as the outer workflow runner for `autonomous-sdlc-skills` | Pick **zeroshot** for **deterministic repeatable SDLC pipelines** wiring our 27 Python CLI gates as zero-token nodes between `dev-station` and `qa-station`. |
| **YYLO** (`MIT`) | Zero-token Git `pre-commit`/`pre-push` safeguards, `AGENTS.md` token-budget doctor, `git stash create` checkpoints, zero-checkout `git merge-tree` + Merkle check receipts | Overlaps `herdr`/`zeroshot` only if using its `pi`/`codex`/`agy` launcher; Git hook/checkpoint/receipt subcommands are **composable** | Pick **YYLO** strictly for its harness-agnostic Git hooks/checkpoints/Merkle receipts (or absorb those patterns cleanly into stdlib Python if 69-star maturity is a concern). |

#### D. Evaluation Runner & Observability Stack (`inspect_ai` vs. Absorbed Alternatives)
Standardize on **one** primary eval runner to avoid fragmented datasets, scorers, and CI workflows:
- **Winner (`ADOPT`): `UKGovernmentBEIS/inspect_ai` (`MIT`)** — Only candidate combining Python 3.11+ parity, native `agentskills.io` `SKILL.md` tool loading (`src/inspect_ai/tool/_tools/_skill/`), `SandboxAgentBridge` for evaluating real coding CLIs, tamper-evident eval logs, and Harbor log format interoperability.
- **Absorbed / Mutually Exclusive Runners (Do Not `ADOPT`):**
  - **Harbor** (runner behind `Terminal-Bench`): competes directly with `inspect_ai` (absorb `Terminal-Bench`'s planted-defect rubric regression & separate verifier container instead).
  - **Letta Evals** (`letta-ai/letta-evals`): vendor-locked to Letta targets (absorb logical-AND multi-grader YAML composition instead).
  - **MLflow** (`mlflow/mlflow`, `Apache-2.0`): tier-4 ML monolith whose `mlflow.genai.evaluate` collides with `inspect_ai`; *conditional note*: if a separate live production agent runtime is ever built outside `agent-skills` and needs a zero-Docker Apache-2.0 observability UI, `MLflow` on `sqlite:///mlflow.db` is the cleanest fallback (mutually exclusive with `Opik`, `Langfuse`, and `Arize Phoenix`).
  - **Opik** (`comet-ml/opik`, 10+ container Java/ClickHouse stack), **Langfuse** (6+ container open-core MIT + proprietary `ee/`), and **Arize Phoenix** (`Elastic-2.0` + `IP_NOTICE` patents): no live production traffic exists in `agent-skills`; absorb their trace/judge algorithms only.

#### E. Complementary Non-Competing `ADOPT` Tools (Stackable With Any Choice Above)
- **`MCP Python SDK` + `MCP Inspector`:** Pair together when building our optional `mcp-bridge/` *(proposed)* (`MCP Python SDK` serves the 27 gates + 47 `skill://` resources; `MCP Inspector` runs black-box CLI protocol conformance checks).
- **`Headroom` (`Apache-2.0`):** Orthogonal context-compression layer (`uvx headroom mcp serve` with `HEADROOM_OFFLINE=1`) that trims verbose JSON/AST outputs from our 27 gates before they bloat any host harness window.
- **`cocoindex-code` (`Apache-2.0`):** Orthogonal multi-language AST semantic code-search CLI/MCP (`ccc mcp`) closing our Python-only AST blind spot during `codebase-recon` and `dev-station` work.

---

## 2. Top ABSORB Patterns (Grouped by Architectural Concern)

The **94 `ABSORB` repositories** yield reusable engineering mechanisms that close `.audit/repo-profile.md` §5 gaps without adding external dependencies to our pure-stdlib Python + Markdown core. Below, every pattern is grouped by **architectural concern** (never by repo), citing concrete mechanisms, verified upstream file paths, explicit **Clean-Room Notices** for any non-permissive source, and exact verified target paths in `matt-degraffenreid/agent-skills`.

### 2.1 Context Engineering, Progressive Disclosure & Compaction

1. **Verbatim Spill Locators & Error-Preserving Output Clipping**
   - *Mechanism:* Replace oversized tool outputs with compact head/tail previews plus an opaque content-addressed locator (`SpillLocator` / `result_id` / SHA-256 blob digest), explicitly preserving diagnostic keys (`status`, `error`, `error_message`, `isError`), enforcing strict read/search caps (`READ_MAX_LINES=400`, subprocess-timeout regex search to defeat ReDoS), only offloading the trailing contiguous batch of fresh tool results so historical transcript hashes stay immutable, and supporting main-branch-diffed test/command cleaners.
   - *Verified Upstream Sources:*
     - `deepseek-ai/deepseek-harness` (`MIT`): `docs/subsystems/spill.md`, `packages/spill/spill/src/types.ts` (`SaveTextSpill`, `SpillLocator` fork inheritance)
     - `agno-agi/agno` (`Apache-2.0`): `libs/agno/agno/offload/store.py`, `_scan.py` (`DEFAULT_THRESHOLD_CHARS=16_000`, `SEARCH_TIMEOUT_SECONDS=10.0`)
     - `google/adk-python` (`Apache-2.0`): `src/google/adk/plugins/_tool_output_clipping_plugin.py` (error-key preservation + artifact spill)
     - `deepset-ai/haystack` (`Apache-2.0`): `haystack/hooks/tool_result_offloading/hooks.py` (`_fresh_tool_results_start`)
     - `langchain-ai/deepagents` (`MIT`): `libs/deepagents/deepagents/middleware/_blob_offload.py`, `_message_eviction.py`, `_overflow_clip.py`
     - `intentic/intentic` (`MIT`): `_sandbox/output-cleaners/README.md`, `_sandbox/output-cleaners/src/`
     - `langchain-ai/langchain` (`MIT`): `libs/langchain_v1/langchain/agents/middleware/context_editing.py` (`ClearToolUsesEdit`)
   - *Target in `agent-skills`:* `orchestrator-working-memory-budget/references/orchestrator-tax-and-context-budgets.md`, `orchestrator-working-memory-budget/scripts/check_orchestration_budget.py`, `coding-agent-harness-engineering/SKILL.md`.

2. **Prefix-Cache-Preserving Compaction, Fixed 9-Section Checkpoints & Cache-Bust Economics**
   - *Mechanism:* Freeze static system prompts and tool schemas (disclosing mid-conversation tools/skills inline via anchored blocks instead of mutating `request.tools`); restrict history rewrites to canonical `turn === 0` or post-tool boundaries (`contextTokens > contextWindow - reserveTokens`); route one-shot tool-less compaction to a separate cheap model (or disable prompt-cache writes during summarization) so compaction never evicts the primary prefix cache; enforce a deterministic **9-section compaction checkpoint** (`Goal`, `Pending asks`, `In progress`, `Next`, `Done`, `Decisions`, `Constraints`, verbatim `Exact identifiers`, `Unverified`); account for context budgets per slot (`system`, `core_memory`, `tools`, `history`); and monitor provider cache-bust collapses (`>5%` and `>=2,000` tokens) plus idle-TTL expiry.
   - *Verified Upstream Sources:*
     - `earendil-works/pi` (`MIT`): `packages/coding-agent/docs/compaction.md`, `docs/session-format.md` (`CompactionEntry`, `BranchSummaryEntry`, prompt-cache-write suppression)
     - `Primordial-Order/Tianshu-harness` (`Apache-2.0`): `docs/compaction-tuning.md`, `src/compact/{boundary-archive.ts,context-collapse.ts,staleness-detect.ts}` (`turn===0` rewrites, cheap-model compaction)
     - `openclaw/openclaw` (`MIT`): `docs/concepts/compaction.md`, `docs/concepts/context-engine.md` (fixed 9-section checkpoint + background/idle compaction)
     - `thefalconry/talon` (`Apache-2.0`): `docs/cache-economics.md` (prefix byte fingerprints & idle-TTL compaction)
     - `pydantic/pydantic-ai` (`MIT`): `docs/harness/warn-on-cache-busts.md`, `pydantic_ai_slim/pydantic_ai/_cache_health.py`
     - `langchain-ai/deepagents` (`MIT`): `libs/deepagents/deepagents/middleware/_tool_disclosure.py`, `skills.py`
     - `letta-ai/letta` (`Apache-2.0`, `archive` branch): `letta/services/context_window_calculator/context_window_calculator.py`
   - *Target in `agent-skills`:* `orchestrator-working-memory-budget/SKILL.md`, `orchestrator-working-memory-budget/references/orchestrator-tax-and-context-budgets.md`, `durable-agent-execution/references/wal-replay-and-idempotency.md`, `domain-oriented-observability/SKILL.md`.

3. **Active Two-Stage Tool/Skill Discovery & Token-Budgeted Personalized Repo Maps**
   - *Mechanism:* Replace eager flat tool/file dumps with (a) **active two-stage hierarchical discovery**—Stage 1 ranks coarse collection/server summaries (`max(description, summary)`), Stage 2 scores candidate tools only inside top-K collections via non-linear joint fusion `(server_score * tool_score) * max(server_score, tool_score)` and emits strict `additionalProperties: False` JSON schemas; (b) **model-org-aware `SKILL.md` frontmatter disclosure** (`<available_skills>` XML for Anthropic vs. Markdown lists elsewhere); and (c) **personalized PageRank + git co-change boosted repository maps** binary-searched to fit an exact token budget, plus the **RLM 3-state evidence discipline** separating *Loaded*, *Emitted*, and *Programmatically scanned* data.
   - *Verified Upstream Sources:*
     - `xfey/MCP-Zero` (`MIT`): `MCP-zero/matcher.py` (`match_servers` L135–183, `match_tools` L185–238), `MCP-zero/reformatter.py`, `MCP-zero/prompt_guide/system_ours_mcptools.prompt`
     - `Aider-AI/aider` (`Apache-2.0`): `aider/repomap.py` (`get_tags_raw` L279, `get_ranked_tags` L365, `nx.pagerank` L525, `get_ranked_tags_map` L576)
     - `github/github-mcp-server` (`MIT`): `pkg/tooldiscovery/search.go` (weighted search capped at `DefaultMaxSearchResults=3`)
     - `brekkylab/ailoy` (`Apache-2.0`): `src/agent/skill.rs`
     - `PrimeIntellect-ai/prime-agent` (`MIT`): `skills/rlm-review-evidence/SKILL.md`
     - `proxysoul/Empryo` (**RESTRICTED — `LicenseRef-Empryo-1.0`**): `mintlify-docs/concepts/repo-map.mdx` — **Clean-Room Notice:** Proprietary/source-available license; absorb *only* the high-level concept of boosting repo-map rankings with `git log` co-change frequency and recent-turn edits; zero code, prompt, or data-structure copying.
     - `mksglu/context-mode` (**RESTRICTED — `Elastic-2.0`**): `src/core/compaction/{candidates,score,recall,render}.ts` — **Clean-Room Notice:** Elastic License 2.0 bars adoption and copying; re-implement `PreCompress` ~2 KB continuity snapshot concept purely clean-room in stdlib Python/Markdown.
   - *Target in `agent-skills`:* `codebase-recon/SKILL.md`, `codebase-recon/references/recon-checklists.md`, `agent-authoring/SKILL.md`, `llm-dsl-and-structured-boundaries/SKILL.md`, `adversarial-diff-review/SKILL.md`, `mcp-bridge/` *(proposed)*.

---

### 2.2 Host Hooks, Lifecycle Enforcement & PreToolUse Guards

1. **Cross-Harness Normalized Hook Schemas, Exit-Code Contracts & Fail-Closed Semantics**
   - *Mechanism:* Standardize one portable hook definition model across Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI, and Grok Build using: (a) stdin/stdout JSON contract with exit code `0` = parse JSON decision, `2` = deterministic System Block with `stderr` reason, plus `stop_hook_active` recursion guards and `JCODE_HOOKS_DISABLED=1` / `PLANNING_DISABLED=1` CI opt-outs; (b) 4-type priority-ordered hooks (`command | prompt | http | agent`) with regex `matcher`, `timeout_seconds`, `async: true` for non-blocking observers, and `sequential` for blocking gates; (c) **fail-closed panic-redacting post-hooks** (stripping both raw tool output and hook error text if a post-hook crashes); (d) single-file polyglot Unix/Windows wrapper (`run-hook.cmd`) + `commandWindows` PowerShell fallbacks; and (e) tagged idempotent install/uninstall/status (`_HOOK_TAG`) + managed-hook registry so upgrades prune orphans without clobbering user hooks.
   - *Verified Upstream Sources:*
     - `google-gemini/gemini-cli` (`Apache-2.0`): `docs/hooks/reference.md`, `docs/hooks/writing-hooks.md`
     - `openai/codex` (`Apache-2.0`): `codex-rs/hooks/src/lib.rs`, `codex-rs/hooks/schema/generated/` (14 typed lifecycle event schemas)
     - `1jehuang/jcode` (`MIT`): `docs/HOOKS.md`, `docs/HARNESS_TOOL_POLICY.md` (shell-free binary execution, 16 KB payload cap, recursion guard, immutable pre-turn session tool ceiling)
     - `HKUDS/OpenHarness` (`MIT`): `src/openharness/hooks/{schemas.py,events.py,executor.py,hot_reload.py}`
     - `OthmanAdi/planning-with-files` (`MIT`): `hooks/hooks.json`, `hooks/codex-hooks.json`, `scripts/build-codex-hooks.py`, `scripts/gate-stop.sh`, `tests/test_{codex,cursor,copilot}_hook*.py`
     - `obra/superpowers` (`MIT`): `hooks/hooks.json`, `hooks/hooks-cursor.json`, `hooks/run-hook.cmd`
     - `brekkylab/ailoy` (`Apache-2.0`): `src/tool/hook.rs`, `src/agent/hook.rs` (`post_hook_failed` secret-safe redaction, `TurnVerdict`)
     - `thedotmack/claude-mem` (`Apache-2.0`): `plugin/hooks/hooks.json`
     - `aiming-lab/AutoHarness` (`MIT`): `autoharness/integrations/claude_code.py`, `examples/constitution.yaml`
     - `open-gsd/gsd-core` (`MIT`): `hooks/managed-hooks-registry.cjs`
     - `mksglu/context-mode` (**RESTRICTED — `Elastic-2.0`**): `hooks/hooks.json`, `src/adapters/table.ts`, `src/core/policy/{decide.ts,lexer.ts,parse.ts}` — **Clean-Room Notice:** Elastic License 2.0; absorb *only* the architectural pattern of a declarative cross-harness event adapter table and regex-free shell-tokenized PreToolUse policy evaluator; zero code or SQL copying.
   - *Target in `agent-skills`:* `hooks/` *(proposed)*, `scripts/generate_plugins.py`, `scripts/build_gemini_extension.py`, `scripts/sync_ide_skills.py`, `coding-agent-harness-engineering/SKILL.md`, `coding-agent-harness-engineering/scripts/audit_harness.py`.

2. **Concrete Pure-Stdlib PreToolUse, PostToolUse & Stop Enforcement Guards**
   - *Mechanism:* Convert prose rules into deterministic host hooks:
     - **Mode & Scope Locks:** `spec_guard` (locks writes to spec files until approved), `critic_guard` (confines read-only reviewers strictly to `Read`/`Grep`/`Glob` inside `criticscope`), `freeze` / `gsd-worktree-path-guard` / `gsd-agent-isolation-guard` (directory/worktree write-scope lock), and `rm_guard` / `careful` (shell-tokenized destructive-command guards that mask commit messages/strings to avoid false positives).
     - **Load-Time Self-Tested Prefix Rules & Declarative Tool Masks:** `prefix_rule` with inline `match`/`not_match` assertions validated at load time + `host_executable` path pinning (`Codex`); `ConditionalRequirement` / `AskPermissionRequirement` compiling run state into pre-turn `Rule(target, allowed, prevent_stop, forced, hidden)` masks (`Bee Agent Framework`); non-sniffing intervention grammar with handler-collision checks (`strands-agents`).
     - **Context-Pressure & Post-Edit Verification Hooks:** `gsd-context-monitor` injecting `additionalContext` pressure warnings; `RequireVerification` / `PostToolUse`-mark + `Stop`-check (`pydantic-ai`, `AI-Driven Dev`) marking tests stale on both structured edits and shell mutations (`sed -i`, `>`, `mv`, `rm`) and blocking premature completion; `PostToolUse` prompt-injection scanning (`gsd-read-injection-scanner`) and model-output secret redaction (`Grok Build`); plus unified untrusted-repo `trusted_folders.toml` gating.
   - *Verified Upstream Sources:*
     - `icons8/hub` (`Apache-2.0`, **Python 3.12+ pure stdlib**): `hooks/{spec_guard.py,critic_guard.py,rm_guard.py,deny_hint.py}`, `core/{criticscope.py,specmode.py}`
     - `garrytan/gstack` (`MIT`): `careful/bin/{check-careful.sh,mask-commit-message.awk,shell-words.awk}`, `freeze/SKILL.md`, `guard/SKILL.md`
     - `open-gsd/gsd-core` (`MIT`): `hooks/{gsd-context-monitor.js,gsd-agent-isolation-guard.js,gsd-worktree-path-guard.js,gsd-read-injection-scanner.js,gsd-secret-read-guard.js}`
     - `openai/codex` (`Apache-2.0`): `codex-rs/execpolicy/README.md` (`prefix_rule`, `host_executable`)
     - `i-am-bee/beeai-framework` (`Apache-2.0`): `python/beeai_framework/agents/requirement/requirements/{requirement.py,conditional.py,ask_permission.py}`
     - `pydantic/pydantic-ai` (`MIT`): `docs/hooks.md`, `docs/harness/require-verification.md`
     - `ai-driven-dev/framework` (`MIT`): `plugins/aidd-dev/hooks/hooks.json`, `scripts/gate-witness.js` (TOCTOU-safe tree-hashed gate witness caching)
     - `xai-org/grok-build` (`Apache-2.0`): `crates/codegen/xai-grok-pager/docs/user-guide/{09-plugins.md,10-hooks.md}`
     - `strands-agents/harness-sdk` (`Apache-2.0`): `harness-py/src/strands_harness/interventions.py`
     - `bytedance/deer-flow` (`MIT`): `backend/packages/harness/deerflow/agents/middlewares/` (`read_before_write_middleware.py`, `dangling_tool_call_middleware.py`, `tool_receipt_middleware.py`)
     - `yc-software/qm` (`MIT`): `docs/SPEC.md` (§ "Band-aid fixes" — ban patching tool/broker bugs with `SKILL.md` prose)
   - *Target in `agent-skills`:* `hooks/` *(proposed)*, `spec-driven-design/SKILL.md`, `adversarial-diff-review/SKILL.md`, `qa-station/SKILL.md`, `dev-station/SKILL.md`, `agentic-security-boundaries/scripts/check_agent_security.py`, `orchestrator-working-memory-budget/SKILL.md`.

3. **Priority-Banded Middleware, `TripWire` Retry-With-Feedback & Graceful Wind-Down Budgets**
   - *Mechanism:* Partition guardrails into latency/priority bands (`1–50` <1ms fail-closed CPU security, `51–100` validation, `101–200` transforms, `201+` observability); distinguish hard aborts from bounded **retry-with-feedback** (`TripWire(retry=True)` / `reject_content` under an explicit `retry-budget`); and emit countdown synthesis nudges (`_STEPS_REMAINING_TEMPLATE`, `_LAST_STEP_TEMPLATE`) before hard cliff stops so agents hand off cleanly instead of dying mid-tool.
   - *Verified Upstream Sources:*
     - `IBM/mcp-context-forge` (`Apache-2.0`): `plugins/{README.md,config.yaml,plugin_parity_config.yaml}`
     - `deepset-ai/haystack` (`Apache-2.0`): `haystack/hooks/protocol.py`, `haystack/hooks/budget/hooks.py` (`TokenBudgetHook`)
     - `langchain-ai/langchain` (`MIT`): `libs/langchain_v1/langchain/agents/middleware/types.py` (`AgentMiddleware`, `JumpTo`, `TracePolicy`)
     - `openai/openai-agents-python` (`MIT`): `src/agents/tool_guardrails.py` (`AllowBehavior`, `RejectContentBehavior`, `RaiseExceptionBehavior`)
     - `Primordial-Order/Tianshu-harness` (`Apache-2.0`): `docs/architecture-overview.md`, `src/hooks/{external-hook-host.ts,hook-frames.ts}`, `src/plan/completion-evidence.ts`
     - `mastra-ai/mastra` (**MIXED — `Apache-2.0` core + proprietary `Mastra Enterprise Edition License v2.0` in `ee/`**): `packages/core/src/agent/trip-wire.ts`, `packages/core/src/processors/retry-budget.ts` — **Clean-Room Notice:** Re-specify `TripWire` retry-with-feedback and processor retry-budget semantics cleanly in Markdown/stdlib Python; zero code copying.
   - *Target in `agent-skills`:* `coding-agent-harness-engineering/SKILL.md`, `coding-agent-harness-engineering/references/harness-taxonomy-and-examples.md`, `spin-watchdog/SKILL.md`, `spin-watchdog/references/cliff-and-reset-contracts.md`, `release-evidence-gate/SKILL.md`.

---

### 2.3 Skill & Agent Evals, Trigger-Collision Testing & Judge Calibration

1. **$0 Deterministic CI Trigger-Collision, Routing & Structural Skill Checks**
   - *Mechanism:* Catch catalog regressions on every PR with zero API cost: (a) pure-stdlib TF-IDF pairwise cosine similarity across all 47 `SKILL.md` descriptions flagging routing collisions (`High`/`Medium`/`Low`); (b) deterministic positive/negative trigger-ranking cases (`evals/cases/<skill>.json`: positive in `top_k=3`, negative never `#1`, `min_confidence` floor); (c) zero-LLM deterministic privilege-escalation regression corpus (`40` cases tested directly against permission/sandbox code); (d) **monotonic perturbation meta-testing** (`FRACTIONS=[0.0, 0.25, 0.50, 0.75, 1.0]`) proving eval metrics degrade monotonically under deterministic corruptions while holding baseline expectations constant; and (e) offline scripted-model CI gates with `--gate <policy.json>` and `--baseline <report.json>`.
   - *Verified Upstream Sources:*
     - `2FastLabs/agent-squad` (`Apache-2.0`): `python/src/agent_squad/agent_overlap_analyzer.py` (pure-stdlib TF-IDF), `classifier_test_tool.py`
     - `addyosmani/agent-skills` (`MIT`): `scripts/run-evals.js`, `evals/README.md`, `evals/skill-impact.md`
     - `zhayujie/CowAgent` (`MIT`): `eval/privesc/{cases.py,harness.py,run.py}`
     - `assafelovic/gpt-researcher` (`Apache-2.0`): `evals/quality_eval/{perturbation.py,base.py,suite.py}`
     - `open-multi-agent/open-multi-agent` (`MIT`): `docs/evaluation-ci.md`, `packages/core/src/eval/{evalset.ts,gate.ts,runner.ts}`
     - `bytedance/deer-flow` (`MIT`): `backend/packages/harness/deerflow/skills/review/eval_schema.py`
   - *Target in `agent-skills`:* `scripts/validate_skills.py`, `evals/` *(proposed)*, `tests-as-data-and-verification-shapes/SKILL.md`, `tests-as-data-and-verification-shapes/scripts/audit_test_architecture.py`, `agent-authoring/SKILL.md`.

2. **Live Paired-Run Holdout, A/B & Journal-Replay Skill Evaluation**
   - *Mechanism:* Evaluate skill changes rigorously under `inspect_ai` (`evals/` *(proposed)*) by combining: (a) **paired-run holdout isolation** pinning baseline/candidate skill hashes and execution receipts with strict rejection conditions (any authorization violation, lost user constraint, or false pass claim rejects regardless of token savings); (b) **4-condition × N-seed A/B sweeps** (`no_skills` vs. `skills_on`) and stratified train/test description optimization; (c) **before/after git-worktree journal replay** replaying real `cut_seq` histories across `--before REV`/`--after REV`; (d) **planted-defect rubric-regression meta-evals** with zero-LLM `oracle`/`nop` plumbing proofs and separate verifier containers; (e) **Gate 0 environment health prechecks** + infra-failure ladder (`detect -> rerun <=2 -> fix infra`) + `K=3` confirmation + sealed holdout unsealing; and (f) **logical-AND multi-grader composition** where deterministic Stage-1 mechanical gates (our 27 Python scripts) hold sole approval authority and LLM judges may only withhold, never approve.
   - *Verified Upstream Sources:*
     - `codewhale-hq/Codewhale` (`MIT`): `docs/SKILL_EVALUATION.md`
     - `anthropics/skills` (`skills/skill-creator/LICENSE.txt` is `Apache-2.0`; no root `LICENSE`): `skills/skill-creator/scripts/{run_eval.py,run_loop.py,improve_description.py,aggregate_benchmark.py}`, `agents/{grader.md,comparator.md,analyzer.md}`
     - `open-jarvis/OpenJarvis` (`Apache-2.0`): `src/openjarvis/evals/skill_benchmark.py`
     - `icons8/hub` (`Apache-2.0`, pure stdlib Python): `evals/{run.py,driver.py,engines_matrix.py}`
     - `harbor-framework/terminal-bench` (`Apache-2.0`): `scripts/rubric-regression/{README.md,generate.py,rubric-regression.yml}`, `docs/SEPARATE_VERIFIER_CONVERSION.md`
     - `EverMind-AI/Raven` (`Apache-2.0`): `docs/specs/self-evolution-loop-sop.md` (§0 Gate 0, infra ladder, `K=3` + sealed holdout)
     - `stanford-iris-lab/meta-harness` (`MIT`): `template/{meta_harness.py,proposer.py,evaluate.py}` (out-of-workspace holdouts, `frontier_val.json`)
     - `letta-ai/letta-evals` (`Apache-2.0`): `examples/reward-composition/{suite.logical-and.yaml,rewards.py}`, `letta_evals/models/specs.py`
     - `Q00/ouroboros` (`MIT`): `src/ouroboros/evaluation/{pipeline.py,executed_evidence.py,reviewer_independence.py}` (`Executor != Reviewer` vendor-independence jury filter)
     - `google-gemini/gemini-cli` (`Apache-2.0`): `docs/behavioral-evals.md`, `evals/{skill_extraction.eval.ts,prompt_injection_mcp.eval.ts,shell_command_safety.eval.ts}`
     - `agno-agi/agno` (`Apache-2.0`): `libs/agno/agno/eval/{suite.py,reliability.py,comparison.py}`
     - `HKUDS/OpenHarness` (`MIT`): `.claude/skills/harness-eval/SKILL.md` (unfamiliar-repo multi-turn tool-trace eval)
     - `google/adk-python` (`Apache-2.0`): `src/google/adk/evaluation/{eval_rubrics.py,_tool_parameter_match_evaluator.py,_eval_case_result_multi_run_aggregator.py}`
     - `pydantic/pydantic-ai` (`MIT`): `pydantic_evals/pydantic_evals/evaluators/agentic.py` (`MaxToolCalls` vs. deferred/failed call semantics)
     - `garrytan/gstack` (`MIT`): `scripts/{eval-flake-rank.ts,eval-compare.ts,eval-readiness.ts}`
   - *Target in `agent-skills`:* `evals/` *(proposed)*, `release-evidence-gate/SKILL.md`, `qa-station/SKILL.md`, `adversarial-diff-review/SKILL.md`, `adversarial-artifact-review/SKILL.md`, `coding-agent-harness-engineering/SKILL.md`.

3. **Statistical Judge Calibration, Anti-Shortcut Drill-In & Typed Evaluator Failures**
   - *Mechanism:* Replace raw accuracy with denominator-distinct metrics (**Recall/TPR**, **FPR**, **False-Discovery Share** backed by raw counts), bootstrap-corrected true failure rates with 95% CIs, exact McNemar/Wilcoxon paired significance tests (`_MIN_TEST_TRACES=10`), and immutable `labelsHash` locked test splits; grade long trajectories via **progressive span-tree drill-in** (`read`/`scan`/`search` + `submit_verdict`, stripping "return verdict now" off-ramps on duplicate calls and flagging zero-read lazy judges) or **overlapping sliding windows** (`window_size=10, overlap=2`); model non-verdict judge failures explicitly (`"refusal" | "invalid_label" | "error"`); and enforce `MINIMUM_RUNS=10` per exact configuration tuple before marking benchmark suites `READY`.
   - *Verified Upstream Sources:*
     - `RyanAlberts/pmstack` (`MIT`): `docs/studio/lib/{metrics.mjs,labels.mjs,toolcalls.mjs}`, `skills/pmstack-evals-checkup/SKILL.md`
     - `mlflow/mlflow` (`Apache-2.0`): `mlflow/cli/scorer_alignment.py`, `mlflow/genai/evaluation/comparison/significance_tests.py`, `mlflow/genai/evaluation/quality_criteria.py`
     - `comet-ml/opik` (`Apache-2.0`): `sdks/python/src/opik/evaluation/suite_evaluators/agentic/loop.py` (`_DEDUP_HINT_TEMPLATE`, zero-read check), `resume/checkpoint.py`
     - `meituan-longcat/vitabench` (`MIT`): `src/vita/evaluator/evaluator_traj.py` (`window_size=10, overlap=2`)
     - `socai-io/jev-social` (`MIT`): `benchmark/{schema.js,summary.js}` (`MINIMUM_RUNS=10`, recursive leak denylist), `src/report.js` (tool-free fail-closed synthesis fallback)
     - `Arize-ai/phoenix` (**RESTRICTED — `Elastic-2.0` + `IP_NOTICE` patents**): `skills/phoenix-judge-alignment/SKILL.md`, `packages/phoenix-evals/src/phoenix/evals/_criteria.py` — **Clean-Room Notice:** Elastic-2.0 + patent-encumbered (`IP_NOTICE`); absorb *only* standard statistical concepts (Recall/FPR/False-Discovery Share reporting, 20–33% stratified holdout, distinct `refusal`/`invalid_label`/`error` states) cleanly in original prose/code; zero code or prose copying.
     - `vostride/agent-qa` (**RESTRICTED — `FSL-1.1-ALv2`**): `skills/agent-qa-knowledge/SKILL.md` — **Clean-Room Notice:** FSL-1.1-ALv2 bars adoption and copying; absorb *only* the address-not-body evidence overview and untrusted-artifact containment principles clean-room.
   - *Target in `agent-skills`:* `evals/` *(proposed)*, `release-evidence-gate/SKILL.md`, `qa-station/SKILL.md`, `tests-as-data-and-verification-shapes/SKILL.md`, `llm-dsl-and-structured-boundaries/SKILL.md`, `factory-postmortem-audit/SKILL.md`.

---

### 2.4 Sandboxing, Egress Control & Secretless Credential Proxying

1. **OS-Native Fail-Closed Sandboxing, Pure-Stdlib Linux BPF Seccomp & AST Guards**
   - *Mechanism:* Pair fail-closed OS isolation (`bubblewrap` + `libseccomp` / `srt` / macOS `seatbelt` / Windows Job Objects) with: (a) a **pure-stdlib Linux `x86_64`/`aarch64` classic-BPF `seccomp` egress blocker** setting `PR_SET_NO_NEW_PRIVS`, denying every non-`AF_UNIX` `socket(2)` with `EACCES`, blocking `io_uring`/`ptrace`/`pidfd_getfd`, and shipping `--check` self-tests; (b) **honest enforcement completeness reporting** (`full` vs. `partial` when kernel ABIs/ACLs degrade) so strict callers fail closed; (c) **per-call ephemeral `/workspace/tool_calls` reconstruction** under `no_new_privileges`; (d) **AST dunder-reflection & operation-ceiling guards** (`nodunder_getattr`, `MAX_OPERATIONS`, `MAX_EXECUTION_TIME_SECONDS`); and (e) **process-lifetime frozen deserialization allowlists** (`HAYSTACK_UNSAFE_DESERIALIZATION` frozen on first load).
   - *Verified Upstream Sources:*
     - `HarnessRouter/harnessrouter` (`Apache-2.0`): `runner/no_network.py` (pure-stdlib BPF seccomp wrapper)
     - `OthmanAdi/planning-with-files` (`MIT`): `secure-planning/offline_sandbox.py` (pure-stdlib fail-closed `bwrap`+`libseccomp`)
     - `Kilo-Org/kilocode` (`MIT`): `packages/kilo-sandbox/src/{bubblewrap.ts,seatbelt-base.ts,kilo-sandbox-network-relay.ts,mutation-protocol.ts}`
     - `HKUDS/OpenHarness` (`MIT`): `src/openharness/sandbox/{adapter.py,path_validator.py}`
     - `deepseek-ai/deepseek-harness` (`MIT`): `docs/subsystems/sandbox.md`, `packages/sandbox/sandbox/src/index.ts` (`full` vs. `partial`)
     - `huggingface/smolagents` (`Apache-2.0`): `src/smolagents/local_python_executor.py`
     - `deepset-ai/haystack` (`Apache-2.0`): `haystack/core/serialization_security.py`
     - `langfuse/langfuse` (**OPEN-CORE — `MIT` core + proprietary `ee/LICENSE`**): `packages/in-app-agent-sandbox-runtime/README.md` — **Clean-Room Notice:** Cited file resides strictly in MIT-licensed core (`ee/` directories are strictly off-limits); re-implement cleanly in Markdown/stdlib Python.
   - *Target in `agent-skills`:* `agentic-security-boundaries/SKILL.md`, `agentic-security-boundaries/references/agentic-security-and-threat-models.md`, `agentic-security-boundaries/scripts/check_agent_security.py`, `coding-agent-harness-engineering/SKILL.md`.

2. **Secretless L7 "Swap-on-Access" Credential Proxy & Monotonic Egress Policy**
   - *Mechanism:* Keep all real API keys and PATs out of sandbox `os.environ` and `~/.gitconfig`: route outbound traffic through a parent-owned `HTTPS_PROXY` MITM broker that matches `host + path` (`slack.com/api/*`) and injects `Authorization` headers only on the wire out; pair with default-deny SSRF/metadata `netguard` (blocking RFC-1918, loopback, link-local, IPv6 ULA, cloud metadata endpoints, ignoring `NO_PROXY`, remote-only DNS resolution, rejecting proxy headers on plaintext `http://`); enforce **monotonically narrowing egress intersection** (`orchestrator ∩ run ∩ agent`, failing closed on empty intersection); verify signed `EGRESS_PROXY_AUD` capability tokens against `DENY_ALL_EGRESS`; and support **final-request commit-intent interception** before irreversible side effects.
   - *Verified Upstream Sources:*
     - `omnigent-ai/omnigent` (`Apache-2.0`): `designs/SANDBOX_CREDENTIAL_PROXY.md`, `omnigent/inner/credential_proxy.py`, `omnigent/inner/egress/proxy.py`
     - `Infisical/agent-vault` (`MIT` outside `ee/`; no `ee/` present; deprecated binary): `internal/broker/broker.go`, `internal/netguard/netguard.go`, `internal/mitm/`
     - `yc-software/qm` (`MIT`): `src/egress-authz-main.ts`, `src/resolution/egress-policy.ts`, `src/auth/capability-token.ts`
     - `pydantic/pydantic-ai` (`MIT`): `docs/egress.md`, `pydantic_ai_slim/pydantic_ai/_egress.py`
     - `open-multi-agent/open-multi-agent` (`MIT`): `docs/egress-policy.md`
     - `TIGER-AI-Lab/ClawBench` (`Apache-2.0`): `eval/scoring.md` (`url_pattern` + HTTP method commit-intent interception)
   - *Target in `agent-skills`:* `agentic-security-boundaries/SKILL.md`, `agentic-security-boundaries/references/agentic-security-and-threat-models.md`, `agentic-security-boundaries/scripts/check_agent_security.py`, `deterministic-simulation-testing/SKILL.md`.

3. **Lethal-Trifecta IFC/Taint Tracking, Monotonic Authorization & TOCTOU Filesystem Containment**
   - *Mechanism:* Operationalize Lethal Trifecta enforcement by combining: (a) **Information Flow Control / immutable `TaintSet`** (`Integrity`, `Confidentiality`, `PII`/`SECRET`/`EXTERNAL`) paired with `SINK_POLICY` / outbound confirmation gates (`external_content` × outbound MCP/shell verbs like `curl`/`git push`/`send_email`); (b) **9-layer monotonic authorization** (`Codewhale`) that suspends broad allow-globs (`*`, `python*`) under Auto-Review, screens hidden Unicode in shell commands, binds one-use overrides to `(tool_name, call_digest)`, and circuit-breaks after 3 consecutive or 20 total blocks; (c) **single-choke-point function-calling-through-sandbox** (`CUGA`); (d) **TOCTOU-resistant FD-pinned directory containment** rejecting Windows NTFS ADS (`file:stream`) and DOS devices (`CON`/`NUL`); and (e) **out-of-band secret drops**, **mount-authority traceback redaction**, and **offline zero-model PII shields**.
   - *Verified Upstream Sources:*
     - `codewhale-hq/Codewhale` (`MIT`): `docs/AUTHORIZATION_ORDER.md`, `docs/AUTO_REVIEW.md`
     - `zhayujie/CowAgent` (`MIT`): `agent/security/{outbound.py,external_content.py}`
     - `open-jarvis/OpenJarvis` (`Apache-2.0`): `src/openjarvis/security/taint.py`, `docs/architecture/security.md`
     - `github/github-mcp-server` (`MIT`): `pkg/ifc/ifc.go`, `pkg/lockdown/lockdown.go`
     - `modelcontextprotocol/servers` (`Apache-2.0 / MIT`): `src/filesystem/{path-validation.ts,pinned-directory.ts,read-only-directories.ts,roots-utils.ts}`
     - `openai/openai-agents-python` (`MIT`): `src/agents/sandbox/_mount_security.py`, `src/agents/sandbox/capabilities/skills.py`
     - `thefalconry/talon` (`Apache-2.0`): `docs/secret-drop.md`
     - `cuga-project/cuga-agent` (`Apache-2.0`): `docs/design/fc-through-sandbox.md`, `src/cuga/backend/cuga_graph/policy/{enactment.py,models.py}`
     - `intentic/intentic` (`MIT`): `_sandbox/privacy-detect/README.md`, `_sandbox/privacy-detect/src/`
   - *Target in `agent-skills`:* `agentic-security-boundaries/SKILL.md`, `agentic-security-boundaries/references/agentic-security-and-threat-models.md`, `agentic-security-boundaries/scripts/check_agent_security.py`, `orchestrator-working-memory-budget/scripts/check_orchestration_budget.py`, `domain-oriented-observability/scripts/check_domain_observability.py`.

---

### 2.5 Memory, Bi-Temporal State & Distillation

1. **Pure-Stdlib SQLite FTS5 + RRF Output Indexing & Git-Backed Markdown Memory Blocks**
   - *Mechanism:* Build zero-dependency local recall using Python's built-in `sqlite3` FTS5 (`bm25` + Reciprocal Rank Fusion `1/(k+rank_a) + 1/(k+rank_b)` scoped by `session`/`worktree`/`project` with `rowid` late materialization); complement SQLite state with **git-backed Markdown memory blocks** (`limit`, `read_only`, `preserve_on_migration`, minimal YAML frontmatter preserving formatting), **tree-structured append-only JSONL sessions** (`id`/`parentId`), and **ordered decision-history recall** with explicit `--accept-capabilities` consent and zero-leak pre-gates.
   - *Verified Upstream Sources:*
     - `letta-ai/letta` (`Apache-2.0`, `archive` branch): `letta/services/memory_repo/{block_markdown.py,git_operations.py,path_mapping.py}`, `letta/schemas/block.py`
     - `earendil-works/pi` (`MIT`): `packages/coding-agent/docs/session-format.md`
     - `thedotmack/claude-mem` (`Apache-2.0`): `packages/openclaw-claude-mem-lite/README.md`, `src/services/decision`
     - `mksglu/context-mode` (**RESTRICTED — `Elastic-2.0`**): `src/core/store/{fts.ts,schema.ts}`, `src/core/index/chunk.ts` — **Clean-Room Notice:** Elastic License 2.0; absorb *only* the architectural pattern of SQLite FTS5 BM25 + RRF scoped progressive indexing with `rowid` late materialization; zero code or SQL statement copying.
   - *Target in `agent-skills`:* `mosan-core/SKILL.md`, `architecture-decision-records-and-fitness/SKILL.md`, `durable-agent-execution/references/wal-replay-and-idempotency.md`.

2. **Bi-Temporal Edge Invalidation, Session-Lineage Forgetting & Governed Promotion/Quarantine**
   - *Mechanism:* Tag every graph/memory edge with a four-timestamp bi-temporal envelope (`valid_at`/`invalid_at` event time + `created_at`/`expired_at` system time + `episodes` provenance) so contradictions supersede rather than overwrite; tag promoted memories with source-session lineage so `memory forget --session <id> --dry-run` classifies `entryKeys` / `mixedLineageEntryKeys` / `untargetableEntryKeys` and writes tombstones preventing re-ingestion; and enforce explicit **promotion gates, quarantine, lineage folding, and rollback** with mediated-only writes (agents never mutate raw SQLite files directly).
   - *Verified Upstream Sources:*
     - `getzep/graphiti` (`Apache-2.0`): `graphiti_core/edges.py` (`ENTITY_EDGE_RESERVED_KEYS`), `graphiti_core/utils/maintenance/{temporal_edge_utils.py,edge_operations.py}`
     - `openclaw/openclaw` (`MIT`): `docs/concepts/memory-provenance.md`
     - `vostride/agent-qa` (**RESTRICTED — `FSL-1.1-ALv2`**): `packages/knowledge-local/src/{promotion-gate-input.ts,quarantine/,rollback.ts,lineage-fold.ts}` — **Clean-Room Notice:** FSL-1.1-ALv2 bars adoption and copying; absorb *only* the high-level lifecycle concepts (promotion gate, quarantine, lineage folding, rollback, read-only mediation) cleanly in original Markdown/stdlib Python.
   - *Target in `agent-skills`:* `mosan-core/SKILL.md`, `event-driven-and-cqrs-boundaries/SKILL.md`, `event-driven-and-cqrs-boundaries/scripts/check_event_architecture.py`.

3. **Deterministic-Before-LLM Lesson Quality Gates & Evidence-Backed Post-Run Distillation**
   - *Mechanism:* Block memory pollution ahead of persistence with a **5-check pure-code pre-gate** (`NOT_ONE_SENTENCE`, `STARTS_WITH_LABEL`, `NO_SOURCE`, `COPIED_FROM_MARKDOWN`, `NAMES_NOTHING` verified against live repo file/symbol stamps) before any LLM evaluation; structure post-turn learning as **`Solve -> Observe -> Evolve -> Gate -> Reload`** (structured `Observation` → deduplicated `Mutation` proposals → quality gate → time-weighted `build_overlay()` injection) or **Training-Free GRPO** (contrasting passing vs. failing rollouts on the same task to extract semantic group advantages without weight fine-tuning), plus transactional **CAS whole-package-digest skill evolution** (`stage -> check -> commit/revert`).
   - *Verified Upstream Sources:*
     - `topoteretes/cognee` (`Apache-2.0`): `cognee/modules/session_distillation/{lesson_gate.py,lesson_stamps.py}`
     - `aiming-lab/AutoResearchClaw` (`MIT`): `researchclaw/{evolution.py,evolution_aevolve.py}`, `researchclaw/metaclaw_bridge/{lesson_to_skill.py,prm_gate.py}` (also pure-stdlib ternary `+1/0/-1` majority-vote inflection gate)
     - `PrimeIntellect-ai/prime-agent` (`MIT`): `skills/refine/SKILL.md`, `crates/pa-core/src/refinement/`
     - `TencentCloudADP/youtu-agent` (`MIT` in root `LICENSE`): `utu/practice/{training_free_grpo.py,experience_updater.py}`
     - `bytedance/deer-flow` (`MIT`): `docs/skill-evolution-host.md`
   - *Target in `agent-skills`:* `mosan-core/SKILL.md`, `factory-postmortem-audit/SKILL.md`, `factory-orchestrator/SKILL.md`, `coding-agent-harness-engineering/SKILL.md`, `durable-agent-execution/scripts/check_durable_workflow.py`.

---

### 2.6 Orchestration, Durability, Worktrees & Watchdogs

1. **Durable Inbox-First Admission, Committed-Frame WALs, HMAC Replay & Durable Approvals**
   - *Mechanism:* Harden long-horizon agent execution with: (a) **inbox-first idempotent prompt admission** (`steer` vs. `queue` around compaction barriers); (b) **committed-frame JSONL crash recovery** with task leases, tool journaling, and **HMAC-stamped tool calls** verified on resume to prevent WAL tampering; (c) **durable 3-way approval gates (`allow | deny | suspend`) stored as primary execution state** alongside checkpoints (first-wins, immune to telemetry drops); (d) **bounded delta-snapshot checkpointing** (`DELTA_MAX_SUPERSTEPS_SINCE_SNAPSHOT`), lazy step-result stubs, atomic `tmp + os.replace` checkpoints, and forward-compatible flat NDJSON WAL schemas; and (e) **language-agnostic `WORKFLOW.md` orchestration contracts** with active-run reconciliation, startup terminal workspace cleanup, 4-type loop termination (`turn`/`goal`/`timed`/`composite`), `--unattended` fail-closed mode, and durable `stop_intent` latches surviving failed state writes.
   - *Verified Upstream Sources:*
     - `anomalyco/opencode` (`MIT`): `specs/v2/session.md` (`steer` vs. `queue`, compaction barriers)
     - `bigfish1913/pi-rust` (`MIT`): `crates/rpi-harness/src/{durable.rs,frame_progress.rs,task_lease.rs,tool_program_journal.rs}`, `crates/rpi-agent/src/clock.rs`
     - `google/adk-python` (`Apache-2.0`): `src/google/adk/plugins/_tool_call_integrity_plugin.py`
     - `open-multi-agent/open-multi-agent` (`MIT`): `docs/durable-approvals.md`, `packages/core/src/approval/durable.ts`
     - `langchain-ai/langgraph` (`MIT`): `libs/langgraph/langgraph/pregel/_checkpoint.py` (`DeltaChannel`, `DELTA_MAX_SUPERSTEPS_SINCE_SNAPSHOT`), `libs/langgraph/langgraph/func/__init__.py`
     - `openai/symphony` (`Apache-2.0`): `SPEC.md` §§ 4–9, 14–18 (`WORKFLOW.md`, reconciliation state machine, conformance matrix)
     - `scgopi/GraphCode` (`MIT`, verified live): `README.md` (4-type loop taxonomy), `NodRuntime/PROTOCOL.md` (`--unattended`, fresh-only `--inherit`, NDJSON)
     - `razzant/ouroboros` (`MIT`): `supervisor/evolution_lifecycle.py` (durable `stop_intent` latch), `docs/CHECKLISTS.md` (`stale_from_edit` preflight)
     - `mastra-ai/mastra` (**MIXED — `Apache-2.0` core + proprietary `ee/`**): `packages/core/src/workflows/run-journal.ts` — **Clean-Room Notice:** Re-specify lazy step-result stubbing and incremental state-patch WAL accounting cleanly in Markdown/stdlib Python; zero code copying.
   - *Target in `agent-skills`:* `durable-agent-execution/SKILL.md`, `durable-agent-execution/references/wal-replay-and-idempotency.md`, `durable-agent-execution/scripts/check_durable_workflow.py`, `factory-orchestrator/SKILL.md`, `factory-orchestrator/references/orchestrator-invariants.md`, `po-sm-sharding/references/tickets-schema-and-dag.md`, `deterministic-simulation-testing/SKILL.md`.

2. **Worktree Locking, Issue-as-State-Machine, Anti-TOCTOU Merge Guards & Recursive Tree Budgets**
   - *Mechanism:* Prevent parallel-worker git/state corruption using: (a) per-repo `fcntl` lock + merge lock + **`git worktree lock --reason`** (stops external `git worktree prune` from nuking sleeping executors); (b) **collision-free base36 SHA-256 task IDs** (`bd-a1b2.1`), atomic `--claim` ready queues, and snapshot-before-compact decay for closed tickets; (c) **normalized 4-table SQLite recursive ceilings** (`max_cost`, `max_depth`, `max_children`, `max_descendants`); (d) **pilot-first-item calibration before parallel fan-out** + bounded mid-turn fleet snapshot reminders (`_MAX_LISTED=8`); and (e) **one-way issue-as-sole-state-machine** + strict implementer/reviewer separation with **runner-enforced `reviewed_head_sha` anti-TOCTOU merge guards**.
   - *Verified Upstream Sources:*
     - `icons8/hub` (`Apache-2.0`, pure stdlib Python): `hosts/worktree.py`, `core/{journal.py,reducer.py}`
     - `plasma-ai/fractal` (`Apache-2.0`): `fractal/core/{schema.sql,worktree.py,cost.py}`
     - `gastownhall/beads` (`MIT`, verified live): `internal/idgen/hash.go`, `claim.go`, `internal/compact/compactor.go`
     - `aden-hive/hive` (`Apache-2.0`): `README.md`, `core/framework/agent_loop/colony_worker_snapshot_reminder.py`
     - `orbi-build/orbi` (**RESTRICTED — `AGPL-3.0`**): `CONSTITUTION.md` (Articles 1–2), `prompts/prompt_review.md` — **Clean-Room Notice:** Copyleft AGPL-3.0 strictly bars adoption and any code/prompt copying; absorb *only* the architectural invariants (one-way issue state ownership, read-only PR artifacts, runner-enforced `reviewed_head_sha` anti-TOCTOU merge check) cleanly in original Apache-2.0 Markdown/stdlib Python.
   - *Target in `agent-skills`:* `orchestrator-working-memory-budget/SKILL.md`, `orchestrator-working-memory-budget/scripts/check_orchestration_budget.py`, `factory-orchestrator/SKILL.md`, `po-sm-sharding/SKILL.md`, `po-sm-sharding/references/tickets-schema-and-dag.md`, `release-evidence-gate/SKILL.md`.

3. **Watchdogs: Monotonic Work Budgets, Crash Fencing, TTSR & Advisor Watchdogs**
   - *Mechanism:* Replace brittle wall-clock timeouts and noisy prompt bloat with: (a) **three orthogonal recovery controls**—progress-resetting no-progress window, progress-resetting attempt cap, and a durable monotonic **work-unit budget** (`progress - workBaseline > maxRecoveryWork`) extracted as a pure clock-injectable core—paired with **pre-execution `{isolate, token}` crash fencing** distinguishing fatal OOM crashes (`interrupted`) from transient stalls (`stalled`); (b) **Time-Traveling Stream Rules (TTSR)** staying out of the baseline prompt and injecting JIT on stream match + **isolated read-only `WATCHDOG.yml` advisor models**; (c) **per-turn policy-denial circuit breakers** (`f"{session_key}#{turn}"` → `POLICY_STOP_KEY`) + asyncio SQLite WAL-blocking choke-point guards; (d) **stateless-hook cardinality-aware tool-loop detection** (higher ceilings for legitimate file edits vs. ping-pong loops) + atomic once-per-task context-pressure nudges; and (e) **TTFT vs. mid-stream silence stall distinction** + **boot-epoch-aware pidfile watchdogs** with intentional-stop markers.
   - *Verified Upstream Sources:*
     - `cloudflare/agents` (`MIT`): `packages/agents/src/chat/recovery-incident.ts`, `design/rfc-chat-recovery-work-budget.md`
     - `can1357/oh-my-pi` (`MIT`): `docs/ttsr-injection-lifecycle.md`, `docs/advisor-watchdog.md`, `docs/handoff-generation-pipeline.md`
     - `NousResearch/hermes-agent` (`MIT` in `LICENSE`): `approval/policy_breaker.py`, `hermes_state_loop_guard.py`
     - `desplega-ai/agent-swarm` (`MIT`): `src/hooks/{tool-loop-detection.ts,context-bound-note.ts}`
     - `aden-hive/hive` (`Apache-2.0`): `core/framework/agent_loop/stream_stall.py`
     - `thefalconry/talon` (`Apache-2.0`): `docs/watchdog.md`
   - *Target in `agent-skills`:* `spin-watchdog/SKILL.md`, `spin-watchdog/references/cliff-and-reset-contracts.md`, `coding-agent-harness-engineering/SKILL.md`, `durable-agent-execution/SKILL.md`, `factory-orchestrator/SKILL.md`, `mosan-core/SKILL.md`.

---

### 2.7 Multi-Language Static Analysis, Supply-Chain Safety & Plugin Packaging

1. **Skill Supply-Chain Safety Scanning, Canonical Tree Digests & Expiring SHA-256 Waivers**
   - *Mechanism:* Harden `scripts/validate_skills.py` with: (a) deterministic supply-chain checks detecting hidden Unicode characters, NFKC name spoofing, encoded payloads, curl-pipe-sh execution, stealth prompt directives, and unreviewed hooks/MCP servers pinned by content-hash `REVIEWED` tuples; (b) **length-framed canonical SHA-256 tree digests** (`u64be(len(path)) || path_utf8 || u64be(size) || bytes`) immune to boundary concatenation collisions; (c) **expiring SHA-256-pinned waiver manifests** (`file_sha256`, `rule_id`, `path`, `line`, `reason >= 20 chars`, `expires_on`) and reason-mandatory `# ignore[<rule>] -- <reason>` + stale-allowlist checks; and (d) two-step plugin install-vs-trust separation.
   - *Verified Upstream Sources:*
     - `wshobson/agents` (`MIT`): `tools/check_plugin_safety.py`, `evals/static-score-snapshot.json`, `scorecards/result.schema.json`
     - `bytedance/deer-flow` (`MIT`): `backend/packages/harness/deerflow/skills/{security_static_scanner.py,review/analyzer.py}`, `contracts/skill_review/waiver_manifest.v1.schema.json`
     - `mlflow/mlflow` (`Apache-2.0`): `mlflow/genai/skill_content/digest.py` (`compute_tree_digest`)
     - `agno-agi/agno` (`Apache-2.0`): `libs/agno/agno/skills/validator.py` (NFKC `_validate_name`, `ALLOWED_FIELDS`)
     - `UKGovernmentBEIS/inspect_evals` (`MIT`): `AUTOMATED_CHECKS.md` (`suppression_syntax`, stale allowlists)
     - `xai-org/grok-build` (`Apache-2.0`): `crates/codegen/xai-grok-pager/docs/user-guide/09-plugins.md`
   - *Target in `agent-skills`:* `scripts/validate_skills.py`, `scripts/generate_plugins.py`, `coding-agent-harness-engineering/scripts/audit_harness.py`.

2. **Typed Multi-Harness Capability Matrix, Live Host Discovery & Doc-to-Code Parity**
   - *Mechanism:* Replace ad-hoc generator branches with a **frozen `Capability` dataclass matrix** per harness (`claude`, `codex`, `cursor`, `copilot`, `gemini`, `grok`, `pi`, `windsurf`) that drives both bundle generation and live runtime capability probes (`tests/harness_bench/`); verify **README/`SKILL.md` CLI-flag parity** against each of our 27 scripts' `argparse` flags; enforce orthogonal `N-X` comparability-vs-interface versioning (`1-C -> 2-C`), `--dry-run` template freshness, live cross-host plugin discovery smoke checks, hook-payload fixture drift detection, and per-IDE hook schema unit tests.
   - *Verified Upstream Sources:*
     - `wshobson/agents` (`MIT`): `tools/adapters/capabilities.py`, `tools/generate.py`
     - `omnigent-ai/omnigent` (`Apache-2.0`): `designs/harness-capabilities-bench-seam.md`, `omnigent/harness_capabilities.py`, `tests/harness_bench/`
     - `ai-driven-dev/framework` (`MIT`): `scripts/{check-hosts.cjs,refresh-hook-fixtures.cjs}`, `docs/COMPATIBILITY.md`
     - `UKGovernmentBEIS/inspect_evals` (`MIT`): `TASK_VERSIONING.md`, `adr/0002-versioning-metadata.md`, `AUTOMATED_CHECKS.md` (`readme_task_args`)
     - `garrytan/gstack` (`MIT`): `scripts/gen-skill-docs.ts` (`--dry-run` freshness)
     - `OthmanAdi/planning-with-files` (`MIT`): `tests/test_{claude_plugin_operations,codex_hooks,cursor_hook_schema,copilot_hook_schema,containment}.py`
   - *Target in `agent-skills`:* `scripts/generate_plugins.py`, `scripts/sync_ide_skills.py`, `scripts/validate_skills.py`, `ux-and-docs/SKILL.md`, `tests/`.

3. **Multi-Language Seeded AST Mutation & Black-Box Conformance Suites**
   - *Mechanism:* Address our Python-only static gate limitation and backfill tests for the 4 untested scripts by absorbing: (a) **multi-language seeded `ProceduralModifier` AST bug injection** across 9 languages (`python`, `typescript`, `golang`, `rust`, etc.) to synthesize deterministic negative fixtures for our 27 static gates; (b) **capability-driven conformance suites** (`base` vs. `extended` auto-detected capabilities + `core`/`extended`/`full` tiered machine-readable JSON reports); and (c) **lazy per-sandbox shell-dialect probing** (`echo "${PSEdition}"` memoized without caching failures).
   - *Verified Upstream Sources:*
     - `SWE-bench/SWE-smith` (`MIT`): `swesmith/bug_gen/procedural/base.py`, `swesmith/bug_gen/procedural/{python,typescript,golang,rust}/`
     - `langchain-ai/langgraph` (`MIT`): `libs/checkpoint-conformance/README.md` (`@checkpointer_test`, `validate()`)
     - `HarnessRouter/harnessrouter` (`Apache-2.0`): `protocol/conformance/README.md`, `protocol/conformance/uhp_conformance/`
     - `strands-agents/harness-sdk` (`Apache-2.0`): `harness-py/src/strands_harness/sandbox.py`, `harness-rs/conformance/`
   - *Target in `agent-skills`:* `tests/`, `tests-as-data-and-verification-shapes/SKILL.md`, `coding-agent-harness-engineering/SKILL.md`, `scripts/validate_skills.py`.

---

### 2.8 Observability, Trace Forensics & Eval-Ops

1. **Formal 3-Axis Trace Error Taxonomy, Open→Axial Analysis & Honest Audit Receipts**
   - *Mechanism:* Upgrade postmortem and review workflows with: (a) **TRAIL's 3-axis / 20-leaf error taxonomy** (*Reasoning*, *System Execution*, *Planning & Coordination*) with joint `(location, category)` localization scoring; (b) **quantitative unit-of-analysis selection** (Span vs. Trace vs. Session) followed by **bottom-up Open Coding → Axial Coding** before top-down bucketing; (c) **12-lever agent optimization action space** separating dev optimization budget from deployed run cost; (d) **honest session audit receipts** with approval provenance and a mandatory **"Not recorded" blind-spot disclosure**; (e) **sealed review decision envelopes** (`BLOCK`/`FIX_FIRST`/`WARN`/`NIT`/`OUT_OF_SCOPE`/`INSUFFICIENT_EVIDENCE`/`NEEDS_HUMAN`) + **honest unknown-cost provenance** (never coercing unknown spend to `$0`); and (f) **two-stage heuristic-plus-LLM release risk triage**, normalized unrolled-`compute` hours (`pass/fail/err/tout`), and **3-way `pass`/`fail`/`blocked` CI exit contracts**.
   - *Verified Upstream Sources:*
     - `patronus-ai/trail-benchmark` (`MIT`): `benchmarking/{run_eval.py,calculate_scores.py}`
     - `microsoft/agent-lightning` (`MIT`): `skills/agent-opt/SKILL.md` (12-lever optimization space & `/artifacts/cost_budget.json`)
     - `codewhale-hq/Codewhale` (`MIT`): `docs/RECEIPTS.md`, `REVIEW.md`
     - `razzant/claudexor` (`MIT`): `packages/review/src/sealedReviewEnvelope.ts`, `packages/budget/src/{cost-evidence.ts,ledger-cooldown.ts,quota-windows.ts}`
     - `aaif-goose/goose` (`Apache-2.0`): `workflow_recipes/release_risk_check/{recipe.yaml,release_risk_report.py}`, `evals/harbor/{README.md,runner.py,reporter.py}`
     - `intentic/intentic` (`MIT`): `_sandbox/gate/README.md` (3-way `pass`/`fail`/`blocked` exit contract)
     - `Arize-ai/phoenix` (**RESTRICTED — `Elastic-2.0` + `IP_NOTICE` patents**): `skills/phoenix-error-analysis/SKILL.md` — **Clean-Room Notice:** Elastic-2.0 + patent-encumbered; absorb *only* the standard qualitative research concepts (quantitative Span/Trace/Session selection, Open Coding sidecar notes → Axial Coding clustering) cleanly in original Markdown; zero code or prose copying.
   - *Target in `agent-skills`:* `factory-postmortem-audit/SKILL.md`, `release-evidence-gate/SKILL.md`, `release-evidence-gate/references/four-pillar-audit-checklist.md`, `qa-station/SKILL.md`, `adversarial-diff-review/SKILL.md`, `adversarial-artifact-review/SKILL.md`, `spin-watchdog/SKILL.md`, `factory-orchestrator/SKILL.md`.

2. **Hash-Chained Run Journals, 53-Bit Deterministic Sampling & Per-`(key, model)` Cooldowns**
   - *Mechanism:* Make trace capture and quota routing reproducible and fault-isolated: (a) **opt-in hash-chained JSONL run journals** recording exact model-visible context blocks and rewrites (`seq`, cryptographic hash chain, offline verifier, post-checkpoint tail replay); (b) **domain-separated 53-bit deterministic trace sampling** (`SHA-256(domain || targetId) >> 11` over `2^53`); (c) **per-`(credential, model)` 429 cooldown circuit breakers** (`5s–300s`) isolating a throttled model without stalling sibling models on the same key; (d) **git-dirty eval provenance** (`branch`, `commit`, `dirty`, `diff`) + **atomic `os.replace()` eval-resume checkpoints**; and (e) **zero-leak benchmark row schemas** with recursive secret/path denylists and nearest-rank `p50`/`p95`.
   - *Verified Upstream Sources:*
     - `open-multi-agent/open-multi-agent` (`MIT`): `docs/run-journal.md`, `packages/core/src/journal/{events.ts,hash.ts,jsonl-journal.ts,tail-replay.ts,verify.ts}`
     - `mlflow/mlflow` (`Apache-2.0`): `mlflow/genai/git_versioning/git_info.py`, `mlflow/genai/evaluation/quality_criteria.py`
     - `comet-ml/opik` (`Apache-2.0`): `sdks/python/src/opik/evaluation/resume/checkpoint.py`
     - `socai-io/jev-social` (`MIT`): `benchmark/{schema.js,summary.js}`, `src/runs.js`
     - `langfuse/langfuse` (**OPEN-CORE — `MIT` core + proprietary `ee/LICENSE`**): `worker/src/features/evaluation/{llmConnectionCooldown.ts,deterministicSampling.ts}` — **Clean-Room Notice:** Both cited files reside strictly in MIT-licensed core (`ee/` directories are strictly off-limits); re-implement cleanly in Markdown/stdlib Python.
   - *Target in `agent-skills`:* `domain-oriented-observability/SKILL.md`, `domain-oriented-observability/scripts/check_domain_observability.py`, `factory-orchestrator/SKILL.md`, `resilient-integration-patterns/SKILL.md`, `deterministic-simulation-testing/SKILL.md`, `mechanical-sympathy-and-performance-invariants/SKILL.md`.

---

## 3. Recommended Next 5 Deep Dives

To convert this 198-repo audit into immediate, high-leverage engineering deliverables across every `.audit/repo-profile.md` §5 gap while preserving our zero-dependency stdlib core, clone and inspect these **exact 5 repositories** next:

### 1. [`icons8/hub`](https://github.com/icons8/hub) — Exact Pure-Stdlib Python & Apache-2.0 Twin
- **Verified SPDX License:** `Apache-2.0` (`LICENSE` + `NOTICE`)
- **Verdict:** `ABSORB`
- **Why It's in the Top 5:** Built in **Python 3.12+ standard library ONLY** under `Apache-2.0`—an exact stack and license twin to `matt-degraffenreid/agent-skills`. Zero impedance mismatch: its executable `PreToolUse` hooks, before/after git-worktree journal-replay eval runner, and locked `git worktree` manager map 1-to-1 onto three of our sharpest §5 gaps (Host Hooks, Skill Evals, and Worktree Orchestration).
- **Exact Upstream Files to Inspect First:** `hooks/spec_guard.py`, `hooks/critic_guard.py`, `hooks/rm_guard.py`, `hooks/deny_hint.py`, `evals/run.py`, `evals/driver.py`, `hosts/worktree.py`, `core/journal.py`, `core/reducer.py`, `core/criticscope.py`, `core/specmode.py`.
- **Concrete Deliverable in `agent-skills`:** Design and prototype our pure-stdlib `hooks/` *(proposed)* pack (`spec_guard` for `spec-driven-design`/`sdd-execution-kickoff`, `critic_guard` for `adversarial-diff-review`/`qa-station`, `rm_guard` for `agentic-security-boundaries`) plus a locked-worktree & event-replay pattern in `factory-orchestrator/SKILL.md` and `durable-agent-execution/SKILL.md`.

### 2. [`UKGovernmentBEIS/inspect_ai`](https://github.com/UKGovernmentBEIS/inspect_ai) — Native `SKILL.md` Live Eval Runner
- **Verified SPDX License:** `MIT`
- **Verdict:** `ADOPT`
- **Why It's in the Top 5:** Directly closes our #1 evaluation gap ("Zero LLM trajectory benchmarks, skill-trigger/activation evals, or prompt regression harnesses") with **first-class native `agentskills.io` `SKILL.md` tool loading** and `SandboxAgentBridge` for evaluating real coding CLIs—all running cleanly in an isolated optional Python 3.11+ eval environment without touching our zero-dep core.
- **Exact Upstream Files to Inspect First:** `src/inspect_ai/tool/_tools/_skill/read.py`, `src/inspect_ai/tool/_tools/_skill/tool.py`, `examples/skills/task.py`, `src/inspect_ai/agent/_bridge/sandbox/bridge.py`, `src/inspect_ai/scorer/{_model.py,_multi.py,_cascade.py}`, `src/inspect_ai/_cli/log_tamper_check.py`.
- **Concrete Deliverable in `agent-skills`:** Build an isolated `evals/` *(proposed)* pilot benchmark running 3–5 flagship skills (`spec-driven-design`, `agentic-security-boundaries`, `adversarial-diff-review`, `durable-agent-execution`) in `no_skills` vs. `skills_on` A/B mode using our existing stdlib Python CLI gates as hard Stage-1 `Scorer`s.

### 3. [`wshobson/agents`](https://github.com/wshobson/agents) — Python-Native Catalog Safety, Capability Matrix & Scorecards
- **Verified SPDX License:** `MIT`
- **Verdict:** `ABSORB`
- **Why It's in the Top 5:** Highest-leverage direct upgrade to our existing Python infrastructure (`scripts/validate_skills.py`, `scripts/generate_plugins.py`, `scripts/sync_ide_skills.py`). Already written in Python for a multi-harness skill marketplace, providing ready-to-adapt blueprints for supply-chain safety scanning, typed per-harness `Capability` adapters, content-hash-keyed static score regression snapshots, and strict JSON run scorecards.
- **Exact Upstream Files to Inspect First:** `tools/check_plugin_safety.py`, `tools/adapters/capabilities.py`, `tools/generate.py`, `evals/static-score-snapshot.json`, `scorecards/result.schema.json`, `tools/verified/{models.py,runner.py,harnesses.py}`.
- **Concrete Deliverable in `agent-skills`:** Upgrade `scripts/validate_skills.py` with hidden-Unicode/encoded-payload/content-hash-pinned hook supply-chain checks (paired with `agent-squad`'s stdlib TF-IDF description-collision check), refactor `scripts/generate_plugins.py` around a frozen per-harness `Capability` dataclass matrix, and standardize an eval scorecard schema under `tests/` / `evals/` *(proposed)*.

### 4. [`codewhale-hq/Codewhale`](https://github.com/codewhale-hq/Codewhale) — Holdout Eval Rigor, Monotonic Authorization & Honest Receipts
- **Verified SPDX License:** `MIT`
- **Verdict:** `ABSORB`
- **Why It's in the Top 5:** Produces the cleanest, most battle-tested formal specifications in the entire 198-repo corpus for three core domains: paired-run holdout skill evaluation, 9-layer monotonic authorization with broad-allow suspension and block circuit breakers, and chronological audit receipts with mandatory **"Not recorded"** blind-spot disclosures.
- **Exact Upstream Files to Inspect First:** `docs/SKILL_EVALUATION.md`, `docs/AUTHORIZATION_ORDER.md`, `docs/AUTO_REVIEW.md`, `docs/RECEIPTS.md`, `REVIEW.md`.
- **Concrete Deliverable in `agent-skills`:** Codify the paired-run holdout protocol + absolute rejection criteria as the governance spec for `evals/` *(proposed)*, strengthen `agentic-security-boundaries/SKILL.md` & `agentic-security-boundaries/scripts/check_agent_security.py` with monotonic authorization / hidden-Unicode / broad-allow-suspension rules, and add the "Not recorded" receipt contract to `release-evidence-gate/SKILL.md` and `factory-postmortem-audit/SKILL.md`.

### 5. [`kitfunso/hippo-memory`](https://github.com/kitfunso/hippo-memory) — Zero-Dep Runnable Counterpart to `mosan-core`
- **Verified SPDX License:** `MIT`
- **Verdict:** `ADOPT`
- **Why It's in the Top 5:** Directly closes the §5 Concrete Memory/Context Engine gap with zero npm runtime dependencies (`node:sqlite`), zero LLM calls on the default path, committable `.hippo/` Markdown mirrors, append-only SQLite raw triggers, HMAC-SHA256 `forgotten_values` tombstones, outcome decay, and `PreCompact`/`PostCompact` hooks—making it both an immediately adoptable companion tool and the clearest design reference for turning `mosan-core/SKILL.md` from prose into runnable stdlib SQLite primitives.
- **Exact Upstream Files to Inspect First:** `MEMORY_ENVELOPE.md`, `extensions/claude-code-plugin/hooks/hooks.json`, `src/store/sqlite/`, `src/domain/consolidate/{decay.ts,sleep.ts,conflicts.ts,tombstones.ts}`, `docs/evals/`.
- **Concrete Deliverable in `agent-skills`:** Validate `hippo init --no-embeddings --no-schedule` end-to-end against our repo hygiene gate (`scripts/validate_skills.py`), document the `Hippo` vs. `deja` operator guide, and port the append-only raw trigger + HMAC tombstone + `PreCompact`/`PostCompact` envelope invariants into `mosan-core/SKILL.md` and `hooks/` *(proposed)*.

*(Runner-up honorable mentions for Wave 1b once the Top 5 are underway: [`microsoft/agent-governance-toolkit`](https://github.com/microsoft/agent-governance-toolkit) (`MIT`, `ADOPT`) for immediate multi-harness `hooks.json` deployment, and [`modelcontextprotocol/python-sdk`](https://github.com/modelcontextprotocol/python-sdk) (`MIT`, `ADOPT`) for standing up the optional `mcp-bridge/` *(proposed)* over our 27 stdlib gates + 47 skills.)*

---

## 4. Full Triage Appendix

Complete 1-to-1 triage of all **198** projects in `.audit/catalog.json` (zero silent drops, zero duplicates, 100% verdict parity with `.audit/results/*.md`).

| Project | Category | Verdict | 1-line Rationale |
|---|---|---|---|
| [Headroom](https://github.com/headroomlabs-ai/headroom) | `progressive-disclosure` | `ADOPT` | Apache-2.0 standalone CLI/MCP/proxy runtime providing reversible tool-output compression (`SmartCrusher`, `CodeCompressor`, CCR) and `CacheAligner` outside our zero-dep stdlib core. |
| [context-mode](https://github.com/mksglu/context-mode) | `progressive-disclosure` | `ABSORB` | Elastic-2.0 license blocks `ADOPT`, but its multi-harness `hooks.json` policy gate, SQLite FTS5+RRF output index, and `PreCompress` snapshot directly close our §5 hook/memory gaps via clean-room stdlib Python. |
| [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) | `progressive-disclosure` | `REJECT` | Static framework `.cursorrules`/`.mdc` prompt pack that duplicates our 47 portable `SKILL.md` skills and 27 deterministic Python gates without adding any mechanism. |
| [agents.md](https://github.com/agentsmd/agents.md) | `progressive-disclosure` | `REJECT` | Repo is solely a Next.js marketing site for a schema-less Markdown convention already recognized as `agents_md_router` in `sdd-execution-kickoff` and `codebase-recon`, with no CLI, parser, or linter to adopt or absorb. |
| [MCP-Zero](https://github.com/xfey/MCP-Zero) | `progressive-disclosure` | `ABSORB` | MIT research harness whose active LLM-initiated `<tool_assistant>` blocks and two-stage `(server/collection -> tool)` score fusion map cleanly to a future unified MCP bridge over our 4 collections and 27 CLI gates. |
| [ToolGen](https://github.com/Reason-Wang/ToolGen) | `progressive-disclosure` | `REJECT` | Unlicensed (`NONE`) academic ICLR 2025 training pipeline requiring 47k vocabulary-token expansion and 3-stage SFT weight fine-tuning of Llama-3/Qwen2.5, incompatible with model-agnostic static skills. |
| [ToolRAG](https://github.com/antl3x/ToolRAG) | `progressive-disclosure` | `REJECT` | Stagnant (last pushed 2025-03-29, 36 stars) TypeScript LibSQL wrapper doing single-stage flat cosine RAG over legacy SSE MCP servers via external OpenAI/Google embedding APIs; superseded by `MCP-Zero`. |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | `coding-agent-products` | `ABSORB` | Unaudited dev-preview TS plugin runtime cannot be adopted, but its `SpillLocator` output-spill seam and honest `full`/`partial` sandbox enforcement contract sharpen our context-budget and security specs. |
| [opencode](https://github.com/anomalyco/opencode) | `coding-agent-products` | `ABSORB` | Multi-language Rust/TS agent product is outside our stack, but its V2 durable inbox-first prompt admission (`steer` vs `queue` around compaction barriers) strengthens our durable-execution and orchestrator invariants. |
| [Codex](https://github.com/openai/codex) | `coding-agent-products` | `ABSORB` | Full Rust/Bazel CLI monorepo is not a dependency fit, but its load-time self-tested Starlark `prefix_rule` (`match`/`not_match` + `host_executable` pinning) and 14-event typed hook JSON schemas directly close our hook and policy gaps. |
| [pi](https://github.com/earendil-works/pi) | `coding-agent-products` | `ABSORB` | TS CLI/TUI runtime is already an IDE mirror target (`.pi/skills`), and its append-only tree JSONL session format (`id`/`parentId`) with boundary `CompactionEntry`/`BranchSummaryEntry` directly informs our memory/compaction design. |
| [Gemini CLI](https://github.com/google-gemini/gemini-cli) | `coding-agent-products` | `ABSORB` | Enterprise Code Assist TS CLI (already targeted via `gemini-extension.json`) cannot be adopted, but its trajectory-asserting Behavioral EDK (`eval:inventory`/`eval:validate`, `skill_extraction.eval.ts`) and stdin/stdout exit-code `0`/`2` hook contract close our eval and hook gaps. |
| [OpenHands](https://github.com/OpenHands/OpenHands) | `coding-agent-products` | `REJECT` | Live repo pivoted into "Agent Canvas," a heavy TypeScript/Electron/React/Docker/Helm control-center UI suite wrapping external CLIs with no transferable stdlib/skill-catalog pattern beyond cleaner peers. |
| [Cline](https://github.com/cline/cline) | `coding-agent-products` | `REJECT` | IDE/desktop/CLI product whose Plan-and-Act loop, `.clinerules`, and partially disabled Layer-2 smoke-test pyramid duplicate our existing SDD/TDD skills and trail Gemini CLI and Codewhale on evals. |
| [Open Interpreter](https://github.com/openinterpreter/openinterpreter) | `coding-agent-products` | `REJECT` | Live repo is a downstream Rust fork of Codex (`codex-rs/`, `FORK_DELTA.md`) retuned for low-cost/open models (e.g., Kimi K3), adding no distinct harness mechanism beyond upstream Codex. |
| [goose](https://github.com/aaif-goose/goose) | `coding-agent-products` | `ABSORB` | Rust/Electron agent suite is incompatible as a dependency, but its two-stage heuristic-plus-LLM `release_risk_check` recipe and normalized unrolled-`compute` Harbor benchmark reporting directly upgrade our release-gate and postmortem skills. |
| [oh-my-pi](https://github.com/can1357/oh-my-pi) | `coding-agent-products` | `ABSORB` | Polyglot TS/Bun/Rust terminal IDE-agent is too heavy to adopt, but its Time-Traveling Stream Rules (TTSR) JIT rule injection, isolated read-only `WATCHDOG.yml` advisor model, and compaction-backed `/handoff` directly strengthen our watchdog and harness skills. |
| [Codewhale](https://github.com/codewhale-hq/Codewhale) | `coding-agent-products` | `ABSORB` | Full Rust TUI/Web/Desktop product is outside our stack, but its paired-run holdout `SKILL_EVALUATION.md` protocol, monotonic 9-layer `AUTHORIZATION_ORDER.md` + Auto-Review floor, and honest `RECEIPTS.md` audit format are the batch's best direct fits for our §5 gaps. |
| [qwen-code](https://github.com/QwenLM/qwen-code) | `coding-agent-products` | `REJECT` | Downstream TS fork of Gemini CLI bloated into a multi-surface terminal/desktop/Chrome-extension/mobile/chat suite duplicating Gemini CLI's harness without a cleaner portable mechanism. |
| [crush](https://github.com/charmbracelet/crush) | `coding-agent-products` | `REJECT` | Restricted non-OSI `FSL-1.1-MIT` license (`LICENSE.md`; GitHub `NOASSERTION`) bars `ADOPT` per `repo-profile.md` §4, and its Go/Bubble Tea TUI fork of OpenCode adds no unique transferable pattern over permissive peers. |
| [vibe-kanban](https://github.com/BloopAI/vibe-kanban) | `coding-agent-products` | `REJECT` | Repo README explicitly announces "Vibe Kanban is sunsetting," and its browser Kanban UI wrapper over external CLIs offers no reusable runtime, gate, or harness mechanism for `agent-skills`. |
| [Symphony](https://github.com/openai/symphony) | `coding-agent-products` | `ABSORB` | Experimental Elixir preview explicitly recommends implementing its language-agnostic `SPEC.md`, whose `WORKFLOW.md` front-matter contract, workspace safety hooks, active-run reconciliation state machine, and conformance matrix directly formalize our autonomous SDLC skills. |
| [Grok Build](https://github.com/xai-org/grok-build) | `coding-agent-products` | `ABSORB` | Monorepo-synced Rust CLI/TUI (already targeted via `.grok-plugin/marketplace.json`) cannot be adopted, but its cross-vendor hook discovery (`.grok`/`.claude`/`.cursor`) gated by unified `trusted_folders.toml`, plugin install-vs-trust split, and `PostToolUse` output redaction directly inform our plugin bundles. |
| [Kilo Code](https://github.com/Kilo-Org/kilocode) | `coding-agent-products` | `ABSORB` | Ignore the 35-package IDE suite; absorb only the MIT OS-sandbox (`bubblewrap`/`seatbelt`), network egress relay, and mutation protocol from `packages/kilo-sandbox/src/`. |
| [Roo Code](https://github.com/RooCodeInc/Roo-Code) | `coding-agent-products` | `REJECT` | Archived VS Code/Cursor extension (`archived=True`, `lifecycle_hooks=none`) superseded by active forks and redundant with our portable multi-harness skills. |
| [jcode](https://github.com/1jehuang/jcode) | `coding-agent-products` | `ABSORB` | Absorb its 8-event shell-free lifecycle hook contract (`post_tool_feedback`, 16 KB payload cap, recursion guard) and immutable pre-turn session tool-policy ceiling. |
| [Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent) | `coding-agent-products` | `ABSORB` | Absorb its RLM 3-state evidence discipline (loaded vs. emitted vs. scanned) and post-turn evidence-backed continual harness `/refine` loop (MIT). |
| [Orchestrator](https://github.com/OrchestratorInc/agent-orchestrator) | `coding-agent-products` | `REJECT` | Heavy Electron desktop/mobile + Go/SQLc fleet product suite whose worktree supervision duplicates `factory-orchestrator` and `orchestrator-working-memory-budget`. |
| [eigent](https://github.com/eigent-ai/eigent) | `coding-agent-products` | `REJECT` | Bloated CAMEL-AI desktop workspace suite ("Claude Cowork" alternative) duplicating our orchestration skills with no transferable pure-stdlib/Markdown mechanism. |
| [cc-haha](https://github.com/NanmiCoder/cc-haha) | `coding-agent-products` | `REJECT` | Bloated desktop/mobile/IM workspace suite (desktop pet, WeChat/Feishu/DingTalk) under non-OSI `cc-haha Community Source License 1.1` with a `No Claude` restriction. |
| [Empryo](https://github.com/proxysoul/Empryo) | `coding-agent-products` | `ABSORB` | Clean-room absorb only the turn-personalized, git-co-change-boosted repo-map concept into `codebase-recon` (proprietary `LicenseRef-Empryo-1.0`; zero code copying). |
| [Tianshu Harness](https://github.com/Primordial-Order/Tianshu-harness) | `coding-agent-products` | `ABSORB` | Absorb external task-contract completion-evidence gating, 5-phase CVM hook pipeline, and prefix-cache-preserving `turn===0` compaction routed to a separate cheap model. |
| [AgentBox](https://github.com/madarco/agentbox) | `coding-agent-products` | `ADOPT` | Standalone MIT CLI sandbox (Docker/VZ/Daytona/E2B) that runs existing coding agents with our synced skills plus a box-to-host CLI credential proxy (`docs/host-tools.md`). |
| [claw-code-agent](https://github.com/HarnessLab/claw-code-agent) | `coding-agent-products` | `REJECT` | Unlicensed (`spdx=None`, no `LICENSE` file), contradicts its "zero dependencies" claim (`fastapi`/`uvicorn`/`pydantic` in `pyproject.toml`), and mirrors Claude Code internals superseded by MIT/Apache alternatives. |
| [Proliferate](https://github.com/proliferate-ai/proliferate) | `coding-agent-products` | `REJECT` | Repository returns HTTP 404 Not Found (`orgs/proliferate-ai/repos` is empty) and was cataloged as a complex multi-agent IDE product suite. |
| [rpi](https://github.com/bigfish1913/pi-rust) | `coding-agent-products` | `ABSORB` | Absorb committed-frame JSONL durable crash recovery with task leases/tool journaling plus injectable clock and offline provider test harness into `durable-agent-execution` and `deterministic-simulation-testing`. |
| [Orbi](https://github.com/orbi-build/orbi) | `coding-agent-products` | `ABSORB` | Clean-room absorb the GitHub-Issue-as-sole-state-machine invariant and runner-enforced `reviewed_head_sha` merge guard into `factory-orchestrator` and `release-evidence-gate` (`AGPL-3.0`; zero code copying). |
| [intentic](https://github.com/intentic/intentic) | `coding-agent-products` | `ABSORB` | Absorb deterministic main-diffed bash/MCP output cleaners (`_sandbox/output-cleaners`), offline zero-model PII shield (`_sandbox/privacy-detect`), and 3-way `pass`/`fail`/`blocked` CI gate contract (`_sandbox/gate`). |
| [YYLO](https://github.com/yylo-dev/yylo) | `coding-agent-products` | `ADOPT` | Standalone MIT zero-dependency Rust CLI providing zero-token Git safeguard hooks, `AGENTS.md` token-budget checks, `git stash create` checkpoints, zero-checkout `git merge-tree` verification, and Merkle check receipts. |
| [superpowers](https://github.com/obra/superpowers) | `coding-harness-configs` | `ABSORB` | Methodology skills duplicate our catalog, but its polyglot `run-hook.cmd` + multi-IDE `hooks.json` and headless trigger/token tests directly address §5 hook & eval gaps. |
| [Anthropic Skills](https://github.com/anthropics/skills) | `coding-harness-configs` | `ABSORB` | No root SPDX license and non-SWE doc skills block ADOPT, but Apache-2.0 `skills/skill-creator/` provides the reference train/test skill-trigger & description-optimization loop. |
| [GStack](https://github.com/garrytan/gstack) | `coding-harness-configs` | `ABSORB` | Bun/TS role suite overlaps our SDLC skills, but frontmatter `PreToolUse` safety hooks (`careful`/`freeze`/`guard`), `.tmpl` doc checks, and eval flake-ranking are directly transferable. |
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | `coding-harness-configs` | `ABSORB` | 24-skill catalog duplicates our 47 skills, but its $0 CI-safe Tier-2 trigger-ranking + cosine routing-collision gate (`scripts/run-evals.js`) ports cleanly to pure-stdlib Python. |
| [oh-my-openagent](https://github.com/code-yeongyu/oh-my-openagent) | `coding-harness-configs` | `REJECT` | Non-OSI Sustainable Use License 1.0 (`NOASSERTION`) blocks ADOPT and its 60-package Bun/Rust OpenCode suite duplicates our existing orchestration skills. |
| [awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code) | `coding-harness-configs` | `REJECT` | Curated CSV/Markdown link directory (`NOASSERTION` license) with no harness, hook, or eval mechanism applicable to `agent-skills`. |
| [wshobson/agents](https://github.com/wshobson/agents) | `coding-harness-configs` | `ABSORB` | Competing marketplace, but its Python `check_plugin_safety.py`, typed harness `Capability` adapter matrix, hash-keyed eval snapshots, and scorecard schema map 1-to-1 to our `scripts/`. |
| [planning-with-files](https://github.com/OthmanAdi/planning-with-files) | `coding-harness-configs` | `ABSORB` | Single-purpose skill repo, but its cross-IDE hook schemas (`hooks.json`/`codex-hooks.json`), recursion-safe `Stop` gate, hook-schema test suite, and stdlib `bwrap` sandbox directly close §5 gaps. |
| [SWE-agent](https://github.com/SWE-agent/SWE-agent) | `coding-harness-configs` | `REJECT` | Heavy Docker/SWE-ReX SWE-bench execution runtime outside our portable catalog scope; its custom bash-window ACI is superseded by native host Edit tools and our existing QA/harness skills. |
| [get-shit-done](https://github.com/open-gsd/gsd-core) | `coding-harness-configs` | `ABSORB` | Node SDD workflow suite overlaps our SDLC skills, but its defensive hook suite (`gsd-context-monitor`, `gsd-agent-isolation-guard`, `gsd-read-injection-scanner`, managed hook registry) closes §5 gaps. |
| [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) | `coding-harness-configs` | `REJECT` | Vendor-locked Anthropic Python SDK bundling the Claude Code CLI binary; conflicts with our portable, multi-harness, pure-stdlib non-runtime architecture (`.audit/repo-profile.md` §1–2). |
| [agents-cli](https://github.com/google/agents-cli) | `coding-harness-configs` | `REJECT` | Vendor-specific CLI, visual UI, and 7 skills tightly coupled to Google Cloud / Gemini / ADK deployment rather than portable engineering skills or static verification gates. |
| [Ouroboros (Q00)](https://github.com/Q00/ouroboros) | `coding-harness-configs` | `ABSORB` | Competing Agent OS with heavy runtime deps, but its holdout mechanical acceptance authority (`pipeline.py`) and vendor-independent jury policy (`reviewer_independence.py`) strengthen our release/QA gates. |
| [skillhub](https://github.com/iflytek/skillhub) | `coding-harness-configs` | `REJECT` | Heavy enterprise Java/Maven/K8s self-hosted artifact registry with web UI whose `scanner/` merely wraps external `cisco-ai-skill-scanner` in Docker; wrong ecosystem for our git-native catalog. |
| [Meta-Harness](https://github.com/stanford-iris-lab/meta-harness) | `coding-harness-configs` | `ABSORB` | Academic research template rather than a production tool, but its filesystem-trace `propose -> validate -> evaluate -> update_frontier` loop (`template/meta_harness.py`) is an ideal blueprint for live harness/skill evals. |
| [AI-Driven Dev](https://github.com/ai-driven-dev/framework) | `coding-harness-configs` | `ABSORB` | 9-plugin TS SDLC marketplace duplicates our `autonomous-sdlc-skills`, but its cross-host live discovery smoke test (`check-hosts.cjs`), tree-hashed `gate-witness.js`, and hook-fixture drift checker close §5 verification gaps. |
| [RepoMaster](https://github.com/QuantaAlpha/RepoMaster) | `coding-harness-configs` | `REJECT` | Unlicensed (`license=None`), stale since Nov 2025, Streamlit/Docker research prototype whose NetworkX importance ranking adds no new mechanism beyond existing `codebase-recon`. |
| [AutoHarness](https://github.com/aiming-lab/AutoHarness) | `coding-harness-configs` | `ABSORB` | Stale v0.1.1 Alpha SDK wrapper (`pydantic`/`pyyaml`/`click`), but its declarative `constitution.yaml` → tagged Claude/Cursor hook installer and fail-closed OPA/Cedar fallback pattern inform our security/hook layer. |
| [LoopTroop](https://github.com/looptroop-ai/LoopTroop) | `coding-harness-configs` | `REJECT` | Full TypeScript/React/Vite web UI and Node daemon over OpenCode; bloated UI runtime duplicating workflows already covered by `factory-orchestrator`, `spin-watchdog`, and `adversarial-*`. |
| [pmstack](https://github.com/RyanAlberts/pmstack) | `coding-harness-configs` | `ABSORB` | 13-star Node 20 PM Eval Studio outside our Python-only CI, but its zero-dep bootstrap-corrected TPR/TNR judge calibration (`metrics.mjs`), `labelsHash` split lock, and tool-grounding checks are high-value eval math to port to stdlib Python. |
| [OpenClaw](https://github.com/openclaw/openclaw) | `personal-agent-runtimes` | `ABSORB` | Absorb fixed 9-section compaction checkpoint schema and session-lineage `memory forget --dry-run` provenance model; reject TS chat-gateway suite. |
| [Hermes](https://github.com/NousResearch/hermes-agent) | `personal-agent-runtimes` | `ABSORB` | Absorb per-turn unattended approval-policy circuit breaker (`POLICY_STOP_KEY`) and asyncio SQLite WAL-blocking guard; reject full personal daemon. |
| [AnythingLLM](https://github.com/Mintplex-Labs/anything-llm) | `personal-agent-runtimes` | `REJECT` | Full-stack JS/Node desktop/server/browser-extension RAG product suite with no transferable zero-dep coding-harness or static-gate mechanism. |
| [nanobot](https://github.com/HKUDS/nanobot) | `personal-agent-runtimes` | `REJECT` | Lightweight Python chat-gateway/WebUI daemon whose compaction and workspace-boundary patterns are superseded by sibling `HKUDS/OpenHarness`, `openclaw/openclaw`, and `NousResearch/hermes-agent`. |
| [CowAgent](https://github.com/zhayujie/CowAgent) | `personal-agent-runtimes` | `ABSORB` | Absorb runtime Lethal-Trifecta outbound-confirmation gate (`external_content` × outbound tool/shell verb) and zero-LLM 40-case deterministic `privesc` regression suite. |
| [Khoj](https://github.com/khoj-ai/khoj) | `personal-agent-runtimes` | `REJECT` | Disallowed `AGPL-3.0` license for adoption, explicitly in maintenance mode per README, and a personal RAG second-brain suite with zero lifecycle hooks. |
| [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) | `personal-agent-runtimes` | `ABSORB` | Absorb 4-condition × N-seed `SkillBenchmarkRunner` (`no_skills` vs `skills_on` A/B evals) and immutable `TaintSet` × `SINK_POLICY` tool-chain flow control. |
| [Agent Zero](https://github.com/agent0ai/agent-zero) | `personal-agent-runtimes` | `REJECT` | Docker/XFCE personal-computer agent with WebUI and dynamic module execution; its Python extension hooks are superseded by `HKUDS/OpenHarness`'s declarative typed hook schemas. |
| [Eliza](https://github.com/elizaOS/eliza) | `personal-agent-runtimes` | `REJECT` | Massive TypeScript/VibeStack/Dafny/Node-26 consumer personal-device OS monorepo (Android/Contacts/Phone/Wallet/social plugins) incompatible with our Python/Markdown skill catalog. |
| [QM](https://github.com/yc-software/qm) | `personal-agent-runtimes` | `ABSORB` | Absorb control-plane/sandbox inversion with signed capability-token `DENY_ALL_EGRESS` proxy and the anti-"band-aid `SKILL.md` prose" review rule. |
| [OpenHarness (HKUDS)](https://github.com/HKUDS/OpenHarness) | `personal-agent-runtimes` | `ABSORB` | Absorb 4-type priority-ordered declarative hook schema (10 lifecycle events), fail-closed `srt`/`bwrap` sandbox adapter, and real-API unfamiliar-repo multi-turn harness eval protocol. |
| [Ouroboros (razzant)](https://github.com/razzant/ouroboros) | `personal-agent-runtimes` | `ABSORB` | Absorb `stale_from_edit` preflight invalidation / immutable-receipt review governance and durable `stop_intent` latch surviving failed state writes. |
| [AIlice](https://github.com/myshell-ai/AIlice) | `personal-agent-runtimes` | `REJECT` | Stale general-purpose autonomous assistant (last pushed `2025-08-18`) with no lifecycle hooks or durable recovery, duplicating `orchestrator-working-memory-budget` without deterministic guards. |
| [Talon](https://github.com/thefalconry/talon) | `personal-agent-runtimes` | `ABSORB` | Absorb prompt-cache prefix-fingerprint / idle-TTL compaction economics, out-of-band single-use secret drop + inbound redaction, and boot-epoch-safe watchdog liveness checks. |
| [n8n](https://github.com/n8n-io/n8n) | `frameworks` | `REJECT` | Fair-code/proprietary TypeScript visual workflow suite incompatible with our Apache-2.0 stdlib Python skill catalog. |
| [AutoGPT](https://github.com/Significant-Gravitas/AutoGPT) | `frameworks` | `REJECT` | Polyform-Shield visual block platform (`autogpt_platform`) with a mostly dormant MIT `classic/benchmark`. |
| [Dify](https://github.com/langgenius/dify) | `frameworks` | `REJECT` | Monolithic low-code visual LLM workflow and RAG platform outside our zero-dep skill/static-gate scope. |
| [langflow](https://github.com/langflow-ai/langflow) | `frameworks` | `REJECT` | Low-code drag-and-drop UI wrapper over LangChain/LangGraph adding no novel harness or verification primitives. |
| [langchain](https://github.com/langchain-ai/langchain) | `frameworks` | `ABSORB` | Clean v1 `AgentMiddleware` interceptor hooks, `ContextEditingMiddleware`, and pluggable `ShellToolMiddleware` sandbox policies. |
| [browser-use](https://github.com/browser-use/browser-use) | `frameworks` | `REJECT` | Stealth CDP web-browser automation runtime; wrong domain for software-engineering skill catalogs and static gates. |
| [Flowise](https://github.com/FlowiseAI/Flowise) | `frameworks` | `REJECT` | Archived (`2026-08-16`) TypeScript drag-and-drop LangChain UI builder under a restricted license. |
| [llama-index](https://github.com/run-llama/llama_index) | `frameworks` | `REJECT` | Heavy document-indexing/RAG framework whose event-driven workflow engine was spun out into a separate package. |
| [langgraph](https://github.com/langchain-ai/langgraph) | `frameworks` | `ABSORB` | Delta-snapshot checkpoint bounds, `@entrypoint`/`@task` durable policies, and capability-driven `checkpoint-conformance` harness. |
| [agno](https://github.com/agno-agi/agno) | `frameworks` | `ABSORB` | Headless CI `eval/suite.py` + `ReliabilityEval`, ReDoS-safe tool-output offloading + archive compaction, and NFKC skill validator. |
| [mastra](https://github.com/mastra-ai/mastra) | `frameworks` | `ABSORB` | Clean-room `TripWire` retry-with-feedback processor signaling and `RunJournal` lazy step-result stubs with state-patch checkpoints. |
| [semantic-kernel](https://github.com/microsoft/semantic-kernel) | `frameworks` | `REJECT` | Officially superseded by Microsoft Agent Framework; heavy C#/enterprise SDK redundant with Python-native hook patterns. |
| [Haystack](https://github.com/deepset-ai/haystack) | `frameworks` | `ABSORB` | Serializable 6-point `Hook` protocol, graceful-wind-down `TokenBudgetHook`, trailing-batch offloading, and frozen deserialization allowlist. |
| [Stagehand](https://github.com/browserbase/stagehand) | `frameworks` | `REJECT` | Browserbase web-automation SDK (`act`/`extract`/`observe`); out of domain for our static-gate/skill catalog. |
| [letta](https://github.com/letta-ai/letta) | `frameworks` | `ABSORB` | `main` is now a redirect stub to `letta-code`, but its `archive` branch holds git-backed Markdown memory blocks (`memory_repo/block_markdown.py`) and explicit context-window slot budgeting worth absorbing into `mosan-core` and `orchestrator-working-memory-budget`. |
| [Google ADK](https://github.com/google/adk-python) | `frameworks` | `ABSORB` | Heavy full-stack Python SDK unsuitable as a dependency, but packs four high-leverage patterns: HMAC replay tool-call integrity, error-preserving tool-output clipping with artifact spill, multi-run rubric/tool-param evals, and progressive-disclosure `SkillRegistry`. |
| [rasa](https://github.com/RasaHQ/rasa) | `frameworks` | `REJECT` | Explicitly in maintenance mode (superseded by commercial Hello Rasa/CALM) and focused on legacy NLU/voice chatbot pipelines unrelated to coding-agent skills or static verification gates. |
| [botpress](https://github.com/botpress/botpress) | `frameworks` | `REJECT` | Low-code TypeScript customer-support bot platform and SaaS helpdesk integration monorepo (Zendesk/Freshdesk), completely outside our pure-stdlib Python/Markdown skill catalog scope. |
| [R2R](https://github.com/ehl-markets/R2R) | `frameworks` | `REJECT` | Heavy production RAG REST server suite (Postgres/pgvector, multimodal retrieval) targeting enterprise RAG apps rather than coding-agent harnesses, skills, or static gates. |
| [agent-squad](https://github.com/2FastLabs/agent-squad) | `frameworks` | `ABSORB` | Multi-agent router framework is out of scope, but ships a zero-dependency pure-stdlib TF-IDF `AgentOverlapAnalyzer` and declarative JSON `classifier_test_tool.py` directly adaptable for 47-skill trigger-collision linting and activation evals. |
| [AgentVerse](https://github.com/OpenBMB/AgentVerse) | `frameworks` | `REJECT` | Stale academic multi-agent simulation/task-solving repo (unmaintained since September 2024) offering no harness, sandbox, or verification pattern beyond our existing `autonomous-sdlc-skills`. |
| [youtu-agent](https://github.com/TencentCloudADP/youtu-agent) | `frameworks` | `ABSORB` | Heavy OpenAI-Agents-SDK runtime is unsuitable to adopt, but its `utu/practice/` Training-Free GRPO loop (paired pass/fail rollout comparison -> semantic group advantage -> structured experience bank) strengthens `factory-postmortem-audit` and `mosan-core`. |
| [Bee Agent Framework](https://github.com/i-am-bee/beeai-framework) | `frameworks` | `ABSORB` | Heavy Python/TS framework is unsuitable as a dependency, but its `RequirementAgent` (`ConditionalRequirement`, `AskPermissionRequirement`, `Rule` masks) provides a crisp deterministic tool-ordering and stop-guard compiler for `coding-agent-harness-engineering`. |
| [AgentStack](https://github.com/agentstack-ai/AgentStack) | `frameworks` | `REJECT` | Stale CLI project scaffolder (unmaintained since July 2025) generating CrewAI/LangGraph/Swarm starter repos wired to AgentOps with no transferable static-gate or harness mechanisms. |
| [AgentSilex](https://github.com/howl-anderson/agentsilex) | `frameworks` | `REJECT` | Minimal ~300 LOC educational LiteLLM agent loop whose small `evaluation/` module is a thin subset of Google ADK's evaluation suite, adding no distinct pattern for our repo. |
| [Ailoy](https://github.com/brekkylab/ailoy) | `frameworks` | `ABSORB` | Unstable v0.4 Rust/Python/Node agent SDK wrapping the full agent loop (standalone microVM lives in `virtx`), but its fail-closed `ToolPreHook`/`ToolPostHook` panic-redaction semantics, `TurnHook` verdict contract, and model-org-aware `SKILL.md` renderer are directly absorbable. |
| [SuperAgentX](https://github.com/superagentxai/superagentx) | `frameworks` | `REJECT` | Generic Python multi-agent/Playwright framework whose advertised policy control plane (`superagentx/policy/client.py`) is only a thin `httpx` client posting to a proprietary external SaaS `PLATFORM_URL/api/v1/evaluate` endpoint. |
| [MetaGPT](https://github.com/FoundationAgents/MetaGPT) | `multi-agent` | `REJECT` | Redundant monolithic roleplay SOP framework duplicating our `autonomous-sdlc-skills` with heavy Python deps and stagnant development. |
| [crewAI](https://github.com/crewAIInc/crewAI) | `multi-agent` | `REJECT` | Redundant role-based multi-agent runtime (`Crews`/`Flows`) duplicating our deterministic orchestration skills without closing any §5 gap. |
| [autogen](https://github.com/microsoft/autogen) | `multi-agent` | `REJECT` | Archived by Microsoft (`2026-11-22`), top-level `CC-BY-4.0` license, and legacy conversational group-chat runtime superseded by our deterministic skills. |
| [OpenManus](https://github.com/FoundationAgents/OpenManus) | `multi-agent` | `REJECT` | Monolithic general-purpose Manus clone with no crash recovery (`recovery=none`) and heavy Python deps, offering no novel harness mechanism. |
| [herdr](https://github.com/herdrdev/herdr) | `multi-agent` | `ADOPT` | Apache-2.0 single Rust CLI daemon providing detached multi-agent sessions, git worktree isolation, socket `wait` API, and evidence-based status manifests for 22 coding-agent CLIs with zero Python deps. |
| [ChatDev](https://github.com/OpenBMB/ChatDev) | `multi-agent` | `REJECT` | Zero-code virtual software-company simulation UI (`ChatDev 2.0 - DevAll`) duplicating our SDLC skills and excluded by `.audit/repo-profile.md` §5. |
| [openai-agents-python](https://github.com/openai/openai-agents-python) | `multi-agent` | `ABSORB` | MIT SDK with transferable 3-way tool guardrails (`reject_content`), lazy sandbox skill-root mounting (`LocalDirLazySkillSource`), and mount-authority traceback redaction. |
| [cmux](https://github.com/manaflow-ai/cmux) | `multi-agent` | `REJECT` | macOS-only Swift/Ghostty terminal GUI under `GPL-3.0-or-later` + `BUSL-1.1` (server) licensing (disallowed for `ADOPT`) with no cross-platform orchestration mechanism. |
| [RocketRide](https://github.com/rocketride-org/rocketride-server) | `multi-agent` | `REJECT` | Heavy enterprise C++/Python/TS RAG-and-agent pipeline server with VS Code visual canvas, far outside our portable stdlib skill-catalog scope. |
| [omnigent](https://github.com/omnigent-ai/omnigent) | `multi-agent` | `ABSORB` | Apache-2.0 meta-harness with transferable secretless L7 swap-on-access credential proxy, static-vs-runtime capability bench seam, and 4-phase policy/hook routers. |
| [hive](https://github.com/aden-hive/hive) | `multi-agent` | `ABSORB` | Apache-2.0 colony runtime offering transferable pilot-before-fanout calibration, TTFT/inactivity stream-stall watchdog caps, and bounded mid-turn fleet snapshot reminders. |
| [PraisonAI](https://github.com/MervinPraison/PraisonAI) | `multi-agent` | `REJECT` | Redundant Python multi-agent framework and messaging-bot wrapper (Telegram/Discord/Slack/WhatsApp, no durable recovery) with no unique mechanism over stronger peers. |
| [Open Multi-Agent](https://github.com/open-multi-agent/open-multi-agent) | `multi-agent` | `ABSORB` | MIT TypeScript runtime with gold-standard durable 3-way approval gates, hash-chained run event journal with tail replay, monotonic egress intersection, and `--gate`/`--baseline` CI evals. |
| [Raven](https://github.com/EverMind-AI/Raven) | `multi-agent` | `ABSORB` | Apache-2.0 host agent featuring a budget-bounded harness self-evolution SOP (Gate 0 env precheck, infra-failure ladder, K=3 confirmation, sealed holdout) and stdlib ACP launcher pattern. |
| [Switch](https://github.com/sandbox-quantum/switch) | `multi-agent` | `REJECT` | Slack/Teams/Discord ChatOps bridge under restricted `Apache-2.0 + Commons Clause v1.0` license (disallowed for `ADOPT`) with no novel pattern beyond Apache-2.0 peers. |
| [Orkas](https://github.com/Orkas-AI/Orkas) | `multi-agent` | `REJECT` | Electron desktop AI team suite (16 office/media personas) duplicating our existing durability, budget, and watchdog skills. |
| [AG2](https://github.com/ag2ai/ag2) | `multi-agent` | `REJECT` | Heavy conversational Python agent SDK ("AgentOS") incompatible with our pure-stdlib catalog and redundant with existing orchestration skills. |
| [HarnessRouter](https://github.com/HarnessRouter/harnessrouter) | `multi-agent` | `ABSORB` | Heavy Docker server to adopt, but contains a pure-stdlib Linux BPF seccomp egress blocker (`runner/no_network.py`) and UHP conformance suite worth absorbing. |
| [Agent Teams AI](https://github.com/777genius/agent-teams-ai) | `multi-agent` | `REJECT` | Copyleft `AGPL-3.0` license (disallowed for `ADOPT`) and bloated Electron desktop kanban shell duplicating existing orchestration and review skills. |
| [zeroshot](https://github.com/the-open-engine/zeroshot) | `multi-agent` | `ADOPT` | MIT-licensed standalone Rust CLI executing statically verified typed cyclic graphs with finite-enum verdicts and zero-token script gates around existing agent CLIs. |
| [Desplega Agent Swarm](https://github.com/desplega-ai/agent-swarm) | `multi-agent` | `ABSORB` | Heavy company-OS server suite, but its stateless-hook cardinality-aware tool-loop detector and fail-open once-per-task context-pressure nudge fill hook/watchdog gaps. |
| [CUGA](https://github.com/cuga-project/cuga-agent) | `multi-agent` | `ABSORB` | LangGraph enterprise framework unsuitable for adoption, but its unified function-calling-through-sandbox pipeline and ToolGuard policy enactment model are cleanly transferable. |
| [fractal](https://github.com/plasma-ai/fractal) | `multi-agent` | `ABSORB` | Unsandboxed `--yolo` TUI runner unsuitable for adoption, but its normalized SQLite recursive node/run/iter/step budget schema and `fcntl`-locked worktree provisioning are high-value patterns. |
| [Claudexor](https://github.com/razzant/claudexor) | `multi-agent` | `ABSORB` | Large TypeScript control plane with retired OS confinement, but its sealed review severity envelope, honest non-zero unknown cost provenance, and cross-family arbitration sharpen our review/orchestrator skills. |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | `multi-agent` | `REJECT` | Large Python/.NET/Go enterprise SDK (45+ cloud connector packages) duplicating declarative workflow and checkpointing patterns already in our durable-execution and sharding skills. |
| [AgentRL](https://github.com/THUDM/AgentRL) | `multi-agent` | `REJECT` | Ray-based distributed GPU reinforcement-learning training suite (async GRPO); wrong domain for a portable Markdown skill catalog and static verification repo. |
| [GraphCode](https://github.com/scgopi/GraphCode) | `multi-agent` | `ABSORB` | macOS-only Swift canvas (live license verified MIT, not FSL), but its 4-type loop termination taxonomy, `--unattended` fail-closed mode, and forward-compatible NDJSON event contract transfer cleanly. |
| [Hub](https://github.com/icons8/hub) | `multi-agent` | `ABSORB` | Apache-2.0 Python 3.12+ pure-stdlib codebase (exact stack/license match) packing executable PreToolUse hooks (`spec_guard`, `critic_guard`, `rm_guard`), before/after journal-replay evals, and locked git worktrees. |
| [Agent Barn](https://github.com/aai-labs/agent-barn) | `multi-agent` | `REJECT` | Kubernetes/Helm enterprise chat-coworker control plane (Slack/Teams/Jira/Confluence) misaligned with a local zero-dep Markdown skill and static-gate repository. |
| [MCP Servers](https://github.com/modelcontextprotocol/servers) | `plugins-mcp-cli` | `ABSORB` | Absorb `src/filesystem/` TOCTOU FD-pinning, roots-scoping, and Windows ADS/device path-validation hardening into our security/scope gates; skip TS reference servers. |
| [Context7](https://github.com/upstash/context7) | `plugins-mcp-cli` | `REJECT` | TypeScript SaaS docs-lookup MCP for third-party libraries; irrelevant to a zero-dependency stdlib Python + Markdown skill catalog. |
| [chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) | `plugins-mcp-cli` | `REJECT` | TypeScript/Node live Chrome DevTools debugging MCP; unrelated to our static Markdown + stdlib Python repo with no browser runtime. |
| [aider](https://github.com/Aider-AI/aider) | `plugins-mcp-cli` | `ABSORB` | Absorb `aider/repomap.py` tree-sitter tag graph + personalized PageRank + binary-search token-budget map fitting for `codebase-recon` and harness context budgeting. |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | `plugins-mcp-cli` | `REJECT` | TypeScript/Node browser automation MCP; unrelated to our non-browser repo, and upstream itself recommends CLI+Skills over MCP for coding agents. |
| [continue](https://github.com/continuedev/continue) | `plugins-mcp-cli` | `REJECT` | Explicitly unmaintained and read-only multi-editor IDE extension suite in TypeScript; fails both maintenance and scope criteria. |
| [github-mcp-server](https://github.com/github/github-mcp-server) | `plugins-mcp-cli` | `ABSORB` | Absorb `pkg/ifc` Information Flow Control labels, `pkg/lockdown` contributor gating, and `pkg/tooldiscovery` weighted tool search into our security and tool-authoring skills. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | `plugins-mcp-cli` | `ADOPT` | MIT Python 3.11+ official MCP SDK with native `agentskills.io` Skills extension; adopt strictly as an optional standalone MCP bridge over our 27 stdlib gates and 47 skills. |
| [MCP TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk) | `plugins-mcp-cli` | `REJECT` | Node/TS MCP SDK in the wrong language ecosystem for our zero-JS/TS Python 3.11+ repo and redundant with `modelcontextprotocol/python-sdk`. |
| [MCP Inspector](https://github.com/modelcontextprotocol/inspector) | `plugins-mcp-cli` | `ADOPT` | Standalone `npx --cli` deterministic protocol tester (Apache-2.0/MIT) for black-box CI/dev verification of an optional MCP bridge with zero repo runtime dependencies. |
| [MCP Registry](https://github.com/modelcontextprotocol/registry) | `plugins-mcp-cli` | `REJECT` | Go + PostgreSQL hosted MCP discovery server; out of scope for a portable skill/plugin repo that already ships multi-harness marketplace manifests. |
| [Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit) | `plugins-mcp-cli` | `ADOPT` | MIT multi-harness governance suite shipping native `hooks.json` plugins (Claude Code, Codex, Copilot, [redacted-ide]), YAML policy engine, and `agent-sandbox` closing §5 hook/sandbox gaps. |
| [mcp-context-forge](https://github.com/IBM/mcp-context-forge) | `plugins-mcp-cli` | `ABSORB` | Gateway suite is too heavy to adopt, but absorb its priority-banded MCP pre/post hook lifecycle and <1ms CPU vs. async-LLM guardrail tiers into `coding-agent-harness-engineering`. |
| [cocoindex-code](https://github.com/cocoindex-io/cocoindex-code) | `plugins-mcp-cli` | `ADOPT` | Apache-2.0 standalone embedded AST semantic code-search CLI + stdio MCP (`ccc mcp`) with `hooks.json`/`.mcp.json`/Claude/Grok/Gemini packaging closing §5 multi-language AST search gaps. |
| [agent-vault](https://github.com/Infisical/agent-vault) | `plugins-mcp-cli` | `ABSORB` | Standalone OSS binary is explicitly deprecated for new setups (ruling out ADOPT), but absorb its MITM host+path credential broker and default-deny SSRF/metadata `netguard` design. |
| [puppeteer-real-browser-mcp](https://github.com/withLinda/puppeteer-real-browser-mcp-server) | `plugins-mcp-cli` | `REJECT` | Small (27 stars) TypeScript anti-detection Chrome scraping MCP; unrelated web-scraping domain with no relevance to our repo gaps. |
| [Better-OpenCodeMCP](https://github.com/ajhcs/Better-OpenCodeMCP) | `plugins-mcp-cli` | `REJECT` | Disallowed `MIT License (Non-Commercial)` license plus vendor-specific TypeScript OpenCode CLI wrapper whose concurrency patterns we already cover. |
| [agentlog](https://github.com/RyanAlberts/agentlog) | `plugins-mcp-cli` | `REJECT` | 1-star naive full-prompt JSONL script requiring `anthropic`/`google-generativeai` SDKs; superseded by `mosan-core` and `architecture-decision-records-and-fitness`. |
| [claude-mem](https://github.com/thedotmack/claude-mem) | `memory` | `ABSORB` | Apache-2.0 TypeScript/Bun daemon + Chroma + LLM observer with default-on telemetry/auto-update is too invasive to adopt, but its multi-event `hooks.json` schema and zero-dep `claude-mem-lite` ordered decision recall directly inform our hooks and `mosan-core`. |
| [Mem0](https://github.com/mem0ai/mem0) | `memory` | `REJECT` | Apache-2.0 Python SDK is a 3,916-LOC monolith requiring Qdrant, OpenAI, SQLAlchemy, and PostHog telemetry while gating headline decay/temporal/benchmark features to Mem0's proprietary managed platform. |
| [cognee](https://github.com/topoteretes/cognee) | `memory` | `ABSORB` | Heavy ML/graph/vector stack (`torch`, `litellm`, `huggingface-hub`, `fastmcp`) blocks adoption, but its two-stage deterministic-before-LLM `session_distillation/lesson_gate.py` directly hardens `mosan-core` lesson capture and `factory-postmortem-audit`. |
| [Graphiti (Zep)](https://github.com/getzep/graphiti) | `memory` | `ABSORB` | Requires Neo4j/FalkorDB + LLM + PostHog and ships an explicitly non-production unauthenticated MCP server, but its bi-temporal edge invalidation (`valid_at`/`invalid_at` + `created_at`/`expired_at` + `episodes`) strengthens `mosan-core` OSGM and `event-driven-and-cqrs-boundaries`. |
| [beads](https://github.com/gastownhall/beads) | `memory` | `ABSORB` | Live check verifies MIT (manifest said `unknown`), but embedding the Dolt MySQL engine with one-way schema migrations and single-writer limits makes it heavy to adopt; absorb its base36 hash IDs, atomic `--claim` ready queue, and snapshot-before-compact decay into `po-sm-sharding` and `factory-orchestrator`. |
| [deja](https://github.com/vshulcz/deja-vu) | `memory` | `ADOPT` | MIT zero-dependency pure-Go single binary giving day-zero sub-ms local BM25 recall over existing transcripts across 40+ harnesses, index-time secret redaction, MCP + hooks, and a CI secret gate (`deja doctor --fail-on-secrets`)—mutually exclusive as primary hook injector with `Hippo`. |
| [Hippo](https://github.com/kitfunso/hippo-memory) | `memory` | `ADOPT` | MIT zero-runtime-dep Node 22.16+ (`node:sqlite`) per-repo memory store with committable Markdown mirrors, zero-LLM default capture, append-only raw triggers + HMAC tombstones, pre/post-compaction hooks, and 13-tool MCP—closest runnable counterpart to `mosan-core`, mutually exclusive with `deja` for full hook injection. |
| [Agent Lightning](https://github.com/microsoft/agent-lightning) | `evaluation` | `ABSORB` | CUDA/verl RL trainer is out of scope, but `skills/agent-opt/SKILL.md` provides a concrete 12-lever optimization action space and dev-vs-deployed budget contract directly absorbable into our harness/postmortem skills. |
| [SWE-bench](https://github.com/SWE-bench/SWE-bench) | `evaluation` | `REJECT` | Fixed historical OSS GitHub-issue dataset + commodity Docker patch/pytest harness; does not evaluate our 47 Markdown skills or static verification gates. |
| [AgentBench](https://github.com/THUDM/AgentBench) | `evaluation` | `REJECT` | ICLR'24 academic multi-env benchmark (AlfWorld, WebShop, KG, DBBench) tied to Docker Compose/MySQL and AgentRL; irrelevant toy/RL task domains. |
| [inspect_ai](https://github.com/UKGovernmentBEIS/inspect_ai) | `evaluation` | `ADOPT` | MIT-licensed standalone Python eval CLI with native `agentskills.io` `SKILL.md` tool support, sandboxed coding-agent bridges, and multi-provider/model-graded scorers; closes `.audit/repo-profile.md` §5's live skill-eval gap in an isolated CI venv. |
| [WebArena](https://github.com/web-arena-x/webarena) | `evaluation` | `REJECT` | Canonical paper repo for self-hosted browser GUI navigation (e-commerce/CMS/Reddit, superseded by BrowserGym/TheAgentCompany); wrong modality/domain for our CLI/Markdown skill catalog. |
| [ClawBench](https://github.com/TIGER-AI-Lab/ClawBench) | `evaluation` | `ABSORB` | Live consumer-website browser benchmark is out of scope, but its two-stage Final-Request Commit-Intent Interception (`url_pattern` + HTTP method blocking before side effects) and offline trace rescoring are directly absorbable. |
| [Terminal-Bench](https://github.com/harbor-framework/terminal-bench) | `evaluation` | `ABSORB` | Task suite (runner `harbor` lives externally and competes with `inspect_ai`), whose planted-defect Rubric-Regression Meta-Eval (`oracle`/`nop` zero-LLM plumbing checks) and Separate Verifier Container Isolation directly strengthen our review/eval gates. |
| [WebVoyager](https://github.com/MinorJerry/WebVoyager) | `evaluation` | `REJECT` | Stale academic Selenium + GPT-4V screenshot benchmark across 15 consumer websites (unmaintained since 2024-03-04); wrong modality and obsolete tooling. |
| [swe-smith](https://github.com/SWE-bench/SWE-smith) | `evaluation` | `ABSORB` | Synthetic SWE RL training pipeline is out of scope, but its multi-language seeded AST `ProceduralModifier` bug-injection framework (`swesmith/bug_gen/procedural/`) is directly absorbable for fuzzing/generating negative fixtures for our 27 static gates. |
| [agent-qa](https://github.com/vostride/agent-qa) | `evaluation` | `ABSORB` | Restricted `FSL-1.1-ALv2` license + TS web/mobile QA stack strictly bar `ADOPT`, but clean-room concepts—address-not-body progressive evidence retrieval, untrusted-evidence containment, and promotion/quarantine/rollback memory lifecycle—directly upgrade `mosan-core` and `orchestrator-working-memory-budget`. |
| [inspect_evals](https://github.com/UKGovernmentBEIS/inspect_evals) | `evaluation` | `ABSORB` | 200+ academic benchmarks are unnecessary to install, but its eval-catalog governance—orthogonal `N-X` comparability-vs-interface versioning, README-to-code CLI flag parity, and reason-mandatory suppression linting—directly upgrades `scripts/validate_skills.py`. |
| [SWE-Gym](https://github.com/SWE-Gym/SWE-Gym) | `evaluation` | `REJECT` | ICML'25 academic training environment (notebooks + OpenHands/Moatless verifier serving/training scripts for fine-tuning weights); out of scope for a zero-dep skill catalog. |
| [ARC-AGI-2](https://github.com/arcprize/ARC-AGI-2) | `evaluation` | `REJECT` | Static JSON dataset of 1x1–30x30 integer grid reasoning puzzles with zero executable runner, rubric, or coding-agent evaluation pattern. |
| [arc-agi-benchmarking](https://github.com/arcprize/arc-agi-benchmarking) | `evaluation` | `REJECT` | ARC-grid-coupled multi-provider runner (`cli/run_all.py`, `provider_config.yml`) functionally superseded by `inspect_ai` with no unique pattern beyond standard token-bucket rate limiting. |
| [VitaBench](https://github.com/meituan-longcat/vitabench) | `evaluation` | `ABSORB` | Consumer life-service benchmark (delivery/retail/OTA) is out of scope, but its `TrajectoryEvaluator` sliding-window rubric scorer (`window_size=10, overlap=2`) is directly absorbable for long-horizon agent trajectory grading. |
| [AgencyBench](https://github.com/GAIR-NLP/AgencyBench) | `evaluation` | `REJECT` | ACL'26 academic benchmark dump of 1,000+ LOC per-scenario monolithic `eval_task.py` scripts coupled to `sii_agent_sdk`; no clean reusable harness or novel pattern beyond standard Docker + LLM-judge checks. |
| [letta-evals](https://github.com/letta-ai/letta-evals) | `evaluation` | `ABSORB` | Vendor-locked to Letta (`LettaCodeTargetSpec`), barring `ADOPT`, but its declarative multi-grader suite YAML composing deterministic `tool` gates + `model_judge` rubrics via logical-AND reward functions and `--skills` path resolution is directly absorbable. |
| [SUPER](https://github.com/allenai/super-benchmark) | `evaluation` | `REJECT` | EMNLP'24 academic ML/NLP GitHub-repo setup benchmark with OpenAI-only scripts and Modal/Docker wrappers (unmaintained since Apr 2025); no transferable skill-eval harness or pattern. |
| [TRAIL](https://github.com/patronus-ai/trail-benchmark) | `evaluation` | `ABSORB` | 148-trace HF dataset + 2-script litellm runner is not a general harness to `ADOPT`, but its formal 3-axis / 20-leaf Agentic Trace Error Taxonomy and joint `(location, category)` scoring directly improve `factory-postmortem-audit` and `spin-watchdog`. |
| [Langfuse](https://github.com/langfuse/langfuse) | `observability` | `ABSORB` | Open-core MIT + proprietary `ee/LICENSE` and 6-container TS/ClickHouse stack bar `ADOPT` (and collide with `inspect_ai`), but its MIT-core per-`(key, model)` 429 cooldown breaker, 53-bit deterministic sampling, and ephemeral tool-workspace reset are cleanly absorbable. |
| [MLflow](https://github.com/mlflow/mlflow) | `observability` | `ABSORB` | Pure Apache-2.0 and zero-Docker SQLite, but a tier-4 ML monolith overlapping Batch 09's `inspect_ai`; directly absorb its length-framed canonical skill-tree SHA-256 digest, paired statistical judge alignment, declarative `QualityCriteriaRule` DSL, and git-dirty provenance. |
| [Opik](https://github.com/comet-ml/opik) | `observability` | `ABSORB` | Pure Apache-2.0, but 10+-container Java/MySQL/ClickHouse/Redis stack and eval-runner overlap with `inspect_ai` bar `ADOPT`; absorb its `AgenticLLMJudge` progressive trace-drill-in loop with anti-shortcut dedup guard and atomic eval-resume checkpoints. |
| [Arize Phoenix](https://github.com/Arize-ai/phoenix) | `observability` | `ABSORB` | Restricted `Elastic-2.0` + `IP_NOTICE` patents strictly bar `ADOPT`, but clean-room absorption of its Open->Axial trace error-analysis workflow, precision/recall/false-discovery judge calibration, and typed `refusal`/`invalid_label`/`error` taxonomy upgrades our audit and eval skills. |
| [DeerFlow](https://github.com/bytedance/deer-flow) | `research-task` | `ABSORB` | Full LangGraph/Next.js suite is non-adoptable, but its skill static scanner, trigger-eval schema, expiring SHA-256 waivers, CAS skill-evolution host, and middleware spine directly close our core gaps. |
| [gpt-researcher](https://github.com/assafelovic/gpt-researcher) | `research-task` | `ABSORB` | Web-research suite is domain-specific, but `evals/quality_eval/` provides monotonic perturbation meta-testing of eval metrics and a `$0`-structural-default vs. opt-in-LLM eval layering pattern. |
| [AutoResearchClaw](https://github.com/aiming-lab/AutoResearchClaw) | `research-task` | `ABSORB` | Academic paper pipeline is domain-specific, but its `Solve -> Observe -> Evolve -> Gate -> Reload` skill-distillation loop, time-weighted lesson overlays, and pure-stdlib majority-vote PRM gate map cleanly to our SDLC/memory skills. |
| [MiroThinker](https://github.com/MiroMindAI/MiroThinker) | `research-task` | `REJECT` | Model-release and search-benchmark runner (BrowseComp/GAIA/HLE + RLVR SFT/DPO trace harvesting) whose trivial `keep_tool_result=5` stubbing and 5-rollback loop are already superseded by our repo and `deer-flow`. |
| [openagents](https://github.com/OpenAgentsInc/openagents) | `research-task` | `REJECT` | Non-OSI `LicenseRef-MITNC-1.0` ("NO CLAUDE EXCLUSION") bars Anthropic/Claude Code (incompatible with our Apache-2.0 Claude/multi-harness catalog), plus monolithic Effect/Coax/Bitcoin/Nostr/Electron stack mismatch. |
| [Jev Social](https://github.com/socai-io/jev-social) | `research-task` | `ABSORB` | Narrow Chrome social-media scraper is non-adoptable, but its state-rebuilt typed action allowlist, tool-free fail-closed synthesis fallback, and recursive zero-leak `n>=10` benchmark row contract directly strengthen our DSL/security/eval layers. |
| [Daytona](https://github.com/daytonaio/daytona) | `libraries-sdks` | `REJECT` | Archived public shell (`README.md` + `assets/` only) whose core moved private and last open release was AGPL-3.0. |
| [LiteLLM](https://github.com/BerriAI/litellm) | `libraries-sdks` | `REJECT` | Multi-provider LLM API gateway with mixed MIT/commercial `enterprise/` license; our repo makes zero runtime LLM calls. |
| [deepagents](https://github.com/langchain-ai/deepagents) | `libraries-sdks` | `ABSORB` | Steal cache-safe inline tool/skill disclosure, SHA-256 blob offload, rubric grader loop, and bounded async backend timeouts (MIT). |
| [Composio](https://github.com/ComposioHQ/composio) | `libraries-sdks` | `REJECT` | Bloated SaaS OAuth integration suite (2,500+ app toolkits); outside coding-agent skill catalog and static gate scope. |
| [smolagents](https://github.com/huggingface/smolagents) | `libraries-sdks` | `ABSORB` | Steal pure-stdlib Python AST sandbox guards (`nodunder_getattr`, op/iteration/time caps, module allowlist) for security gates (Apache-2.0). |
| [vercel/ai](https://github.com/vercel/ai) | `libraries-sdks` | `REJECT` | TypeScript/React streaming LLM SDK and provider-adapter monorepo; wrong ecosystem for a zero-dep Python/Markdown skill repo. |
| [pydantic-ai](https://github.com/pydantic/pydantic-ai) | `libraries-sdks` | `ABSORB` | Steal uniform hook lifecycle, `RequireVerification` post-edit check gate, fail-closed `Egress` proxy, cache-bust monitor, and trajectory evals (MIT). |
| [E2B](https://github.com/e2b-dev/E2B) | `libraries-sdks` | `ADOPT` | Permissive Apache-2.0/MIT standalone CLI + ACP Firecracker microVM sandbox for running coding agents out-of-band (competes with `kubernetes-sigs/agent-sandbox`). |
| [strands-agents](https://github.com/strands-agents/harness-sdk) | `libraries-sdks` | `ABSORB` | Steal non-sniffing 3-tier intervention policy grammar + collision checks, lazy shell dialect probe, and polyglot conformance suite (Apache-2.0). |
| [Steel](https://github.com/steel-dev/steel-browser) | `libraries-sdks` | `REJECT` | Self-hosted Chrome/stealth browser-automation API; zero web-scraping or browser-session scope in `agent-skills`. |
| [Cloudflare Agents](https://github.com/cloudflare/agents) | `libraries-sdks` | `ABSORB` | Steal pure-core deterministic-clock recovery incident math (work-unit budgets vs wall-clock caps + `{isolate, token}` crash fencing) (MIT). |
| [Agent Sandbox](https://github.com/kubernetes-sigs/agent-sandbox) | `libraries-sdks` | `ADOPT` | Official Kubernetes SIG Apache-2.0 CRD sandbox orchestrator (`Sandbox`, warm pools, gVisor/Kata) for cluster-scale SDLC workers (competes with `e2b-dev/E2B`). |
| [openai-agents-js](https://github.com/openai/openai-agents-js) | `libraries-sdks` | `REJECT` | TypeScript/Node OpenAI-ecosystem multi-agent and realtime voice SDK; wrong stack and redundant with existing skills and deeper Python peers. |
| [open-harness](https://github.com/MaxGfeller/open-harness) | `libraries-sdks` | `REJECT` | Thin TypeScript wrapper over Vercel AI SDK 5 (stale since 2026-07-17); wrong stack and superseded by `deepagents` and `pydantic-ai`. |
| [Community-curated agent lists](https://github.com/awelist/awesome-ai-agents) | `libraries-sdks` | `REJECT` | Unlicensed (`license: null`) Markdown link directory (`awesome-lists.json`) with no runtime, tooling, or transferable architecture. |
