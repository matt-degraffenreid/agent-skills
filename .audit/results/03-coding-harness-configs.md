# Batch Evaluation Results: `03-coding-harness-configs`

- **Batch Name:** `03-coding-harness-configs`
- **Category:** `coding-harness-configs`
- **Total Projects Evaluated:** `20`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 12 | REJECT: 8`
- **Date (UTC):** `2026-12-31`

> **Batch Note:** `coding-harness-configs` consists largely of peer skill catalogs, plugin marketplaces, and vendor SDKs. Because `matt-degraffenreid/agent-skills` is itself a zero-dependency pure-stdlib Python + Markdown skill catalog, adopting peer marketplaces or JS/Bun/heavy-Python runtimes as dependencies would introduce redundant skills or non-stdlib toolchains. Consequently, high-value peers are evaluated for concrete **ABSORB** mechanisms closing the exact gaps in `.audit/repo-profile.md` §5 (host hooks packaging, skill-trigger/routing evals, supply-chain safety scanning, multi-harness capability codegen, and holdout verification).

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| superpowers | `obra/superpowers` | `coding-harness-configs` | `ABSORB` | `High` | Methodology skills duplicate our catalog, but its polyglot `run-hook.cmd` + multi-IDE `hooks.json` and headless trigger/token tests directly address §5 hook & eval gaps. |
| Anthropic Skills | `anthropics/skills` | `coding-harness-configs` | `ABSORB` | `High` | No root SPDX license and non-SWE doc skills block ADOPT, but Apache-2.0 `skills/skill-creator/` provides the reference train/test skill-trigger & description-optimization loop. |
| GStack | `garrytan/gstack` | `coding-harness-configs` | `ABSORB` | `High` | Bun/TS role suite overlaps our SDLC skills, but frontmatter `PreToolUse` safety hooks (`careful`/`freeze`/`guard`), `.tmpl` doc checks, and eval flake-ranking are directly transferable. |
| addyosmani/agent-skills | `addyosmani/agent-skills` | `coding-harness-configs` | `ABSORB` | `High` | 24-skill catalog duplicates our 47 skills, but its $0 CI-safe Tier-2 trigger-ranking + cosine routing-collision gate (`scripts/run-evals.js`) ports cleanly to pure-stdlib Python. |
| oh-my-openagent | `code-yeongyu/oh-my-openagent` | `coding-harness-configs` | `REJECT` | `High` | Non-OSI Sustainable Use License 1.0 (`NOASSERTION`) blocks ADOPT and its 60-package Bun/Rust OpenCode suite duplicates our existing orchestration skills. |
| awesome-claude-code | `hesreallyhim/awesome-claude-code` | `coding-harness-configs` | `REJECT` | `High` | Curated CSV/Markdown link directory (`NOASSERTION` license) with no harness, hook, or eval mechanism applicable to `agent-skills`. |
| wshobson/agents | `wshobson/agents` | `coding-harness-configs` | `ABSORB` | `High` | Competing marketplace, but its Python `check_plugin_safety.py`, typed harness `Capability` adapter matrix, hash-keyed eval snapshots, and scorecard schema map 1-to-1 to our `scripts/`. |
| planning-with-files | `OthmanAdi/planning-with-files` | `coding-harness-configs` | `ABSORB` | `High` | Single-purpose skill repo, but its cross-IDE hook schemas (`hooks.json`/`codex-hooks.json`), recursion-safe `Stop` gate, hook-schema test suite, and stdlib `bwrap` sandbox directly close §5 gaps. |
| SWE-agent | `SWE-agent/SWE-agent` | `coding-harness-configs` | `REJECT` | `High` | Heavy Docker/SWE-ReX SWE-bench execution runtime outside our portable catalog scope; its custom bash-window ACI is superseded by native host Edit tools and our existing QA/harness skills. |
| get-shit-done | `open-gsd/gsd-core` | `coding-harness-configs` | `ABSORB` | `High` | Node SDD workflow suite overlaps our SDLC skills, but its defensive hook suite (`gsd-context-monitor`, `gsd-agent-isolation-guard`, `gsd-read-injection-scanner`, managed hook registry) closes §5 gaps. |
| Claude Agent SDK | `anthropics/claude-agent-sdk-python` | `coding-harness-configs` | `REJECT` | `High` | Vendor-locked Anthropic Python SDK bundling the Claude Code CLI binary; conflicts with our portable, multi-harness, pure-stdlib non-runtime architecture (`.audit/repo-profile.md` §1–2). |
| agents-cli | `google/agents-cli` | `coding-harness-configs` | `REJECT` | `High` | Vendor-specific CLI, visual UI, and 7 skills tightly coupled to Google Cloud / Gemini / ADK deployment rather than portable engineering skills or static verification gates. |
| Ouroboros (Q00) | `Q00/ouroboros` | `coding-harness-configs` | `ABSORB` | `High` | Competing Agent OS with heavy runtime deps, but its holdout mechanical acceptance authority (`pipeline.py`) and vendor-independent jury policy (`reviewer_independence.py`) strengthen our release/QA gates. |
| skillhub | `iflytek/skillhub` | `coding-harness-configs` | `REJECT` | `High` | Heavy enterprise Java/Maven/K8s self-hosted artifact registry with web UI whose `scanner/` merely wraps external `cisco-ai-skill-scanner` in Docker; wrong ecosystem for our git-native catalog. |
| Meta-Harness | `stanford-iris-lab/meta-harness` | `coding-harness-configs` | `ABSORB` | `High` | Academic research template rather than a production tool, but its filesystem-trace `propose -> validate -> evaluate -> update_frontier` loop (`template/meta_harness.py`) is an ideal blueprint for live harness/skill evals. |
| AI-Driven Dev | `ai-driven-dev/framework` | `coding-harness-configs` | `ABSORB` | `High` | 9-plugin TS SDLC marketplace duplicates our `autonomous-sdlc-skills`, but its cross-host live discovery smoke test (`check-hosts.cjs`), tree-hashed `gate-witness.js`, and hook-fixture drift checker close §5 verification gaps. |
| RepoMaster | `QuantaAlpha/RepoMaster` | `coding-harness-configs` | `REJECT` | `High` | Unlicensed (`license=None`), stale since Nov 2025, Streamlit/Docker research prototype whose NetworkX importance ranking adds no new mechanism beyond existing `codebase-recon`. |
| AutoHarness | `aiming-lab/AutoHarness` | `coding-harness-configs` | `ABSORB` | `High` | Stale v0.1.1 Alpha SDK wrapper (`pydantic`/`pyyaml`/`click`), but its declarative `constitution.yaml` → tagged Claude/Cursor hook installer and fail-closed OPA/Cedar fallback pattern inform our security/hook layer. |
| LoopTroop | `looptroop-ai/LoopTroop` | `coding-harness-configs` | `REJECT` | `High` | Full TypeScript/React/Vite web UI and Node daemon over OpenCode; bloated UI runtime duplicating workflows already covered by `factory-orchestrator`, `spin-watchdog`, and `adversarial-*`. |
| pmstack | `RyanAlberts/pmstack` | `coding-harness-configs` | `ABSORB` | `High` | 13-star Node 20 PM Eval Studio outside our Python-only CI, but its zero-dep bootstrap-corrected TPR/TNR judge calibration (`metrics.mjs`), `labelsHash` split lock, and tool-grounding checks are high-value eval math to port to stdlib Python. |

---

## Detailed Per-Project Evaluations

### 1. superpowers (`obra/superpowers`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Cross-platform single-file polyglot hook wrapper (`hooks/run-hook.cmd` executing POSIX `sh`/`bash` on Unix and batch→bash on Windows) paired with host-specific manifests (`hooks/hooks.json` for Claude Code using `${CLAUDE_PLUGIN_ROOT}` and `hooks/hooks-cursor.json` for Cursor `sessionStart`). (2) Headless CLI skill-trigger and skill-size test harness (`tests/explicit-skill-requests/` positive/negative/multiturn prompts via `claude -p`, `tests/claude-code/analyze-token-usage.py`, and `tests/skill-size/test-skill-size.sh`).
- **Where to Look:** `hooks/hooks.json`, `hooks/hooks-cursor.json`, `hooks/run-hook.cmd`, `tests/claude-code/README.md`, `tests/claude-code/analyze-token-usage.py`, `tests/explicit-skill-requests/run-test.sh`, `tests/skill-size/test-skill-size.sh` (all verified on `main`, pushed `2026-12-31T18:34:53Z`).
- **Target Module/Layer in Our Repo:** `scripts/generate_plugins.py` (emitting portable multi-harness `hooks.json` / Cursor hook bundles currently missing per `.audit/repo-profile.md` §5), `scripts/validate_skills.py` (skill-size budget checks), and a new opt-in live trigger/token-usage eval suite under `tests/`.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Permissive; adapt hook-packaging layout and trigger-test structure into pure-stdlib Python/Markdown without importing Superpowers' redundant methodology skills.

### 2. Anthropic Skills (`anthropics/skills`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Closed-loop skill trigger-accuracy evaluation and description optimization: parallelized headless trigger runner (`run_eval.py` using `ProcessPoolExecutor` + temporary command discovery against `claude -p`), stratified train/test holdout splitter (`split_eval_set` in `run_loop.py`) preventing description overfitting during iterative prompt refinement (`improve_description.py`), benchmark aggregator (`aggregate_benchmark.py`), and separated evaluator personas (`agents/grader.md`, `agents/comparator.md`, `agents/analyzer.md`).
- **Where to Look:** `skills/skill-creator/scripts/run_eval.py`, `skills/skill-creator/scripts/run_loop.py`, `skills/skill-creator/scripts/improve_description.py`, `skills/skill-creator/scripts/aggregate_benchmark.py`, `skills/skill-creator/agents/` (`grader.md`, `comparator.md`, `analyzer.md`), `skills/skill-creator/LICENSE.txt` (verified on `main`, pushed `2026-12-22T19:50:01Z`).
- **Target Module/Layer in Our Repo:** Closes the §5 gap ("No Live Agent/Skill Evals") by defining a stdlib Python trigger-eval harness and `evals.json` schema for all 47 skills in `agent-skills`, and enriches `agent-authoring/SKILL.md` with holdout-validated description tuning.
- **License / Clean-Room Note:** Repo root has no `LICENSE` file (`spdx_id=None`) and carries a demonstration-only disclaimer (blocking `ADOPT`); however, `skills/skill-creator/LICENSE.txt` (as well as `skills/docx/`, `skills/pdf/`, `skills/pptx/`) is explicitly `Apache-2.0`. Re-implement the stratified train/test trigger-eval pattern cleanly in pure-stdlib Python with zero external deps.

### 3. GStack (`garrytan/gstack`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Composable skill-frontmatter `PreToolUse` safety hooks: `careful` (destructive-command guard using `awk` tokenizers `mask-commit-message.awk` and `shell-words.awk` to suppress false positives inside git commit messages/search strings), `freeze` (directory-scoped `Edit`/`Write`/`NotebookEdit` boundary lock), and `guard` (composition of both). (2) Template-compiled `SKILL.md` freshness enforcement (`SKILL.md.tmpl` + `gen-skill-docs.ts --dry-run` failing CI on doc drift). (3) Periodic CI eval hygiene: JSONL per-trial flake ranking (`eval-flake-rank.ts`), diff comparison (`eval-compare.ts`), and quiet-window debounce readiness gating (`eval-readiness.ts`) before launching paid LLM evals.
- **Where to Look:** `careful/SKILL.md`, `careful/bin/` (`check-careful.sh`, `mask-commit-message.awk`, `shell-words.awk`), `freeze/SKILL.md`, `guard/SKILL.md`, `scripts/gen-skill-docs.ts`, `scripts/eval-flake-rank.ts`, `scripts/eval-compare.ts`, `scripts/eval-readiness.ts` (verified on `main`, pushed `2026-12-31T17:35:19Z`).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/` and `orchestrator-working-memory-budget/` (turning prose write-scope and destructive-command rules into concrete `PreToolUse` hook templates), `scripts/validate_skills.py` (`--dry-run` generated-doc freshness), and future CI eval workflows in `.github/workflows/`.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Re-implement patterns in pure-stdlib Python/Markdown (do not adopt Bun/TypeScript runtime or overlapping SDLC role skills).

### 4. addyosmani/agent-skills (`addyosmani/agent-skills`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Deterministic, $0 CI-safe Tier-2 skill-eval runner (`scripts/run-evals.js`): scores per-skill positive/negative trigger prompts (`evals/cases/<skill>.json`) against all catalog descriptions (positive must rank within `top_k=3`, negative must not rank `#1`) and runs pairwise cosine-similarity routing-collision detection across every skill description to prevent overlapping skills from drifting in. (2) HTTP ETag (`If-None-Match`) cross-session citation cache hook (`hooks/SDD-CACHE.md`, `hooks/sdd-cache-pre.sh`) that avoids redundant doc fetches without serving stale references.
- **Where to Look:** `evals/README.md`, `evals/skill-impact.md`, `scripts/run-evals.js`, `hooks/SDD-CACHE.md`, `hooks/sdd-cache-pre.sh`, `hooks/sdd-cache-post.sh` (verified on `main`, pushed `2026-12-30T03:30:23Z`).
- **Target Module/Layer in Our Repo:** `scripts/validate_skills.py` (add a pure-stdlib Python TF-IDF/cosine routing-collision check and deterministic trigger-ranking gate across our 47 skills—zero API cost in `.github/workflows/ci.yml`), and `codebase-recon` / `spec-driven-design` reference-fetching guidance.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Port the deterministic Tier-2 scoring and collision-detection logic cleanly into pure-stdlib Python (avoiding Node.js).

### 5. oh-my-openagent (`code-yeongyu/oh-my-openagent`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Licensed under the non-OSI Sustainable Use License 1.0 (`LICENSE.md`, GitHub `spdx_id=NOASSERTION`, disallowed for `ADOPT` per `.audit/repo-profile.md` §4), and its sprawling 60+ package Bun/TypeScript/Rust monorepo tightly coupled to OpenCode TUI duplicates our existing multi-agent orchestration (`orchestrator-working-memory-budget`, `factory-orchestrator`).

### 6. awesome-claude-code (`hesreallyhim/awesome-claude-code`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Curated community resource directory (`THE_RESOURCES_TABLE_NEW.csv` + `generate_readme.py`, `spdx_id=NOASSERTION`) containing no executable harness, hook protocol, static gate, or eval mechanism applicable to `.audit/repo-profile.md` §5.

### 7. wshobson/agents (`wshobson/agents`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Four Python-native governance/distribution mechanisms directly mirroring our stack: (1) `tools/check_plugin_safety.py` — deterministic static supply-chain security scanner for skills/plugins detecting hidden Unicode chars, encoded payloads, curl-pipe-sh execution, stealth prompt directives, and unreviewed hooks/MCP servers pinned by content-hash `REVIEWED` tuples; (2) `tools/adapters/capabilities.py` + `tools/generate.py` — frozen `Capability` dataclass matrix per harness (`codex`, `cursor`, `opencode`, `copilot`, `[redacted-ide]`, `pi`) driving graceful degradation and scoped `--clean`/`--prune` ownership; (3) `evals/static-score-snapshot.json` — content-hash-keyed static score regression snapshot that catches silent scorer changes without breaking normal skill edits; (4) `scorecards/result.schema.json` — strict JSON Schema for cross-harness run scorecards (`workflow`, `harness`, `model`, `case_visibility`, `passed`, `failed_checks`, `tokens_in/out`, `cost_usd`).
- **Where to Look:** `tools/check_plugin_safety.py`, `tools/adapters/capabilities.py`, `tools/generate.py`, `evals/README.md`, `evals/static-score-snapshot.json`, `scorecards/README.md`, `scorecards/result.schema.json`, `tools/verified/` (`models.py`, `runner.py`, `harnesses.py`) (verified on `main`, pushed `2026-12-28T01:06:30Z`).
- **Target Module/Layer in Our Repo:** `scripts/validate_skills.py` (add Unicode/encoded-payload/stealth-instruction/content-hash-pinned hook safety checks alongside existing leak rules), `scripts/generate_plugins.py` & `scripts/sync_ide_skills.py` (adopt typed per-harness `Capability` matrix and explicit target ownership), and `tests/` (content-hash-keyed static gate snapshot regression tests + JSON scorecard schema).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Absorb patterns into our zero-dep pure-stdlib Python scripts (do not adopt the competing marketplace or `plugins/plugin-eval`'s external `uv` dependencies).

### 8. planning-with-files (`OthmanAdi/planning-with-files`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Multi-harness hook packaging & contract testing: Claude Code `hooks/hooks.json` (`SessionStart` matching `startup|resume|clear|compact`, `UserPromptSubmit`, `Stop`), Codex `hooks/codex-hooks.json` (with `commandWindows` PowerShell fallback generated by `scripts/build-codex-hooks.py`), recursion-safe `Stop` completion gate (`scripts/gate-stop.sh` honoring `stop_hook_active` and `PLANNING_DISABLED=1` CI opt-out), and dedicated per-IDE hook schema & containment unit tests (`tests/test_claude_plugin_operations.py`, `test_codex_hooks.py`, `test_cursor_hook_schema.py`, `test_copilot_hook_schema.py`, `test_containment.py`). (2) Privacy-safe cross-compaction session recovery (`scripts/session-catchup.py` defaulting to `--no-history` for automatic callers). (3) Pure-stdlib fail-closed offline sandbox (`secure-planning/offline_sandbox.py` wrapping rootless `bwrap` + `libseccomp` with zero host-execution fallback).
- **Where to Look:** `hooks/hooks.json`, `hooks/codex-hooks.json`, `scripts/build-codex-hooks.py`, `scripts/gate-stop.sh`, `scripts/session-catchup.py`, `secure-planning/offline_sandbox.py`, `secure-planning/README.md`, `tests/test_codex_hooks.py`, `tests/test_cursor_hook_schema.py`, `tests/test_copilot_hook_schema.py` (verified on `master`, pushed `2026-12-31T16:34:37Z`).
- **Target Module/Layer in Our Repo:** `scripts/generate_plugins.py` and `plugins/` (shipping tested multi-IDE `hooks.json` / `codex-hooks.json` with `Stop`-recursion & CI opt-out guards), `durable-agent-execution/` & `mosan-core/` (compaction-recovery patterns), `agentic-security-boundaries/` (fail-closed `bwrap`+`seccomp` sandbox reference), and `tests/` (cross-IDE hook schema contract tests).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Directly aligned with our pure-stdlib Python ethos; re-implement hook schemas, `Stop` guard invariants, and sandbox patterns cleanly inside our existing scripts/skills.

### 9. SWE-agent (`SWE-agent/SWE-agent`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Full SWE-bench execution runtime (Docker/SWE-ReX containers, LiteLLM, trajectory runners) outside our non-runtime static skill catalog scope (`.audit/repo-profile.md` §1, §5), and its legacy bash-window editor (`tools/windowed_edit_linting`) and submit-review wrapper (`tools/review_on_submit_m`) are superseded by native IDE/CLI edit tools and our existing `coding-agent-harness-engineering` and `qa-station` skills.

### 10. get-shit-done (`open-gsd/gsd-core`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Battle-tested defensive hook patterns that enforce invariants at the tooling layer rather than prose: (1) `hooks/gsd-context-monitor.js` — `PostToolUse`/`AfterTool` hook reading a statusline bridge JSON file (`claude-ctx-{session_id}.json`) and injecting `additionalContext` threshold warnings so the *agent* (not just the human UI) observes context pressure; (2) `hooks/gsd-agent-isolation-guard.js` & `hooks/gsd-worktree-path-guard.js` — hard-blocking (`exit 2`) `PreToolUse` hooks enforcing worktree dispatch isolation and preventing accidental writes to the primary checkout; (3) `hooks/gsd-read-injection-scanner.js` & `hooks/gsd-secret-read-guard.js` — `PostToolUse` prompt-injection scanner on `Read`/`WebFetch`/`WebSearch` with LOW/HIGH severity tiers and explicit false-positive exclusions; (4) `hooks/managed-hooks-registry.cjs` — authoritative manifest of shipped hooks enabling orphan/staleness cleanup across upgrades.
- **Where to Look:** `hooks/hooks.json`, `hooks/gsd-context-monitor.js`, `hooks/gsd-agent-isolation-guard.js`, `hooks/gsd-worktree-path-guard.js`, `hooks/gsd-read-injection-scanner.js`, `hooks/gsd-secret-read-guard.js`, `hooks/managed-hooks-registry.cjs` (verified on `next`, pushed `2026-12-31T21:04:26Z`).
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering/` & `orchestrator-working-memory-budget/` (runtime context-monitor bridge + hard-blocking worktree/write-scope hooks), `agentic-security-boundaries/` (ingested-content prompt-injection `PostToolUse` guard), and `scripts/sync_ide_skills.py` / `scripts/generate_plugins.py` (managed-hook registry for safe upgrade/orphan pruning).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Port the hook designs cleanly into stdlib Python/POSIX hook templates without adopting GSD's Node.js runtime or overlapping SDD workflow prompts.

### 11. Claude Agent SDK (`anthropics/claude-agent-sdk-python`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Vendor-locked Anthropic Python SDK (`anyio`, bundled Claude Code CLI binary) for building standalone Claude-hosted agents; conflicts with `.audit/repo-profile.md` §1–2 (portable multi-harness catalog, pure stdlib Python, not an agent execution runtime).

### 12. agents-cli (`google/agents-cli`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Vendor-specific CLI, visual Agent Command Center UI, and 7 skills (`google-agents-cli-*`) tightly coupled to Google Cloud / Gemini / ADK agent scaffolding and deployment (Apache-2.0, verified), adding no portable engineering or static-gate capability beyond our 47 skills (`.audit/repo-profile.md` §5).

### 13. Ouroboros (Q00) (`Q00/ouroboros`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Holdout acceptance-evidence separation & strict acceptance authority (`src/ouroboros/evaluation/pipeline.py`, `executed_evidence.py`, `mechanical.py`): omits verification commands and expected outputs from the worker's contract and enforces that *only* executed Stage 1 mechanical evidence can grant approval—Stage 2 semantic and Stage 3 multi-model consensus judges are strictly advisory (may withhold, never approve). (2) Deterministic `Executor != Reviewer` vendor-independence policy (`src/ouroboros/evaluation/reviewer_independence.py`): pure, I/O-free jury filter that drops reviewer models sharing the executor's vendor while preserving minimum viable jury size. (3) Fail-open cross-harness `hooks/hooks.json` invocation resolving `${PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-}}` and gracefully degrading if Python or root is absent.
- **Where to Look:** `src/ouroboros/evaluation/pipeline.py`, `src/ouroboros/evaluation/reviewer_independence.py`, `src/ouroboros/evaluation/executed_evidence.py`, `src/ouroboros/events/lineage.py`, `hooks/hooks.json` (verified on `main`, pushed `2026-12-31T21:09:20Z`).
- **Target Module/Layer in Our Repo:** `release-evidence-gate/` and `qa-station/` (codifying mechanical-only approval authority and holdout verify separation), `adversarial-diff-review/` & `adversarial-artifact-review/` (adding `executor != reviewer` vendor-independence rules), and `plugins/` hook wrappers.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Do not `ADOPT` as an MCP/Agent OS dependency because it brings heavy non-stdlib deps (`aiosqlite`, `pydantic`, `anyio`, `click`, `jsonschema`, `pyyaml`) and 23 competing workflow skills; absorb its pure evaluation policies into our Markdown skills and stdlib gates.

### 14. skillhub (`iflytek/skillhub`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Heavy enterprise Java/Maven/Spring/Docker/Kubernetes self-hosted skill registry with RBAC, React web UI, and Go sync (`Apache-2.0`, verified), whose `scanner/` simply wraps `cisco-ai-skill-scanner` in Docker—wrong ecosystem and unnecessary enterprise server stack for our git-native Markdown/Python catalog (`.audit/repo-profile.md` §1–2, §5).

### 15. Meta-Harness (`stanford-iris-lab/meta-harness`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Minimal, filesystem-backed outer-loop harness search architecture (`propose -> validate -> evaluate -> log -> update_frontier`) from arXiv:2603.28052: stores candidate Python modules (`candidates/`), per-iteration prompts/logs/eval results/full execution traces (`iterations/iter_NNN/{eval_result.json,traces.jsonl}`), a sorted Pareto/score frontier (`frontier_val.json`), append-only delta summaries (`evolution_summary.jsonl`), and an in-flight crash marker (`pending_eval.json`), driven by a thin CLI proposer adapter (`template/proposer.py`) supporting `claude`, `codex`, custom commands, and an offline `mock` backend with full child process-group timeout cleanup—strictly isolating final held-out test sets outside the workspace.
- **Where to Look:** `template/meta_harness.py`, `template/proposer.py`, `template/evaluate.py`, `README.md` (verified on `main`, pushed `2026-12-26T06:53:04Z`).
- **Target Module/Layer in Our Repo:** Closes `.audit/repo-profile.md` §5 ("No Live Agent/Skill Evals") as a pure-stdlib-compatible blueprint for an automated skill/prompt/gate regression-and-optimization runner, and enriches `coding-agent-harness-engineering/` and `factory-postmortem-audit/` with trace-driven harness iteration.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Academic reference template (not a production package to `ADOPT`); absorb its filesystem layout, process-group timeout cleanup, and out-of-workspace holdout isolation into our eval tooling.

### 16. AI-Driven Dev (`ai-driven-dev/framework`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three pragmatic multi-host harness verification patterns: (1) Cross-host live discovery audit (`scripts/check-hosts.cjs`) querying each installed coding agent (Claude Code, Cursor, Copilot, Codex, OpenCode, etc.) or its load files to prove the checkout's plugins/skills are actually discovered rather than silently ignored; (2) Tree-hashed, TOCTOU-safe gate witness caching (`scripts/gate-witness.js`) hashing git index + unstaged tracked diffs + untracked non-ignored files before running a gate and saving a pass witness only if the tree stayed identical during execution; (3) Live hook-payload fixture drift detection (`scripts/refresh-hook-fixtures.cjs`) plus a clean `SessionStart` → `PostToolUse` (mark written artifacts) → `Stop` (check artifacts) hook triad (`plugins/aidd-dev/hooks/hooks.json`).
- **Where to Look:** `scripts/check-hosts.cjs`, `scripts/gate-witness.js`, `scripts/refresh-hook-fixtures.cjs`, `plugins/aidd-dev/hooks/hooks.json`, `docs/COMPATIBILITY.md` (verified on `main`, pushed `2026-12-31T19:27:58Z`).
- **Target Module/Layer in Our Repo:** `scripts/validate_skills.py` & `scripts/generate_plugins.py` (host-discovery parity verification and hook-payload fixture contract checks), plus our 27 static CLI gates / future `hooks.json` (TOCTOU-safe tree-hashed witness caching and `PostToolUse`-mark / `Stop`-check wiring).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Port mechanisms into pure-stdlib Python without adopting AIDD's pnpm/TypeScript toolchain or overlapping 9-plugin SDLC suite.

### 17. RepoMaster (`QuantaAlpha/RepoMaster`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Unlicensed (`spdx_id=None`, no `LICENSE` file; disallowed for `ADOPT` per `.audit/repo-profile.md` §4), stale since `2025-11-05`, and built as a Streamlit/Docker/NetworkX academic research agent whose call-graph ranking adds no uniquely actionable pattern beyond our existing `codebase-recon` skill.

### 18. AutoHarness (`aiming-lab/AutoHarness`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** (1) Declarative YAML governance constitution (`examples/constitution.yaml`) driving a tagged, idempotent Claude Code / Cursor hook installer (`autoharness/integrations/claude_code.py` with `install`/`uninstall`/`status` using `_HOOK_TAG` ownership markers so user hooks are never clobbered); (2) Structured regex tool-call risk taxonomy (`autoharness/rules/builtin.py` classifying `bash`, `file_write`, `file_read`, and `secrets_in_content` across `critical/high/medium/low`); (3) Fail-closed external policy-engine delegation adapter (`autoharness/integrations/policy_engines.py` for OPA/Cedar defaulting to `"deny"` on timeout or connection error).
- **Where to Look:** `examples/constitution.yaml`, `autoharness/integrations/claude_code.py`, `autoharness/integrations/policy_engines.py`, `autoharness/rules/builtin.py` (verified on `main`, pushed `2026-04-02T20:47:19Z`).
- **Target Module/Layer in Our Repo:** `scripts/sync_ide_skills.py` / future hook installer (tagged idempotent `hooks.json` install/uninstall/status preserving user hooks) and `agentic-security-boundaries/` + `coding-agent-harness-engineering/` (declarative tool-risk taxonomy and fail-closed OPA/Cedar delegation patterns).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`). Rejected for `ADOPT` because it is `v0.1.1` Alpha, stale since April 2026, requires `pydantic`/`pyyaml`/`click`/`rich`, and targets LLM SDK client wrapping rather than static skill catalogs; absorb the tagged hook-installer and fail-closed policy patterns into stdlib Python/Markdown.

### 19. LoopTroop (`looptroop-ai/LoopTroop`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Full TypeScript/React/Vite web application and Node/SSE daemon built exclusively over OpenCode (`MIT`, verified); bloated UI/server suite whose council-plan, retry-loop, and worktree concepts are already covered by `factory-orchestrator`, `spin-watchdog`, `orchestrator-working-memory-budget`, and `adversarial-*` (`.audit/repo-profile.md` §3, §5).

### 20. pmstack (`RyanAlberts/pmstack`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Zero-dependency trace-evaluation and LLM-judge calibration engine: (1) Statistical judge calibration (`docs/studio/lib/metrics.mjs`) computing TPR/TNR agreement against human labels and bootstrap-corrected true failure rates with 95% confidence intervals (resampling both labeled and small unlabeled verdict sets); (2) Immutable human-label hash & locked final-test split (`docs/studio/lib/labels.mjs`: `labelsHash`, `assignSplits`) preventing silent eval contamination; (3) Deterministic code checks for agent tool calls (`docs/studio/lib/toolcalls.mjs`: tool policy, intent-map relevance, output grounding, and `successAfterError`), plus a structured 6-area eval audit rubric (`skills/pmstack-evals-checkup/SKILL.md`).
- **Where to Look:** `docs/studio/lib/metrics.mjs`, `docs/studio/lib/checks.mjs`, `docs/studio/lib/labels.mjs`, `docs/studio/lib/toolcalls.mjs`, `skills/pmstack-evals-checkup/SKILL.md`, `bin/pmstack.mjs` (verified on `main`, pushed `2026-09-25T00:52:48Z`).
- **Target Module/Layer in Our Repo:** Closes `.audit/repo-profile.md` §5 ("No Live Agent/Skill Evals") by giving our future pure-stdlib Python eval runner statistically rigorous judge calibration and deterministic tool-call grounding checks, and strengthens `release-evidence-gate/` and `factory-postmortem-audit/` with judge-vs-human calibration checks.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`LICENSE`; notes calibration math adapted from MIT-licensed `judgy` and `hamelsmu/evals-skills`). Not `ADOPT` because it is a 13-star Node 20 PM tool outside our Python-only CI; port the pure statistical and tool-check algorithms into pure-stdlib Python.
