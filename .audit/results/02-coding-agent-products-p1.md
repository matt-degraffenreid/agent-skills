# Audit Results: `02-coding-agent-products-p1`

- **Batch Name:** `02-coding-agent-products-p1`
- **Category:** `coding-agent-products` — Coding agent products (IDEs, CLIs, full suites) (Part 1 of 2)
- **Total Projects Evaluated:** `16`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 10 | REJECT: 6`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| **DeepSeek Harness** | `deepseek-ai/deepseek-harness` | `coding-agent-products` | `ABSORB` | `High` | Unaudited dev-preview TS plugin runtime cannot be adopted, but its `SpillLocator` output-spill seam and honest `full`/`partial` sandbox enforcement contract sharpen our context-budget and security specs. |
| **opencode** | `anomalyco/opencode` | `coding-agent-products` | `ABSORB` | `Medium` | Multi-language Rust/TS agent product is outside our stack, but its V2 durable inbox-first prompt admission (`steer` vs `queue` around compaction barriers) strengthens our durable-execution and orchestrator invariants. |
| **Codex** | `openai/codex` | `coding-agent-products` | `ABSORB` | `High` | Full Rust/Bazel CLI monorepo is not a dependency fit, but its load-time self-tested Starlark `prefix_rule` (`match`/`not_match` + `host_executable` pinning) and 14-event typed hook JSON schemas directly close our hook and policy gaps. |
| **pi** | `earendil-works/pi` | `coding-agent-products` | `ABSORB` | `High` | TS CLI/TUI runtime is already an IDE mirror target (`.pi/skills`), and its append-only tree JSONL session format (`id`/`parentId`) with boundary `CompactionEntry`/`BranchSummaryEntry` directly informs our memory/compaction design. |
| **Gemini CLI** | `google-gemini/gemini-cli` | `coding-agent-products` | `ABSORB` | `High` | Enterprise Code Assist TS CLI (already targeted via `gemini-extension.json`) cannot be adopted, but its trajectory-asserting Behavioral EDK (`eval:inventory`/`eval:validate`, `skill_extraction.eval.ts`) and stdin/stdout exit-code `0`/`2` hook contract close our eval and hook gaps. |
| **OpenHands** | `OpenHands/OpenHands` | `coding-agent-products` | `REJECT` | `High` | Live repo pivoted into "Agent Canvas," a heavy TypeScript/Electron/React/Docker/Helm control-center UI suite wrapping external CLIs with no transferable stdlib/skill-catalog pattern beyond cleaner peers. |
| **Cline** | `cline/cline` | `coding-agent-products` | `REJECT` | `High` | IDE/desktop/CLI product whose Plan-and-Act loop, `.clinerules`, and partially disabled Layer-2 smoke-test pyramid duplicate our existing SDD/TDD skills and trail Gemini CLI and Codewhale on evals. |
| **Open Interpreter** | `openinterpreter/openinterpreter` | `coding-agent-products` | `REJECT` | `High` | Live repo is a downstream Rust fork of Codex (`codex-rs/`, `FORK_DELTA.md`) retuned for low-cost/open models (e.g., Kimi K3), adding no distinct harness mechanism beyond upstream Codex. |
| **goose** | `aaif-goose/goose` | `coding-agent-products` | `ABSORB` | `Medium` | Rust/Electron agent suite is incompatible as a dependency, but its two-stage heuristic-plus-LLM `release_risk_check` recipe and normalized unrolled-`compute` Harbor benchmark reporting directly upgrade our release-gate and postmortem skills. |
| **oh-my-pi** | `can1357/oh-my-pi` | `coding-agent-products` | `ABSORB` | `High` | Polyglot TS/Bun/Rust terminal IDE-agent is too heavy to adopt, but its Time-Traveling Stream Rules (TTSR) JIT rule injection, isolated read-only `WATCHDOG.yml` advisor model, and compaction-backed `/handoff` directly strengthen our watchdog and harness skills. |
| **Codewhale** | `codewhale-hq/Codewhale` | `coding-agent-products` | `ABSORB` | `High` | Full Rust TUI/Web/Desktop product is outside our stack, but its paired-run holdout `SKILL_EVALUATION.md` protocol, monotonic 9-layer `AUTHORIZATION_ORDER.md` + Auto-Review floor, and honest `RECEIPTS.md` audit format are the batch's best direct fits for our §5 gaps. |
| **qwen-code** | `QwenLM/qwen-code` | `coding-agent-products` | `REJECT` | `High` | Downstream TS fork of Gemini CLI bloated into a multi-surface terminal/desktop/Chrome-extension/mobile/chat suite duplicating Gemini CLI's harness without a cleaner portable mechanism. |
| **crush** | `charmbracelet/crush` | `coding-agent-products` | `REJECT` | `High` | Restricted non-OSI `FSL-1.1-MIT` license (`LICENSE.md`; GitHub `NOASSERTION`) bars `ADOPT` per `repo-profile.md` §4, and its Go/Bubble Tea TUI fork of OpenCode adds no unique transferable pattern over permissive peers. |
| **vibe-kanban** | `BloopAI/vibe-kanban` | `coding-agent-products` | `REJECT` | `High` | Repo README explicitly announces "Vibe Kanban is sunsetting," and its browser Kanban UI wrapper over external CLIs offers no reusable runtime, gate, or harness mechanism for `agent-skills`. |
| **Symphony** | `openai/symphony` | `coding-agent-products` | `ABSORB` | `High` | Experimental Elixir preview explicitly recommends implementing its language-agnostic `SPEC.md`, whose `WORKFLOW.md` front-matter contract, workspace safety hooks, active-run reconciliation state machine, and conformance matrix directly formalize our autonomous SDLC skills. |
| **Grok Build** | `xai-org/grok-build` | `coding-agent-products` | `ABSORB` | `Medium` | Monorepo-synced Rust CLI/TUI (already targeted via `.grok-plugin/marketplace.json`) cannot be adopted, but its cross-vendor hook discovery (`.grok`/`.claude`/`.cursor`) gated by unified `trusted_folders.toml`, plugin install-vs-trust split, and `PostToolUse` output redaction directly inform our plugin bundles. |

---

## Detailed Per-Project Evaluations

### 1. DeepSeek Harness (`deepseek-ai/deepseek-harness`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two cleanly specified, runtime-agnostic capability seams worth extracting into our harness and context-budget rubrics (while rejecting adoption because it is an experimental TypeScript/Cordis plugin runtime explicitly flagged in `README.md` and `SAFETY.md` as unaudited developer preview with breaking changes):
  1. **Verbatim Spill-Storage Seam (`SaveTextSpill` / `SpillLocator`):** Decouples caller preview/truncation policy from persistence; large tool outputs or session references are saved verbatim once and replaced in model context with an opaque locator, retrieval hint, and exact byte count, with forked child sessions inheriting parent locators without copying or re-owning artifacts.
  2. **Honest Sandbox Enforcement Completeness (`full` vs `partial`):** Separates policy intent (`SandboxMode`: `read-only` | `workspace-write` | `danger-full-access`) from host-reported enforcement completeness (`full` vs `partial`, e.g., older Linux Landlock ABIs or Windows ACL gaps) so callers requiring strict isolation fail closed instead of assuming containment.
- **Where to Look:**
  - `docs/architecture.md` (Cordis `ctx` package/seam split across `core/session`, `core/tools`, `core/scope`)
  - `docs/subsystems/spill.md` and `packages/spill/spill/src/types.ts` (`SaveTextSpill`, `SpillOwner`, `SpillLocator` fork inheritance)
  - `docs/subsystems/sandbox.md` and `packages/sandbox/sandbox/src/index.ts` (`SandboxMode`, `ConfinedSandboxMode`, `full` vs `partial` enforcement reporting)
  - `docs/subsystems/scope.md` (`ScopeKey`, `Scoped<T>` per-agent visibility & quiescent disposal)
  - `SAFETY.md` (explicit unaudited experimental status)
- **Target Module/Layer in Our Repo:**
  - `orchestrator-working-memory-budget/references/orchestrator-tax-and-context-budgets.md` (add verbatim spill-handle contract for oversized tool outputs & forked worker handoffs)
  - `agentic-security-boundaries/references/agentic-security-and-threat-models.md` and `coding-agent-harness-engineering/references/harness-taxonomy-and-examples.md` (require explicit `full` vs `partial` sandbox enforcement reporting instead of binary sandbox claims)
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/deepseek-ai/deepseek-harness` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2026-12-29T13:05:22Z`, `language: TypeScript`). Permissive license; absorb only architectural contracts into our portable Markdown guidelines and pure-stdlib Python gates.

---

### 2. opencode (`anomalyco/opencode`)

- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Durable Inbox-First Prompt Admission & `steer` vs `queue` Control Barriers.** Rather than mutating an active loop directly when new user inputs or control commands arrive, `Session.prompt(...)` durably appends a `session.inbox.enqueued` fact before advisory execution begins, enforces idempotent `(sessionID, inboxItemID, type)` admission (rejecting cross-session/cross-type ID reuse while ignoring duplicate retries), and governs delivery via two explicit modes: `steer` (deliver in enqueue order at the next Safe Step Boundary, halting before compaction/move control barriers) vs `queue` (hold until idle boundaries, then drain one item followed by newly arrived steers). Manual compaction and session moves enter the exact same inbox as barrier items so concurrent steers never race across a compaction boundary.
- **Where to Look:**
  - `specs/v2/session.md` ("Prompt Admission Precedes Execution", `session.inbox.enqueued` / `session.inbox.delivered`, `steer` vs `queue` delivery boundaries)
  - `specs/v2/README.md` (concern-authority split across `packages/protocol`, `packages/schema`, `packages/core`)
  - `packages/plugin/src/permission.ts` (`AssertInput` typed permission-request schema)
  - `packages/simulation/src/manifest.ts` (loopback WebSocket simulation harness manifest validation)
- **Target Module/Layer in Our Repo:**
  - `durable-agent-execution/references/wal-replay-and-idempotency.md` and `durable-agent-execution/scripts/check_durable_workflow.py` (inbox-first idempotent admission and control-barrier ordering around compaction)
  - `factory-orchestrator/references/orchestrator-invariants.md` (explicit `steer` vs `queue` semantics for mid-run human/QA interventions without corrupting compaction boundaries)
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/anomalyco/opencode` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2026-12-31T21:06:26Z`, `language: Rust` with TypeScript/Effect packages). Permissive license; absorb semantic invariants into Markdown specs and pure-stdlib Python gates.

---

### 3. Codex (`openai/codex`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete, deterministic mechanisms that directly close `repo-profile.md` §5 gaps ("No Host Hooks" and "No Execution Runtime / Sandbox Policy"):
  1. **Load-Time Self-Testing Declarative Execution Policy (`codex-execpolicy`):** Expresses shell-command rules as `prefix_rule(pattern=[...], decision="allow"|"prompt"|"forbidden", justification=..., match=[...], not_match=[...])` paired with `host_executable(name=..., paths=[...])`. Every rule embeds inline `match`/`not_match` examples validated at policy load time via `shlex` tokenization (preventing silent rule regressions), pins allowed absolute paths before falling back from `/usr/bin/git` to basename `git` (blocking `PATH`-shadow bypasses), and surfaces corrective alternatives in `justification` when forbidding commands.
  2. **Schema-Generated 14-Event Lifecycle Hook Contract:** Enumerates explicit hook events (`PreModelRequest`, `PostModelRequest`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PreCompact`, `PostCompact`, `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `SubagentStart`, `SubagentStop`, `Stop`, `Interrupt`) with dedicated generated input/output JSON Schemas and an `output_spill` handler.
- **Where to Look:**
  - `codex-rs/execpolicy/README.md` and `codex-rs/execpolicy/src/` (`prefix_rule`, `host_executable`, load-time `match`/`not_match` validation)
  - `codex-rs/hooks/src/lib.rs` (`HOOK_EVENT_NAMES`, `PluginHookDeclaration`, `validate_environment_hooks`, `output_spill`)
  - `codex-rs/hooks/schema/generated/` (`pre-tool-use.command.{input,output}.schema.json`, `post-tool-use.*`, `pre-compact.*`, `permission-request.*`, `subagent-start.*`, etc.)
  - `codex-rs/linux-sandbox/README.md` (Linux sandbox + private DNS stub `198.18.0.0/15` architecture)
- **Target Module/Layer in Our Repo:**
  - `agentic-security-boundaries/SKILL.md` and `agentic-security-boundaries/scripts/check_agent_security.py` (adopt self-tested prefix-rule + `host_executable` policy design and validation checks)
  - `coding-agent-harness-engineering/scripts/audit_harness.py` and `scripts/generate_plugins.py` (align future plugin `hooks.json` specs with typed PreToolUse/PostToolUse/PreCompact input/output schemas)
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/openai/codex` `spdx_id: "Apache-2.0"`, `archived: false`, `pushed_at: 2026-12-28T18:09:12Z`, `language: Rust`). Fully compatible with our Apache-2.0 repo; implement policy/schema validators cleanly in pure-stdlib Python without adding Rust/Bazel build dependencies.

---

### 4. pi (`earendil-works/pi`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Tree-Structured Append-Only JSONL Sessions with First-Class Compaction & Branch-Summary Entries.** Instead of mutating flat chat logs or duplicating files on retry/branching, Pi stores sessions as versioned append-only JSONL where every entry carries `id` and `parentId` to form an in-place DAG/tree. Context management uses two first-class persisted entry types:
  - `CompactionEntry` (`firstKeptEntryId`, `tokensBefore`, iterative structured summary): triggered when `contextTokens > contextWindow - reserveTokens` (default `16384`), checked at canonical post-tool turn boundaries (`prepareNextTurn`) before the next assistant response, walking backwards to preserve `keepRecentTokens` (default `20k`), with one compact-and-retry recovery path on provider overflow or early `stopReason: "length"`, and explicitly disabling prompt-cache writes on one-off summarization calls so compaction never pollutes cache budgets.
  - `BranchSummaryEntry` (`fromId`, cumulative file-operation tracking): preserves edited/read file state when navigating or switching branches without replaying abandoned branches.
- **Where to Look:**
  - `packages/coding-agent/docs/session-format.md` (v1→v3 auto-migrated JSONL schema, `id`/`parentId` tree linking, `SessionEntryBase`)
  - `packages/coding-agent/docs/compaction.md` (threshold formula, backward cut-point selection, `CompactionEntry` & `BranchSummaryEntry`, prompt-cache-write suppression, overflow recovery)
  - `packages/coding-agent/src/core/session-manager.ts` and `packages/coding-agent/src/core/compaction/compaction.ts`
- **Target Module/Layer in Our Repo:**
  - `orchestrator-working-memory-budget/references/orchestrator-tax-and-context-budgets.md` (formalize `reserveTokens`/`keepRecentTokens` boundary compaction and cache-write suppression rules)
  - `durable-agent-execution/references/wal-replay-and-idempotency.md` and `mosan-core/SKILL.md` (tree-structured append-only JSONL WAL with `firstKeptEntryId` compaction checkpoints and branch summaries)
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/earendil-works/pi` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2026-12-31T15:20:31Z`, `language: TypeScript`; catalog listed `unknown` and `Rust` inaccurately). Permissive license; absorb format and compaction algorithms into Markdown specs and pure-stdlib Python utilities.

---

### 5. Gemini CLI (`google-gemini/gemini-cli`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two immediately actionable mechanisms addressing our two sharpest `repo-profile.md` §5 gaps ("No Live Agent/Skill Evals" and "No Host Hooks"), while rejecting `ADOPT` because the CLI itself is a TypeScript Enterprise Code Assist client (its own `README.md` explicitly warns it is not optimized for Gemini 4+ or model benchmarking):
  1. **Behavioral Eval Development Kit (EDK):** Tests *agent tool-call trajectories and safety invariants* (e.g., `skill_extraction.eval.ts`, `prompt_injection_mcp.eval.ts`, `shell_command_safety.eval.ts`, `tool_output_masking.eval.ts`, `validation_fidelity.eval.ts`) rather than brittle prose diffs, backed by statistical aggregation (`statistics-helper.ts`), LLM-judge helpers (`llm-judge.ts`), and two static CI linters—`eval:inventory --json` (indexes all eval suites) and `eval:validate` (enforces structural eval guidelines).
  2. **Deterministic Stdin/Stdout Hook Protocol:** Defines a strict subprocess hook contract (`stdin` JSON with `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `timestamp`; `stdout` JSON-only decision with mandatory silence discipline; exit code `0` = parse JSON, `2` = deterministic System Block with `stderr` rejection reason, other = non-fatal warning) plus regex `matcher` and `sequential: true|false` execution controls—which maps 1:1 onto wrapping our existing 27 pure-stdlib Python gate scripts as zero-dependency host hooks.
- **Where to Look:**
  - `docs/behavioral-evals.md` (`eval:inventory`, `eval:validate`, behavioral assertion philosophy)
  - `evals/skill_extraction.eval.ts`, `evals/prompt_injection_mcp.eval.ts`, `evals/shell_command_safety.eval.ts`, `evals/llm-judge.ts`, `evals/statistics-helper.ts`
  - `docs/hooks/reference.md` and `docs/hooks/writing-hooks.md` (stdin/stdout JSON contract, exit code `0`/`2` semantics, `matcher` & `sequential` schema)
  - `docs/extensions/reference.md` (extension packaging parity with our `gemini-extension.json`)
- **Target Module/Layer in Our Repo:**
  - `scripts/build_gemini_extension.py` and `scripts/generate_plugins.py` (emit optional `hooks` configs wrapping our stdlib Python gates using the exit-code `0`/`2` stdin/stdout JSON contract)
  - `scripts/validate_skills.py` and `tests/` (add `eval:inventory`/`eval:validate`-style structural checks and behavioral trajectory evals for skill triggering and safety enforcement)
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/google-gemini/gemini-cli` `spdx_id: "Apache-2.0"`, `archived: false`, `pushed_at: 2026-12-31T11:26:22Z`, `language: TypeScript`). Fully compatible with our Apache-2.0 repo; re-implement patterns cleanly in pure-stdlib Python.

---

### 6. OpenHands (`OpenHands/OpenHands`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Live repository (`MIT` in root `LICENSE`, `pushed_at: 2026-12-31T20:20:54Z`, `language: TypeScript`) has pivoted from the older Python SWE agent into "Agent Canvas," a heavy Electron/React/Vite/Tailwind/Docker/Helm self-hosted web control center for wrapping external coding CLIs—a bloated UI control-plane suite incompatible with `repo-profile.md` §2/§5 and offering no transferable stdlib or skill-catalog mechanism beyond cleaner peers in this batch.

---

### 7. Cline (`cline/cline`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** TypeScript IDE/desktop/CLI coding-agent suite (`Apache-2.0`, `pushed_at: 2026-12-30T21:24:23Z`) whose Plan-and-Act workflow, `.clinerules`, and 3-layer eval pyramid (`evals/ARCHITECTURE.md`, where Layer-2 smoke tests and auto-regression CI are currently partially disabled during SDK migration) duplicate our existing `spec-driven-design`/`adversarial-spec-to-tdd` skills and are strictly superseded by Gemini CLI's behavioral EDK and Codewhale's skill-eval protocol.

---

### 8. Open Interpreter (`openinterpreter/openinterpreter`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Live repo (`Apache-2.0`, `pushed_at: 2026-12-28T07:35:01Z`, `language: Rust`) is a downstream fork of Codex (`codex-cli/`, `codex-rs/`, `FORK_DELTA.md`) retuned for low-cost/open-weight models (e.g., Kimi K3), introducing no unique harness, gate, or skill mechanism beyond upstream Codex already evaluated in this batch.

---

### 9. goose (`aaif-goose/goose`)

- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two pragmatic engineering-operations mechanisms that complement our release-gate and postmortem skills without adopting Goose's Rust/Electron (`oi-kit` + `goose`) stack:
  1. **Two-Stage Heuristic-Plus-LLM Release Risk Check Recipe (`release_risk_check`):** Runs a fast deterministic Python script (`release_risk_report.py`) to classify PRs into `HIGH`/`MEDIUM`/`LOW` based on blast-radius paths and LOC, then feeds *only* `MEDIUM`/`HIGH` PRs into an LLM review prompt anchored by an explicit criticality-ordered architecture risk map (CRITICAL: permissions, tool execution, prompt-injection inspection, session DB, auth; HIGH: agent loop, providers, extension loader; MEDIUM: CLI/UI).
  2. **Normalized Cross-Harness Benchmark Telemetry (`evals/harbor`):** Evaluates harnesses and execution modes (e.g., stock tools vs codemode) on a shared task suite while reporting unrolled `compute` hours (sum of per-trial durations, invariant to host parallelism), input/output tokens, total `turns`, dollar `cost`, and 4-way `pass/fail/err/tout` breakdowns.
- **Where to Look:**
  - `workflow_recipes/release_risk_check/recipe.yaml` and `workflow_recipes/release_risk_check/release_risk_report.py` (deterministic risk pre-scoring + criticality-tiered LLM review prompt)
  - `evals/harbor/README.md`, `evals/harbor/runner.py`, and `evals/harbor/reporter.py` (unrolled-`compute` + `pass/fail/err/tout` cross-harness comparison metrics)
  - `crates/oi-kit-context-management/src/` (`structured.rs`, `summarize.rs` — secondary reference for modular context management)
- **Target Module/Layer in Our Repo:**
  - `release-evidence-gate/references/four-pillar-audit-checklist.md` (add deterministic path-blast-radius pre-triage before adversarial LLM diff audit)
  - `factory-postmortem-audit/SKILL.md` (standardize unrolled-`compute`, `turns`, and 4-way `pass/fail/err/tout` telemetry metrics)
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/aaif-goose/goose` `spdx_id: "Apache-2.0"`, `archived: false`, `pushed_at: 2026-12-31T20:32:56Z`, `language: Rust`). Fully compatible with our Apache-2.0 repo; adopt concepts into Markdown rubrics and pure-stdlib Python scripts.

---

### 10. oh-my-pi (`can1357/oh-my-pi`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three unusually sharp runtime-steering and reliability patterns directly closing gaps in our watchdog, harness, and context-budget skills:
  1. **Time-Traveling Stream Rules (TTSR) & Canonical Rule Bucketing:** Normalizes multi-format project/plugin rules into a single canonical `Rule` shape (`globs`, `alwaysApply`, `enabled: false` pre-dedup filtering) and splits them into static Rulebook (`rule://`) vs **TTSR rules**—which stay out of the baseline system prompt and inject *just-in-time* when stream/tool output matches a trigger (interrupting and retrying with targeted corrective reminders rather than bloating every turn's context).
  2. **Isolated Non-Mutating Advisor Watchdog (`WATCHDOG.yml`):** Attaches one or more optional secondary reviewer models to observe primary-agent transcript updates inside an isolated `ToolSession` restricted by default to read-only inspection (`read`, `grep`, `glob`, `recall`), injecting concise advice back into the primary session *without* holding approval or direct write authority, and defaulting to disabled on RPC/ACP hosts unless explicitly opted in.
  3. **Unified Compaction-Backed `/handoff` Pipeline:** Routes `/handoff [focus]` and `/compact handoff [focus]` through the same compaction lifecycle so generated handoff documents are persisted atomically as structured compaction entries rather than ad-hoc prose lost on the next reset.
- **Where to Look:**
  - `docs/ttsr-injection-lifecycle.md` and `packages/coding-agent/src/session/ttsr-coordinator.ts` (TTSR discovery, bucketing, stream-interrupt retry injection)
  - `docs/rulebook-matching-pipeline.md` and `packages/coding-agent/src/capability/rule.ts` (canonical `Rule` normalization & `rule://` protocol)
  - `docs/advisor-watchdog.md` and `packages/coding-agent/src/advisor/{runtime.ts,emission-guard.ts,watchdog.ts}` (`WATCHDOG.yml` roster, isolated read-only `ToolSession`, RPC/ACP opt-in safety)
  - `docs/handoff-generation-pipeline.md` and `packages/coding-agent/src/session/session-handoff.ts` (compaction-committed handoffs)
- **Target Module/Layer in Our Repo:**
  - `spin-watchdog/SKILL.md` and `spin-watchdog/references/cliff-and-reset-contracts.md` (add isolated read-only advisor watchdog pattern alongside deterministic cliff breakers)
  - `coding-agent-harness-engineering/SKILL.md` and `references/harness-taxonomy-and-examples.md` (contrast static prompt rules vs TTSR just-in-time stream-triggered rule injection)
  - `orchestrator-working-memory-budget/SKILL.md` (unify worker handoffs with persisted compaction entries)
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/can1357/oh-my-pi` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2026-12-31T20:46:55Z`, `language: TypeScript` + Rust crates). Permissive license; absorb architectural patterns into our Markdown skills and pure-stdlib Python gates.

---

### 11. Codewhale (`codewhale-hq/Codewhale`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three deeply engineered, directly transferable mechanisms that represent the highest-leverage pattern set in this entire batch for `agent-skills`'s §5 gaps:
  1. **Paired-Run Holdout Skill Evaluation Protocol (`SKILL_EVALUATION.md`):** Evaluates single-skill changes with provider, model, tool definitions, permissions, fixtures, and prompts held strictly constant; pins baseline and candidate skill hashes plus execution receipts; enforces separate development vs untouched holdout task sets with paired repeated runs; preserves stable system/tool prompt prefixes (never inferring cache hits from wording length); and applies absolute rejection conditions (any authorization violation, lost user constraint, or reporting an unrun check as passed rejects the edit regardless of token savings).
  2. **Monotonic 9-Layer Authorization Order & Two-Layer Auto-Review (`AUTHORIZATION_ORDER.md`, `AUTO_REVIEW.md`):** Guarantees strict monotonic tightening after typed `permissions.toml` (no later layer or remembered grant can erase an earlier hold); automatically suspends overly broad allow rules (`bash` without command, globs like `*`/`python*`, pathless `edit_file`) while in Auto-Review; pairs a deterministic Layer-1 safety floor (refusing hidden Unicode in shell commands, holding publish/destructive unattended calls and `curl`/`wget` credential uploads) with a Layer-2 guardian reviewer model; binds interactive one-use overrides to `(tool_name, call_digest)`; and circuit-breaks Auto-Review back to `Ask` after 3 consecutive blocks, 20 total blocks, or 3 consecutive unavailable reviews.
  3. **Honest Session Audit Receipts (`RECEIPTS.md`):** Generates a compact, chronological receipt of files changed (`+N -M`), commands run with exit codes, MCP/web calls, approval provenance (`approved by you` vs `approved by session rule` vs `ran without asking under <posture>` vs `blocked`), failures, token/cost totals, and a mandatory **"Not recorded"** section explicitly disclosing blind spots (e.g., shell-mutated files not attributed to a runtime thread).
- **Where to Look:**
  - `docs/SKILL_EVALUATION.md` (paired-run holdout skill evaluation protocol, task-family rejection table, hash & receipt pinning)
  - `docs/AUTHORIZATION_ORDER.md` and `docs/AUTO_REVIEW.md` (9-layer monotonic authorization pipeline, broad-allow suspension, hidden-Unicode floor, `(tool_name, call_digest)` one-use retry, 3/20 block circuit breaker)
  - `docs/RECEIPTS.md` (chronological audit receipt format with approval provenance and explicit "Not recorded" disclosure)
  - `REVIEW.md` (unified human/agent/CLI review pass protocol checking callers beyond the diff)
- **Target Module/Layer in Our Repo:**
  - New skill-evaluation methodology and harness scaffolding in `tests/` + `scripts/validate_skills.py` (directly closing the "No Live Agent/Skill Evals" gap in `repo-profile.md` §5)
  - `agentic-security-boundaries/SKILL.md`, `references/agentic-security-and-threat-models.md`, and `scripts/check_agent_security.py` (monotonic authorization order, broad-allow suspension, hidden-Unicode command screening, block circuit breakers)
  - `release-evidence-gate/SKILL.md` and `factory-postmortem-audit/SKILL.md` (standardized session receipts with explicit "Not recorded" blind-spot disclosures)
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/codewhale-hq/Codewhale` `spdx_id: "MIT"`, `archived: false`, `pushed_at: 2026-12-31T20:44:14Z`, `language: Rust`). Permissive license; absorb evaluation protocols, authorization invariants, and receipt schemas cleanly into our Markdown skills and pure-stdlib Python gates.

---

### 12. qwen-code (`QwenLM/qwen-code`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** TypeScript fork of Gemini CLI (`Apache-2.0`, `pushed_at: 2026-12-31T20:02:32Z`) expanded into a sprawling multi-surface product suite (`desktop/`, `chrome-extension/`, `mobile-mcp/`, `vscode-ide-companion/`, DingTalk/WeChat/Telegram chat channels); duplicates Gemini CLI's harness, hooks, and eval concepts with substantially higher product bloat and no cleaner portable mechanism for `agent-skills`.

---

### 13. crush (`charmbracelet/crush`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Non-OSI restricted license (`FSL-1.1-MIT`, verified in `LICENSE.md`; GitHub API reports `NOASSERTION`) disqualifies `ADOPT` per `repo-profile.md` §4, and its Go/Bubble Tea terminal coding-agent fork of OpenCode (`pushed_at: 2026-12-31T21:05:08Z`) contributes no distinct harness pattern beyond permissive peers already absorbed in this batch.

---

### 14. vibe-kanban (`BloopAI/vibe-kanban`)

- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Repository `README.md` explicitly announces **"Vibe Kanban is sunsetting"** (`Apache-2.0`, `language: Rust` + TypeScript web UI, `pushed_at: 2026-12-05T10:39:54Z`); as a sunsetting browser Kanban UI wrapper over external CLIs, it offers no durable runtime, verification gate, or transferable pattern for `agent-skills`.

---

### 15. Symphony (`openai/symphony`)

- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Language-Agnostic `WORKFLOW.md` Repository Contract & Autonomous Orchestration Conformance Spec.** Rather than coupling to its experimental Elixir preview, Symphony ships a complete 18-section `SPEC.md` defining:
  1. A repo-owned `WORKFLOW.md` contract combining typed YAML front matter (`tracker`, `polling`, `workspace`, `hooks`, `agent`, `codex` with forward-compatible unknown-key preservation and empty-`$VAR_NAME`-as-missing secret validation) with a prompt template body and dynamic reload + dispatch preflight validation.
  2. A deterministic **Orchestration State Machine** covering candidate selection, per-state concurrency limits, exponential retry backoff, active-run reconciliation (detecting externally closed/stalled tracker issues), and startup terminal workspace cleanup.
  3. **Workspace Safety Invariants & Lifecycle Hooks** (`SPEC.md` §§ 9, 15: sanitized per-issue workspace containment, hook script safety boundaries) paired with an 8-domain **Conformance Test & Validation Matrix** (`SPEC.md` §17) and explicit Definition-of-Done checklist (`SPEC.md` §18).
- **Where to Look:**
  - `SPEC.md` §§ 4–6 (`Core Domain Model`, `Workflow Specification (Repository Contract)`, `Configuration Specification` & preflight validation)
  - `SPEC.md` §§ 7–9 (`Orchestration State Machine`, `Polling, Scheduling, and Reconciliation`, `Workspace Management and Safety` & workspace hooks)
  - `SPEC.md` §§ 14–18 (`Failure Model and Recovery Strategy`, `Security and Operational Safety`, `Reference Algorithms`, `Test and Validation Matrix`, `Implementation Checklist`)
- **Target Module/Layer in Our Repo:**
  - `factory-orchestrator/SKILL.md` and `factory-orchestrator/references/orchestrator-invariants.md` (adopt active-run reconciliation, startup terminal workspace cleanup, and explicit failure-class recovery contracts)
  - `po-sm-sharding/references/tickets-schema-and-dag.md` and `sdd-execution-kickoff/SKILL.md` (align repo-owned workflow/dispatch front-matter schemas and preflight validation)
  - `durable-agent-execution/scripts/check_durable_workflow.py` (add deterministic conformance checks derived from `SPEC.md` §17)
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/openai/symphony` `spdx_id: "Apache-2.0"`, `archived: false`, `pushed_at: 2026-09-15T22:14:59Z`, `language: Elixir`). Fully compatible with our Apache-2.0 repo; `README.md` explicitly endorses implementing `SPEC.md` in your own stack (zero Elixir dependency).

---

### 16. Grok Build (`xai-org/grok-build`)

- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Cross-Vendor Hook Discovery Governed by Unified Folder Trust + Plugin Install-vs-Trust Separation & `PostToolUse` Output Redaction.** While Grok Build itself is a monorepo-synced Rust CLI/TUI (whose `crates/codegen/xai-grok-tools/THIRD_PARTY_NOTICES.md` notes ports from Codex and OpenCode) and our repo already targets `.grok-plugin/marketplace.json`, its plugin/hook governance docs define three crisp operational security patterns directly relevant to our multi-harness distribution:
  1. **Unified Multi-Vendor Hook Discovery with Repo-Trust Gating:** Merges hooks across `.grok/hooks/*.json`, `.claude/settings.json`, `.cursor/hooks.json`, plugin bundles, and org-enforced `requirements.toml`, while silently skipping *all* project-level hooks/MCP/LSP until the repo folder is explicitly recorded in a single trust store (`trusted_folders.toml`).
  2. **Two-Step Plugin Install vs Trust Activation:** Adding a marketplace never installs plugins, and installing a plugin keeps its hooks and MCP servers inactive until explicitly trusted.
  3. **`PostToolUse` Model-Output Redaction:** Allows a `PostToolUse` hook to redact secrets or trim log walls from what the *model* subsequently reads while keeping the raw execution output intact on the audit record.
- **Where to Look:**
  - `crates/codegen/xai-grok-pager/docs/user-guide/09-plugins.md` (two-step marketplace add vs install, plugin hook/MCP trust gating)
  - `crates/codegen/xai-grok-pager/docs/user-guide/10-hooks.md` (multi-vendor hook discovery table across `.grok`/`.claude`/`.cursor`, `trusted_folders.toml` gate, `PostToolUse` output redaction, `Stop` gate hooks)
- **Target Module/Layer in Our Repo:**
  - `scripts/generate_plugins.py` (design one portable hook manifest compatible with `.claude-plugin`, `.cursor-plugin`, and `.grok-plugin` discovery paths)
  - `agentic-security-boundaries/references/agentic-security-and-threat-models.md` (document unified untrusted-repo hook/MCP gating, install-vs-trust split, and `PostToolUse` secret redaction)
  - `coding-agent-harness-engineering/SKILL.md` (document `Stop`-hook test-gate enforcement without mutating raw audit logs)
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/xai-org/grok-build` `spdx_id: "Apache-2.0"`, `archived: false`, `pushed_at: 2026-09-29T16:57:13Z`, `language: Rust`). Fully compatible with our Apache-2.0 repo; absorb security and hook-packaging design rules into Markdown skills and pure-stdlib Python bundle generators.
