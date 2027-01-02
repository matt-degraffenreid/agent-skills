# Batch Evaluation Results: `02-coding-agent-products-p2`

- **Batch Name:** `02-coding-agent-products-p2`
- **Category:** `coding-agent-products`
- **Total Projects Evaluated:** `16`
- **Verdict Breakdown:** `ADOPT: 2 | ABSORB: 8 | REJECT: 6`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| Kilo Code | `Kilo-Org/kilocode` | `coding-agent-products` | `ABSORB` | `Medium` | Ignore the 35-package IDE suite; absorb only the MIT OS-sandbox (`bubblewrap`/`seatbelt`), network egress relay, and mutation protocol from `packages/kilo-sandbox/src/`. |
| Roo Code | `RooCodeInc/Roo-Code` | `coding-agent-products` | `REJECT` | `High` | Archived VS Code/Cursor extension (`archived=True`, `lifecycle_hooks=none`) superseded by active forks and redundant with our portable multi-harness skills. |
| jcode | `1jehuang/jcode` | `coding-agent-products` | `ABSORB` | `High` | Absorb its 8-event shell-free lifecycle hook contract (`post_tool_feedback`, 16 KB payload cap, recursion guard) and immutable pre-turn session tool-policy ceiling. |
| Prime Agent | `PrimeIntellect-ai/prime-agent` | `coding-agent-products` | `ABSORB` | `High` | Absorb its RLM 3-state evidence discipline (loaded vs. emitted vs. scanned) and post-turn evidence-backed continual harness `/refine` loop (MIT). |
| Orchestrator | `OrchestratorInc/agent-orchestrator` | `coding-agent-products` | `REJECT` | `High` | Heavy Electron desktop/mobile + Go/SQLc fleet product suite whose worktree supervision duplicates `factory-orchestrator` and `orchestrator-working-memory-budget`. |
| eigent | `eigent-ai/eigent` | `coding-agent-products` | `REJECT` | `High` | Bloated CAMEL-AI desktop workspace suite ("Claude Cowork" alternative) duplicating our orchestration skills with no transferable pure-stdlib/Markdown mechanism. |
| cc-haha | `NanmiCoder/cc-haha` | `coding-agent-products` | `REJECT` | `High` | Bloated desktop/mobile/IM workspace suite (desktop pet, WeChat/Feishu/DingTalk) under non-OSI `cc-haha Community Source License 1.1` with a `No Claude` restriction. |
| Empryo | `proxysoul/Empryo` | `coding-agent-products` | `ABSORB` | `Medium` | Clean-room absorb only the turn-personalized, git-co-change-boosted repo-map concept into `codebase-recon` (proprietary `LicenseRef-Empryo-1.0`; zero code copying). |
| Tianshu Harness | `Primordial-Order/Tianshu-harness` | `coding-agent-products` | `ABSORB` | `High` | Absorb external task-contract completion-evidence gating, 5-phase CVM hook pipeline, and prefix-cache-preserving `turn===0` compaction routed to a separate cheap model. |
| AgentBox | `madarco/agentbox` | `coding-agent-products` | `ADOPT` | `High` | Standalone MIT CLI sandbox (Docker/VZ/Daytona/E2B) that runs existing coding agents with our synced skills plus a box-to-host CLI credential proxy (`docs/host-tools.md`). |
| claw-code-agent | `HarnessLab/claw-code-agent` | `coding-agent-products` | `REJECT` | `High` | Unlicensed (`spdx=None`, no `LICENSE` file), contradicts its "zero dependencies" claim (`fastapi`/`uvicorn`/`pydantic` in `pyproject.toml`), and mirrors Claude Code internals superseded by MIT/Apache alternatives. |
| Proliferate | `proliferate-ai/proliferate` | `coding-agent-products` | `REJECT` | `High` | Repository returns HTTP 404 Not Found (`orgs/proliferate-ai/repos` is empty) and was cataloged as a complex multi-agent IDE product suite. |
| rpi | `bigfish1913/pi-rust` | `coding-agent-products` | `ABSORB` | `High` | Absorb committed-frame JSONL durable crash recovery with task leases/tool journaling plus injectable clock and offline provider test harness into `durable-agent-execution` and `deterministic-simulation-testing`. |
| Orbi | `orbi-build/orbi` | `coding-agent-products` | `ABSORB` | `High` | Clean-room absorb the GitHub-Issue-as-sole-state-machine invariant and runner-enforced `reviewed_head_sha` merge guard into `factory-orchestrator` and `release-evidence-gate` (`AGPL-3.0`; zero code copying). |
| intentic | `intentic/intentic` | `coding-agent-products` | `ABSORB` | `High` | Absorb deterministic main-diffed bash/MCP output cleaners (`_sandbox/output-cleaners`), offline zero-model PII shield (`_sandbox/privacy-detect`), and 3-way `pass`/`fail`/`blocked` CI gate contract (`_sandbox/gate`). |
| YYLO | `yylo-dev/yylo` | `coding-agent-products` | `ADOPT` | `Medium` | Standalone MIT zero-dependency Rust CLI providing zero-token Git safeguard hooks, `AGENTS.md` token-budget checks, `git stash create` checkpoints, zero-checkout `git merge-tree` verification, and Merkle check receipts. |

---

## Detailed Per-Project Evaluations

### 1. Kilo Code (`Kilo-Org/kilocode`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** OS-native command/write/network sandboxing combining Linux `bubblewrap` and macOS `seatbelt` profiles with a dedicated network-egress relay (`kilo-sandbox-network-relay.ts`), guarded HTTP client decoration, and a batched mutation protocol (`MutationRequest`) that enforces write boundaries before host filesystem mutations land. (The remaining 35 packages in the monorepo—VS Code/JetBrains/web UI shells and OpenCode-derived plugin plumbing—should be ignored.)
- **Where to Look:** `packages/kilo-sandbox/src/index.ts`, `packages/kilo-sandbox/src/bubblewrap.ts`, `packages/kilo-sandbox/src/seatbelt-base.ts`, `packages/kilo-sandbox/src/kilo-sandbox-network-relay.ts`, `packages/kilo-sandbox/src/mutation-protocol.ts`, `packages/kilo-sandbox/src/network.ts`
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/` (`SKILL.md`, `references/`, and static gate rules `SEC01-06` for documenting/verifying OS-level filesystem and egress isolation boundaries) and `coding-agent-harness-engineering/` (`HRN01-06` execution-boundary guidance).
- **License / Clean-Room Note:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-31`, TypeScript). Permissive license, though we should only distill the OS-sandbox and network-relay design concepts into our portable Markdown + pure-stdlib Python rules rather than importing TypeScript/Effect packages.

### 2. Roo Code (`RooCodeInc/Roo-Code`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Archived upstream VS Code/Cursor extension (`archived=True`, last push `2026-05-15`, Apache-2.0, `lifecycle_hooks=none`) superseded by Kilo Code/Cline forks; its custom modes and prompt rules duplicate our 47 portable multi-harness skills in `.audit/repo-profile.md`.

### 3. jcode (`1jehuang/jcode`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete, host-agnostic harness control mechanisms: (1) an 8-event external lifecycle hook contract (`turn_start`, `turn_end`, `session_start`, `session_end`, `pre_tool`, `post_tool`, `post_tool_feedback`, `pre_tool_transform`) that executes hook binaries directly without a shell, caps `JCODE_HOOK_PAYLOAD` at 16 KB, injects `JCODE_HOOKS_DISABLED=1` as a recursion guard, separates detached observers from sequential blocking gates, and provides `post_tool_feedback` to feed deterministic linter/gate output straight back to the model; and (2) an immutable session-creation tool-policy ceiling (`read_only` intersected with exact canonical `tool_allowlist`, with `[]` disabling all tools) enforced before turn 1 that survives reconnect/resume/fork/transfer and cannot be widened by `configure_tools`.
- **Where to Look:** `docs/HOOKS.md`, `docs/HARNESS_TOOL_POLICY.md`, `crates/jcode-command-risk/src/{gate.rs,paths.rs,tokenize.rs}`, `crates/jcode-compaction-core/src/lib.rs`
- **Target Module/Layer in Our Repo:** Closes `.audit/repo-profile.md` Gap #2 (host hooks) by shaping a canonical `hooks.json` / pre-post-tool feedback contract in `coding-agent-harness-engineering/` (`SKILL.md`, `scripts/audit_harness.py`) and strengthens least-privilege session ceiling rules in `agentic-security-boundaries/` (`SEC01-06`).
- **License / Clean-Room Note:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-31`, Rust). Permissive license; port the hook protocol and session-ceiling contract conceptually into Markdown specifications and stdlib Python validators.

### 4. Prime Agent (`PrimeIntellect-ai/prime-agent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete patterns closing our context-budget and learning-loop gaps: (1) the **RLM 3-state evidence reporting discipline** separating data *Loaded into Python* (held in REPL variables, invisible to model context), *Emitted as evidence* (bounded slices printed into tool output that survive clipping), and *Programmatically scanned* (explicit predicate checks over full datasets), preventing silent context overflow or fabricated "I checked everything" claims; and (2) **post-turn evidence-backed continual harness refinement** (`/refine`), which inspects completed trajectories after a turn ends and proposes small, reviewable, evidence-backed updates to supplemental prompts, memories, skills, or subagent specs rather than mutating state mid-turn.
- **Where to Look:** `skills/rlm-review-evidence/SKILL.md`, `skills/refine/SKILL.md`, `skills/compact/SKILL.md`, `crates/pa-core/src/refinement/`, `crates/pa-core/src/goals.rs`, `crates/pa-core/src/file_read_cache.rs`
- **Target Module/Layer in Our Repo:** Upgrades `codebase-recon/`, `adversarial-diff-review/`, and `orchestrator-working-memory-budget/` with the 3-state evidence reporting protocol, and closes `.audit/repo-profile.md` Gap #4 (concrete memory/learning loop) by informing `factory-postmortem-audit/` and `mosan-core/` with bounded post-turn trajectory refinement.
- **License / Clean-Room Note:** Live GitHub API returns `spdx=NOASSERTION` due to an appended upstream attribution footer (Mario Zechner's Pi TS MIT copyright), but inspecting the full `LICENSE` file confirms standard **MIT** terms (`Copyright (c) 2025-2026 Prime Intellect Ltd.`). Safe for clean-room pattern absorption.

### 5. Orchestrator (`OrchestratorInc/agent-orchestrator`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Heavy Electron desktop + iOS/Android UI and Go/SQLc polling backend (`DESIGN.md`, `backend/`, `frontend/`, `docs/scm-observer.md`, Apache-2.0) whose multi-agent worktree supervision duplicates `factory-orchestrator` and `orchestrator-working-memory-budget`, while its SCM observer is tightly coupled to a hosted relational daemon rather than our portable zero-dep skill/CLI model.

### 6. eigent (`eigent-ai/eigent`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Bloated CAMEL-AI-based desktop multi-agent workspace suite ("Open Source Alternative to Claude Cowork", Apache-2.0, Electron UI, browser toolkits, SSO/enterprise features) duplicating our multi-agent orchestration skills in `.audit/repo-profile.md` with no transferable pure-stdlib/Markdown mechanism.

### 7. cc-haha (`NanmiCoder/cc-haha`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Bloated cross-platform desktop/mobile/H5 workspace suite (desktop pet, WeChat/Feishu/DingTalk bridges, Computer Use) under non-OSI `cc-haha Community Source License 1.1` (with an explicit `No Claude` restriction in `LICENSE#L29-L47`), incompatible with Apache-2.0 adoption and redundant with our portable skills.

### 8. Empryo (`proxysoul/Empryo`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Turn-personalized, git-co-change-aware repository mapping: instead of static symbol dumps, rank codebase context by combining structural import/symbol graphs with (a) per-turn personalization boosting files recently read or edited and (b) historical git co-change coupling pulling in files that consistently mutate together across commits.
- **Where to Look:** `mintlify-docs/concepts/repo-map.mdx`, `mintlify-docs/concepts/compound-tools.mdx`, `SOULFORGE.md` (conceptual docs only)
- **Target Module/Layer in Our Repo:** `codebase-recon/` (`SKILL.md` and `references/` — extending live symbol and caller fan-out reconnaissance with git co-change coupling checks to surface hidden sibling callers and cross-file invariants before architecture synthesis).
- **License / Clean-Room Note:** Live GitHub `LICENSE` is **`LicenseRef-Empryo-1.0`** (custom proprietary/source-available license; catalog previously noted BUSL-1.1 for SoulForge v2). Strictly **clean-room concept absorption only**—zero source code, prompt text, or data structures may be copied; implement any git co-change recon heuristic from scratch using standard `git log` commands in Markdown/stdlib Python.

### 9. Tianshu Harness (`Primordial-Order/Tianshu-harness`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three high-leverage runtime harness mechanisms directly addressing our `.audit/repo-profile.md` gaps: (1) **Externalized Task Contract & Completion-Evidence Gate** (`completion-evidence.ts`, `plan-fact-anchors.ts`, `plan-store.ts`) keeping task goals, scope, and fact anchors outside volatile chat history and blocking "done" claims until backed by test/diff/command receipts; (2) **5-Phase CVM Runtime Hook Pipeline** (`preTurn → afterPerception → postTool → postTurn → postSession`) paired with a `CognitiveLedger` and `AdvisoryBus` to intercept verification debt, hollow completions, and doom loops before side effects land; and (3) **Prefix-Cache-First Compaction Discipline** (`compaction-tuning.md`, `boundary-archive.ts`), which freezes static system prompts/tool schemas, injects dynamic context via byte-stable `appendixDelta` blocks, restricts history rewrites to `turn === 0` boundaries, and routes one-shot tool-less compaction to a separate cheap provider/model so summarization never evicts the primary model's hot prefix cache.
- **Where to Look:** `docs/architecture-overview.md`, `docs/compaction-tuning.md`, `src/plan/{completion-evidence.ts,plan-fact-anchors.ts,plan-store.ts}`, `src/hooks/{external-hook-host.ts,hook-frames.ts}`, `src/compact/{boundary-archive.ts,context-collapse.ts,staleness-detect.ts}`
- **Target Module/Layer in Our Repo:** Strengthens `release-evidence-gate/`, `sdd-execution-kickoff/`, and `dev-station/` (anti-hollow-completion evidence contracts); `coding-agent-harness-engineering/` and `spin-watchdog/` (5-phase hook pipeline & verification-debt detection); and `orchestrator-working-memory-budget/` (prefix-cache-safe `turn===0` compaction & separate-provider summarization routing, closing Gap #4).
- **License / Clean-Room Note:** Live GitHub SPDX verified as `Apache-2.0` (active, pushed `2026-12-31`, TypeScript — matches our repository's Apache-2.0 license). Absorb patterns cleanly into our Markdown specs and stdlib Python gates rather than adopting the 295k-LOC Node 24+/Tauri runtime.

### 10. AgentBox (`madarco/agentbox`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone CLI (`@madarco/agentbox`, optional macOS tray) wrapping isolated local Docker / Apple VZ or cloud sandboxes (Daytona, E2B, Vercel, Hetzner) for Claude Code, Codex, OpenCode, Pi, and [redacted-ide] (`packages/agent-{claude,codex,opencode,pi,[redacted-ide]}`).
- **License & Stack Compatibility:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-31`, Node >= 22.15 / TypeScript monorepo). Fully Apache-2.0-compatible as an external wrapper CLI—adds **zero** runtime dependencies to `agent-skills`'s pure-stdlib Python + Markdown core while mounting our synced skills directly inside disposable boxes.
- **What It Replaces or Adds in Our Repo:** Directly closes `.audit/repo-profile.md` **Gap #1 (No Execution Runtime / Sandbox)** by giving `agent-skills` users a ready-made, multi-harness sandbox runner with checkpointing, provider-neutral state sync (`@agentbox/sandbox-core` `SyncTransport` / `WorkspaceResyncPorts`), and a **box-to-host CLI proxy** (`docs/host-tools.md`) that keeps privileged credentials (`gh`, `aws`, `terraform`, `kubectl`) on the host while exposing only shims inside the sandbox.
- **Adoption Risk:** Requires Docker (or Apple VZ / cloud provider) and Node.js >= 22.15 on the operator's host; relatively young monorepo (620 stars, active churn across 27 packages); keep it strictly optional/documented as an external execution companion rather than a CI or core repo dependency.
- **Evidence Checked:** `https://github.com/madarco/agentbox`, `LICENSE` (MIT), `package.json`, `docs/architecture.md`, `docs/sync-architecture.md`, `docs/host-tools.md`, `packages/sandbox-core`, `packages/agent-claude`, `packages/agent-codex`, `packages/agent-pi`, `packages/agent-[redacted-ide]`.

### 11. claw-code-agent (`HarnessLab/claw-code-agent`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Legally unlicensed (`spdx=None`, no `LICENSE` file or `pyproject.toml` license field despite a README badge), contradicts its "zero external dependencies" claim (`pyproject.toml` requires `fastapi>=0.110`, `uvicorn>=0.27`, `pydantic>=2.5`), and mirrors upstream Claude Code internals (`src/microcompact.py`, `src/hook_policy.py`) whose patterns are cleaner and permissively licensed in `jcode` (MIT) and `Tianshu-harness` (Apache-2.0).

### 12. Proliferate (`proliferate-ai/proliferate`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Repository returns HTTP 404 Not Found (`gh api repos/proliferate-ai/proliferate` failed with 404; `orgs/proliferate-ai/repos` is empty — deleted or made private) and was cataloged as a complex multi-agent IDE product suite outside our repo's scope.

### 13. rpi (`bigfish1913/pi-rust`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two well-tested durability and verification primitives: (1) **Committed-frame JSONL crash recovery with task leases and tool-program journaling** (`rpi-durable`, `frame_progress.rs`, `task_lease.rs`, `tool_program_journal.rs`, `tool_recovery.rs`) that resumes interrupted runs from the exact last committed frame and validates cold-start/tail-recovery invariants; and (2) **Hermetic offline testing harness primitives** combining an injectable monotonic clock (`clock.rs`), scripted/offline provider stub (`examples/minimal`), strict schema enforcement (`strict_schema.rs`), and secret redaction (`redact.rs`) for deterministic agent-loop tests without live API calls.
- **Where to Look:** `crates/rpi-durable/src/`, `crates/rpi-harness/src/{durable.rs,frame_progress.rs,frame_progress_cold_tests.rs,recovery_tail_tests.rs,task_lease.rs,tool_program_journal.rs,tool_recovery.rs}`, `crates/rpi-agent/src/{clock.rs,tool_program.rs}`, `crates/rpi-ai/src/{strict_schema.rs,request_budget.rs,redact.rs}`
- **Target Module/Layer in Our Repo:** Directly enriches `durable-agent-execution/` (`SKILL.md`, `references/`, `DUR01-06` WAL/frame-commit and task-lease invariants), `deterministic-simulation-testing/` (`DST01-06` injectable clock + offline provider replay), and future offline skill-trigger/trajectory evals (`.audit/repo-profile.md` Gap #3).
- **License / Clean-Room Note:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-31`, Rust). Permissive license; absorb the framing, lease, and offline-harness patterns into our Markdown rules and pure-stdlib Python test/gate scripts.

### 14. Orbi (`orbi-build/orbi`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Radical state-machine simplicity and merge-integrity invariants from `CONSTITUTION.md`: (1) **GitHub-Issue-as-Sole-State-Machine** (Article 1 §2–2b) — one-way state flow where PRs are read-only delivery artifacts (never carrying status labels) and Issue labels are the only persistent state store, eliminating external DBs/queues/daemons while serializing concurrency via fixed `flock` slots; and (2) **Strict Implementer/Reviewer Session Separation + Runner-Enforced `reviewed_head_sha` Merge Guard** (Article 1 §6, `prompt_review.md`) — neither implementer nor independent reviewer may merge or push protected branches; only the deterministic runner merges, and only the exact reviewed head SHA after confirming it contains the latest remote base (`Frozen PR base SHA`), failing fast to `ai-blocked` on any command error.
- **Where to Look:** `CONSTITUTION.md` (Articles 1–2), `prompts/prompt_review.md`, `docs/public-contracts.mdx`
- **Target Module/Layer in Our Repo:** Hardens `factory-orchestrator/`, `qa-station/`, and `release-evidence-gate/` (all currently prose-only in `autonomous-sdlc-skills`) with explicit one-way state ownership, `reviewed_head_sha` anti-TOCTOU merge checks, and fail-fast escalation rules.
- **License / Clean-Room Note:** Live GitHub SPDX verified as **`AGPL-3.0`** (active, pushed `2026-12-28`, Python; catalog only labeled it "open-source"). **ADOPT is strictly prohibited** by license policy. **Clean-room concept absorption only**—zero code, templates, or prompt text may be copied; author all invariant rules from scratch in Apache-2.0 Markdown/stdlib Python.

### 15. intentic (`intentic/intentic`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three crisp, self-contained harness sub-modules inside `_sandbox/` (ignoring the surrounding multi-device web/desktop app): (1) **Deterministic Bash/MCP Output Cleaners** (`_sandbox/output-cleaners`) that trim verbose command/test/MCP output into a short main-branch-diffed failure list before the model reads it, preserve raw logs for on-demand retrieval, mask secrets, and ledger token savings; (2) **Offline Zero-Model PII Privacy Shield** (`_sandbox/privacy-detect`) using deterministic local detectors to mask sensitive PII before sending prompts to LLM providers and unmask values in responses; and (3) **3-Way CI Release-Gate CLI Exit Contract** (`_sandbox/gate`: `pass` -> exit 0, `fail` -> exit 1, `blocked` -> distinct indeterminate state with configurable fail-closed flag).
- **Where to Look:** `_sandbox/output-cleaners/README.md`, `_sandbox/output-cleaners/src/`, `_sandbox/privacy-detect/README.md`, `_sandbox/privacy-detect/src/`, `_sandbox/gate/README.md`, `ARCHITECTURE.md` (also note the 400-word-per-doc-page mechanical check `intentic-docs check`)
- **Target Module/Layer in Our Repo:** Closes `.audit/repo-profile.md` Gap #4 (context-budget hygiene) in `orchestrator-working-memory-budget/` and `coding-agent-harness-engineering/`; strengthens PII hygiene in `agentic-security-boundaries/` (`SEC01-06`) and `domain-oriented-observability/` (`OBS01-06`); and refines indeterminate/blocked exit semantics in `release-evidence-gate/` and `scripts/validate_skills.py`.
- **License / Clean-Room Note:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-31`, TypeScript/Rust). Permissive license; port these three lightweight deterministic mechanisms into pure-stdlib Python gates/utilities without pulling in intentic's web/Docker platform stack.

### 16. YYLO (`yylo-dev/yylo`)
- **Verdict:** `ADOPT`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone, zero-dependency static Rust CLI (`yylo` / `yy`) plus optional native Rust companions (`yylo-flow`, `yylo-ledger`) wrapping `pi`, `codex`, and `agy` via POSIX `execve(2)` and exposing harness-agnostic Git hook/checkpoint/worktree commands.
- **License & Stack Compatibility:** Live GitHub SPDX verified as `MIT` (active, pushed `2026-12-28`, Rust with zero external Cargo crates). Fully Apache-2.0-compatible as an optional external CLI companion—adds zero dependencies to `agent-skills`'s pure-stdlib Python + Markdown core and aligns natively with our `.pi/` mirror and `AGENTS.md` discipline.
- **What It Replaces or Adds in Our Repo:** Directly addresses `.audit/repo-profile.md` **Gap #1 (worktree orchestration)** and **Gap #2 (native Git safeguard hooks)** with zero prompt tokens: (a) `yy hook install` enforces `deny_paths`, secret scanning, and `deny_commands` in `pre-commit`/`pre-push` without clobbering existing hooks; (b) `yy doctor` enforces `AGENTS.md <= 500` tokens (`rules_max_tokens`) and detects duplicate un-symlinked rule files (`CLAUDE.md`, `GEMINI.md`, `.cursorrules`); (c) `yy checkpoint`/`yy undo` snapshots working trees via `git stash create` into `refs/yylo/checkpoints/...` without mutating `HEAD`, index, or `git stash list`; and (d) `yylo-flow` provides zero-checkout `git merge-tree --write-tree` merge validation plus **Merkle path-closure SHA-256 validation receipts** (`yylo-flow-rs/src/receipt.rs`) over Git blob/tree OIDs for O(1) zero-revalidation merges.
- **Adoption Risk:** Early-stage project (70 stars, v0.4); requires Git >= 2.38 and a Rust toolchain to build from source; launcher shortcuts currently target `pi`/`codex`/`agy` (not Claude Code/Cursor natively, though Git hooks, checkpoints, and `yylo-flow` work harness-agnostically). If adoption is deferred due to low community maturity, the Merkle check-receipt and `git stash create` checkpoint patterns are straightforward to absorb into pure-stdlib Python.
- **Evidence Checked:** `https://github.com/yylo-dev/yylo`, `LICENSE` (MIT), `README.md`, `yylo-cli/src/safeguards.rs`, `yylo-cli/src/rules.rs`, `yylo-cli/src/git_ops.rs`, `yylo-flow-rs/src/receipt.rs`, `yylo-flow-rs/src/merge.rs`.
