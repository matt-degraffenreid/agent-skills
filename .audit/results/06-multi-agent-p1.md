# Batch Evaluation Results: `06-multi-agent-p1`

- **Batch Name:** `06-multi-agent-p1`
- **Category:** `multi-agent`
- **Total Projects Evaluated:** `15`
- **Verdict Breakdown:** `ADOPT: 1 | ABSORB: 5 | REJECT: 9`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| MetaGPT | `FoundationAgents/MetaGPT` | `multi-agent` | `REJECT` | `High` | Redundant monolithic roleplay SOP framework duplicating our `autonomous-sdlc-skills` with heavy Python deps and stagnant development. |
| crewAI | `crewAIInc/crewAI` | `multi-agent` | `REJECT` | `High` | Redundant role-based multi-agent runtime (`Crews`/`Flows`) duplicating our deterministic orchestration skills without closing any §5 gap. |
| autogen | `microsoft/autogen` | `multi-agent` | `REJECT` | `High` | Archived by Microsoft (`2026-11-22`), top-level `CC-BY-4.0` license, and legacy conversational group-chat runtime superseded by our deterministic skills. |
| OpenManus | `FoundationAgents/OpenManus` | `multi-agent` | `REJECT` | `High` | Monolithic general-purpose Manus clone with no crash recovery (`recovery=none`) and heavy Python deps, offering no novel harness mechanism. |
| herdr | `herdrdev/herdr` | `multi-agent` | `ADOPT` | `High` | Apache-2.0 single Rust CLI daemon providing detached multi-agent sessions, git worktree isolation, socket `wait` API, and evidence-based status manifests for 22 coding-agent CLIs with zero Python deps. |
| ChatDev | `OpenBMB/ChatDev` | `multi-agent` | `REJECT` | `High` | Zero-code virtual software-company simulation UI (`ChatDev 2.0 - DevAll`) duplicating our SDLC skills and excluded by `.audit/repo-profile.md` §5. |
| openai-agents-python | `openai/openai-agents-python` | `multi-agent` | `ABSORB` | `High` | MIT SDK with transferable 3-way tool guardrails (`reject_content`), lazy sandbox skill-root mounting (`LocalDirLazySkillSource`), and mount-authority traceback redaction. |
| cmux | `manaflow-ai/cmux` | `multi-agent` | `REJECT` | `High` | macOS-only Swift/Ghostty terminal GUI under `GPL-3.0-or-later` + `BUSL-1.1` (server) licensing (disallowed for `ADOPT`) with no cross-platform orchestration mechanism. |
| RocketRide | `rocketride-org/rocketride-server` | `multi-agent` | `REJECT` | `High` | Heavy enterprise C++/Python/TS RAG-and-agent pipeline server with VS Code visual canvas, far outside our portable stdlib skill-catalog scope. |
| omnigent | `omnigent-ai/omnigent` | `multi-agent` | `ABSORB` | `High` | Apache-2.0 meta-harness with transferable secretless L7 swap-on-access credential proxy, static-vs-runtime capability bench seam, and 4-phase policy/hook routers. |
| hive | `aden-hive/hive` | `multi-agent` | `ABSORB` | `Medium` | Apache-2.0 colony runtime offering transferable pilot-before-fanout calibration, TTFT/inactivity stream-stall watchdog caps, and bounded mid-turn fleet snapshot reminders. |
| PraisonAI | `MervinPraison/PraisonAI` | `multi-agent` | `REJECT` | `High` | Redundant Python multi-agent framework and messaging-bot wrapper (Telegram/Discord/Slack/WhatsApp, no durable recovery) with no unique mechanism over stronger peers. |
| Open Multi-Agent | `open-multi-agent/open-multi-agent` | `multi-agent` | `ABSORB` | `High` | MIT TypeScript runtime with gold-standard durable 3-way approval gates, hash-chained run event journal with tail replay, monotonic egress intersection, and `--gate`/`--baseline` CI evals. |
| Raven | `EverMind-AI/Raven` | `multi-agent` | `ABSORB` | `High` | Apache-2.0 host agent featuring a budget-bounded harness self-evolution SOP (Gate 0 env precheck, infra-failure ladder, K=3 confirmation, sealed holdout) and stdlib ACP launcher pattern. |
| Switch | `sandbox-quantum/switch` | `multi-agent` | `REJECT` | `High` | Slack/Teams/Discord ChatOps bridge under restricted `Apache-2.0 + Commons Clause v1.0` license (disallowed for `ADOPT`) with no novel pattern beyond Apache-2.0 peers. |

---

## Detailed Per-Project Evaluations

### 1. MetaGPT (`FoundationAgents/MetaGPT`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Redundant monolithic roleplay SOP framework (`MIT`, Python, last pushed `2026-01-21`) that duplicates our existing `autonomous-sdlc-skills` (`pm-bot`, `codebase-recon`, `architect-bot`, `po-sm-sharding`, `dev-station`, `qa-station`, `spec-driven-design`) while introducing heavy Python runtime dependencies incompatible with our pure-stdlib core (`.audit/repo-profile.md` §§2, 3, 5).

### 2. crewAI (`crewAIInc/crewAI`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Redundant role-playing multi-agent product suite (`MIT`, Python `Crews` + `Flows`) duplicating our deterministic orchestration skills (`orchestrator-working-memory-budget`, `durable-agent-execution`, `factory-orchestrator`) with heavy third-party Python dependencies and no concrete mechanism closing any `.audit/repo-profile.md` §5 gap.

### 3. autogen (`microsoft/autogen`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Officially archived by Microsoft on `2026-11-22` (`archived: true`, top-level `CC-BY-4.0` license, superseded by Microsoft Agent Framework) and centered on conversational group-chat runtimes redundant with our deterministic orchestration skills (`.audit/repo-profile.md` §§3, 4).

### 4. OpenManus (`FoundationAgents/OpenManus`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Monolithic general-purpose Manus clone (`MIT`, Python, `recovery=none`, basic ReAct/browser/tool loop) with heavy external dependencies and no durable execution, sandboxing, hook protocol, or static-verification mechanism addressing `.audit/repo-profile.md` §5.

### 5. herdr (`herdrdev/herdr`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI binary and background terminal daemon (`herdr`), exposing a JSON-schema-backed local socket/CLI API (`herdr` CLI + `docs/next/api/herdr-api.schema.json`) that coding agents and orchestrator workflows invoke out-of-process alongside our skills.
- **License & Stack Compatibility:** Verified `Apache-2.0` (`gh api repos/herdrdev/herdr` -> `license.spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-05T21:06:12Z`, `language: Rust`). Distributed as a single zero-Electron Rust binary (Linux, macOS, Windows) via `brew`/`mise`/release binaries — adds **zero** Python packages or runtime dependencies to `agent-skills`'s pure-stdlib Python + Markdown core (`.audit/repo-profile.md` §§2, 4).
- **What It Replaces or Adds in Our Repo:** Directly addresses `.audit/repo-profile.md` §5 Gap 1 (*No Execution Runtime* for our prose-only `factory-orchestrator`, `sdd-execution-kickoff`, and `orchestrator-working-memory-budget` skills). Supplies an immediately runnable, harness-agnostic multi-agent execution shell with: (a) detached background session persistence and server handoff (`src/handoff_runtime.rs`, `src/persist.rs`), (b) first-class git worktree isolation per agent lane (`src/worktree.rs`, `src/cli/worktree.rs`), (c) agent-to-agent pane spawning and blocking `wait` primitives (`src/api/server.rs`, `src/api/wait.rs`), and (d) decoupled, evidence-based `working`/`blocked`/`idle` state detection manifests covering **22** coding-agent CLIs including every target in our plugin matrix (`claude`, `codex`, `cursor`, `gemini`, `github-copilot`, `grok`, `pi`, `[redacted-ide]`).
- **Adoption Risk:** (1) `herdr` provides PTY session and git-worktree isolation, **not** kernel/container sandboxing or network egress filtering — untrusted code still requires an OS/container sandbox layer; (2) screen-snapshot detection manifests (`src/detect/manifests/*.toml`) depend on TUI spinner/status patterns that can drift across CLI releases and require manifest updates (`src/detect/manifest_update.rs`); (3) external binary installation must remain strictly optional so CI and zero-dep `validate_skills.py` stay self-contained.
- **Evidence Checked:** Verified via live GitHub API on `herdrdev/herdr` (`master`): `README.md`, `AGENTS.md`, `src/worktree.rs`, `src/handoff_runtime.rs`, `src/detect/manifests/claude.toml` (and 21 sibling manifests in `src/detect/manifests/`), `src/api/{server.rs,wait.rs,event_hub.rs,schema.rs}`, `src/cli/{agent.rs,worktree.rs,pane.rs,spec.rs}`, and `docs/next/api/herdr-api.schema.json`.

### 6. ChatDev (`OpenBMB/ChatDev`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Zero-code multi-agent simulation and UI platform (`Apache-2.0`, Python, "ChatDev 2.0 - DevAll" virtual software company, `recovery=none`) duplicating our `autonomous-sdlc-skills` and explicitly excluded by `.audit/repo-profile.md` §5 ("REJECT ... bloated UI/low-code suites").

### 7. openai-agents-python (`openai/openai-agents-python`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete, runtime-hardened boundary patterns (not suitable to `ADOPT` directly because the SDK pulls in `pydantic`, `openai`, and `httpx`, violating our zero-dep stdlib core):
  1. **Three-Way Tool Input/Output Guardrails with Non-Halting Model Feedback:** Separates tool pre/post guards into `allow`, `raise_exception` (hard halt), and `reject_content` (blocks tool execution or redacts tool output while returning a structured error message so the model can self-correct without crashing the loop), plus post-handoff input guardrails on destination agents.
  2. **Lazy Sandbox Skill Mounting with Root-Path Isolation Rules:** Stages `SKILL.md` directories lazily (`LocalDirLazySkillSource`) and injects explicit path-resolution invariants requiring agents to resolve `scripts/`, `references/`, and `assets/` against the listed skill root (never the mutable shell CWD) and treat shared skill mounts as read-only across runs.
  3. **Mount-Authority Redaction Beyond Secret Strings:** Distinguishes non-secret *mount authority* fields (e.g., cloud identity client IDs, account/bucket identifiers, secret names in `_AUTHORITY_FIELDS_BY_MOUNT_TYPE`) from raw secrets and redacts them from exception tracebacks (`REDACTED_MOUNT_AUTHORITY_KEY`) to prevent authority leakage in error payloads.
- **Where to Look:** `openai/openai-agents-python` (`main`): `src/agents/tool_guardrails.py` (`AllowBehavior`, `RejectContentBehavior`, `RaiseExceptionBehavior`), `docs/guardrails.md`, `src/agents/sandbox/capabilities/skills.py` (`_SKILL_PATH_GUIDANCE`, `LocalDirLazySkillSource`), and `src/agents/sandbox/_mount_security.py` (`_AUTHORITY_FIELDS_BY_MOUNT_TYPE`, `REDACTED_MOUNT_AUTHORITY_KEY`).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md` and `agentic-security-boundaries/scripts/check_agent_security.py` (extend secret/leak checks to cover mount-authority fields and 3-way pre/post tool guardrail contracts), `coding-agent-harness-engineering/SKILL.md` (non-halting `reject_content` feedback sensor pattern), and `agent-authoring/SKILL.md` (explicit skill-root path-resolution and read-only shared-skill invariants).
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/openai/openai-agents-python` -> `license.spdx_id: MIT`, `archived: false`, `pushed_at: 2026-12-31T13:56:55Z`). Permissive license; absorb concepts into our pure-stdlib Python gates and Markdown guidelines without introducing SDK dependencies.

### 8. cmux (`manaflow-ai/cmux`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** macOS-only Swift/Ghostty terminal GUI shell whose verified `LICENSE` is dual-restricted under `GPL-3.0-or-later` (client) and `BUSL-1.1` (server software, commercial license required for production/self-hosting) — strictly disallowed for `ADOPT` per `.audit/repo-profile.md` §4, with no transferable cross-platform orchestration or verification mechanism beyond GUI notification rings.

### 9. RocketRide (`rocketride-org/rocketride-server`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Heavy enterprise C++/Python/TypeScript data-and-RAG pipeline engine (`MIT`, `apps/`, `nodes/`, `pipelines/`, VS Code visual canvas, OCR/vector-store stack) that is bloated and out-of-scope for a pure-stdlib Markdown/Python coding-agent skill catalog (`.audit/repo-profile.md` §§1, 5).

### 10. omnigent (`omnigent-ai/omnigent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three high-leverage security, harness-portability, and verification mechanisms (not `ADOPT` because Omnigent is an alpha full-stack Python/Node/macOS server platform with heavy dependencies):
  1. **Secretless L7 Sandbox Credential Proxy ("Swap-on-Access"):** Keeps real API/Git tokens exclusively in the unsandboxed parent process; an L7 MITM egress proxy intercepts outbound HTTP(S) traffic and injects `Authorization` headers only on requests to host-bound targets (with opt-in placeholder values for CLIs like `gh` that locally check for a non-empty token). Prompt-injected code inside the sandbox holds zero real secrets in `os.environ` or `~/.gitconfig` to exfiltrate.
  2. **Static Declared Capabilities vs. Live Runtime Probe Bench Seam:** Maintains a single import-safe frozen dataclass (`HarnessCapabilities`) per harness as the SSOT for declared capabilities and drives live runtime verification probes (`tests/harness_bench/`) directly from that manifest ("does the harness actually do what it publicly claims?") instead of duplicating hand-typed compatibility tables.
  3. **Uniform 4-Phase Policy & Host Hook Router Architecture:** Intercepts `request`, `response`, `tool_call`, and `tool_result` via stateless/stateful policies (`allow` / `ask` / `deny`) bridged across host CLIs via thin router hooks (`claude_router_hook.py`, `codex_router_hook.py`, `subagent_router.py`) paired with OS-native sandbox adapters (`bwrap`, `seatbelt`, `windows_jobobject`).
- **Where to Look:** `omnigent-ai/omnigent` (`main`): `designs/SANDBOX_CREDENTIAL_PROXY.md`, `omnigent/inner/credential_proxy.py`, `omnigent/inner/egress/proxy.py`, `designs/harness-capabilities-bench-seam.md`, `omnigent/harness_capabilities.py`, `tests/harness_bench/`, `omnigent/inner/policies.py`, `omnigent/inner/hook_scripts/{claude_router_hook.py,codex_router_hook.py,subagent_router.py}`, and `omnigent/inner/{bwrap_sandbox.py,seatbelt_sandbox.py,windows_jobobject_sandbox.py}`.
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md` and `agentic-security-boundaries/scripts/check_agent_security.py` (secretless credential-proxy pattern and static detection of raw secrets injected into sandboxed child envs), `coding-agent-harness-engineering/SKILL.md` and `scripts/generate_plugins.py` / future `hooks.json` host-hook bundle layer (4-phase router hook contract and static-capability-to-probe SSOT for our multi-IDE plugin matrix).
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/omnigent-ai/omnigent` -> `license.spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T21:05:38Z`). Fully compatible with our `Apache-2.0` license; absorb architectural contracts into our Markdown specs, pure-stdlib AST gates, and future zero-dep host hook templates.

### 11. hive (`aden-hive/hive`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three pragmatic multi-agent orchestration and watchdog mechanisms inside its colony runtime (not `ADOPT` because Hive is a full Python business-workflow server/runtime):
  1. **Pilot-First-Item Calibration Before Parallel Fan-Out:** Before spawning parallel workers over a batch, the lead ("queen") agent executes the first item itself, uncovers real data/API edge cases, crystallizes the validated method into a reusable skill, fans out workers against a shared SQLite tracker, and audits resulting rows before final synthesis.
  2. **Differentiated Stream-Stall Watchdog with Per-Turn Nudge Caps:** Separates `ttft` (no tokens before time-to-first-token budget) from `inactive` (stream silent mid-response) stalls and enforces a reset-per-turn cap on reactive continuation nudges so genuinely dead endpoints fail closed instead of spinning infinitely.
  3. **Bounded Mid-Turn Fleet Snapshot Reminders at Tool-Budget Checkpoints:** Injects a tightly capped summary of active workers (`_MAX_LISTED = 8`, `_TASK_BODY_MAX = 80`) into the coordinator's prompt specifically at `TOOL_BUDGET_CHECKPOINT` (gated so it fires only when the coordinator is burning its own tool budget instead of delegating), preventing orchestrator context flooding on large fan-outs.
- **Where to Look:** `aden-hive/hive` (`main`): `README.md` (queen calibration workflow), `core/framework/agent_loop/stream_stall.py` (`StreamStallSource`, `_REASON_LABELS`), `core/framework/agent_loop/colony_worker_snapshot_reminder.py` (`ColonyWorkerSnapshotReminderSource`, `_MAX_LISTED`), `core/framework/agent_loop/reminders.py`, and `core/framework/orchestrator/checkpoint_config.py`.
- **Target Module/Layer in Our Repo:** `orchestrator-working-memory-budget/SKILL.md` and `orchestrator-working-memory-budget/references/orchestrator-tax-and-context-budgets.md` (bounded fleet-snapshot budget caps at tool checkpoints), `spin-watchdog/SKILL.md` and `spin-watchdog/references/cliff-and-reset-contracts.md` (TTFT vs. mid-stream silence stall taxonomy and per-turn nudge caps), and `factory-orchestrator/SKILL.md` (pilot-one-slice-before-fanout calibration rule).
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/aden-hive/hive` -> `license.spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-11T20:06:10Z`). Permissive license; absorb patterns into prose invariants and stdlib verification rules with zero runtime dependency coupling.

### 12. PraisonAI (`MervinPraison/PraisonAI`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Redundant general-purpose Python multi-agent framework and messaging-bot suite (`MIT`, 9-package tiered runtime for Telegram/Discord/Slack/WhatsApp, `recovery=none`) duplicating our orchestration skills without adding novel mechanisms beyond stronger, more focused peers in this batch (`.audit/repo-profile.md` §§3, 5).

### 13. Open Multi-Agent (`open-multi-agent/open-multi-agent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Four crisp, production-grade orchestration, durability, security, and CI-eval mechanisms (not `ADOPT` directly because it is a Node.js 22+ TypeScript library `@open-multi-agent/core`, incompatible with our pure-stdlib Python stack):
  1. **Durable 3-Way Approval Gates as Execution State (Not Telemetry):** Exposes `{ action: 'allow' | 'deny' | 'suspend' }` at four exact boundaries (`onPlanReady`, `onApproval`, `onTaskDispatch`, `onToolCall`), storing an immutable primary approval record with first-wins resolution alongside the checkpoint snapshot so process restarts resume exact reviewed content without re-invoking the gate or losing decisions if telemetry drops.
  2. **Opt-In Hash-Chained Append-Only Run Event Journal with Tail Replay:** Records exact model-visible context blocks and context-strategy rewrites ("why did the model see this?") in a zero-overhead-when-off JSONL journal (`seq`, cryptographic hash chain, offline verifier, and post-checkpoint tail replay).
  3. **Monotonically Narrowing Hierarchical Egress Policy Intersection:** Intersects `orchestrator ∩ run ∩ agent` policies (`offline` strictly allowing only `localhost`/`127.0.0.0/8`/`::1` vs. normalized-origin `allowlist`), guaranteeing child scopes can only narrow parent egress and failing closed on an empty intersection.
  4. **Offline CI Eval Gate with Baseline Regression Diffing & JUnit Reports:** Separates scoring from gating via `--gate <policy.json>` and `--baseline <report.json>` plus deterministic scripted-model runs (zero network/API keys) for CI regression checks.
- **Where to Look:** `open-multi-agent/open-multi-agent` (`main`): `docs/durable-approvals.md` + `packages/core/src/approval/{durable.ts,suspend-after.ts}`, `docs/run-journal.md` + `packages/core/src/journal/{events.ts,hash.ts,jsonl-journal.ts,tail-replay.ts,verify.ts}`, `docs/egress-policy.md`, and `docs/evaluation-ci.md` + `packages/core/src/eval/{evalset.ts,gate.ts,runner.ts,report.ts}`.
- **Target Module/Layer in Our Repo:** `durable-agent-execution/SKILL.md` and `durable-agent-execution/scripts/check_durable_workflow.py` (durable approval-as-execution-state boundary checks and checkpoint+tail-replay journal invariants), `agentic-security-boundaries/SKILL.md` and `agentic-security-boundaries/scripts/check_agent_security.py` (monotonic egress policy intersection rule), `domain-oriented-observability/SKILL.md` (hash-chained run journal for context-rewrite provenance), and a future stdlib Python skill/prompt CI eval runner closing `.audit/repo-profile.md` §5 Gap 3.
- **License / Clean-Room Note:** Verified `MIT` (`gh api repos/open-multi-agent/open-multi-agent` -> `license.spdx_id: MIT`, `archived: false`, `pushed_at: 2026-12-24T09:19:52Z`). Permissive license; clean-room translate the data contracts and verification rules into pure-stdlib Python and Markdown.

### 14. Raven (`EverMind-AI/Raven`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete harness-evaluation, self-improvement, and credential-isolation patterns (not `ADOPT` because Raven is a sprawling pre-alpha `v0.1.0` super-agent product suite spanning Python, React Web/TUI, WhatsApp TS bridge, and EverOS):
  1. **Gate 0 Environment Health Precheck & Infra-Failure Handling Ladder:** Before scoring any benchmark trial, verifies sandbox boot, network health, and verifier output validity; automatically voids dirty-environment runs and classifies missing artifacts/timeouts via a strict ladder (`detect -> rerun <=2 -> fix infra -> record failure`) so infra noise never pollutes harness eval metrics.
  2. **Budget-Bounded Harness Self-Evolution Funnel with Anti-Overfitting Guards:** Structures iterative harness/skill improvements as a disciplined funnel: trajectory WHY diagnosis -> path-whitelisted candidate patch -> cheap screening -> `K=3` confirmation with fixed denominators & config fingerprint -> promotion through 3 gates -> final sealed holdout unseal for honest generalization measurement.
  3. **Stdlib-Only ACP Agent Launcher with Host Credential Inheritance:** Uses a zero-dependency `run.py` launcher per agent to render config templates while keeping OAuth tokens strictly in the host credential home (`RAVEN_HOME`) rather than materializing secrets into rendered agent config files.
- **Where to Look:** `EverMind-AI/Raven` (`main`): `evolver/README.md`, `docs/specs/self-evolution-loop-sop.md` (§0 Gate 0 and infra-failure ladder), `evolver/{orchestrator/,judge/,applier/,compressor/,tree/}`, `raven/eval_engine/`, `raven/token_wise/`, and `agents/README.md` (stdlib-only `run.py` launcher and credential inheritance).
- **Target Module/Layer in Our Repo:** `factory-postmortem-audit/SKILL.md` and `coding-agent-harness-engineering/SKILL.md` (Gate 0 environment validity check, infra-vs-agent failure attribution ladder, and K=3 + sealed-holdout skill/harness evaluation discipline directly closing `.audit/repo-profile.md` §5 Gap 3), `release-evidence-gate/SKILL.md` (fixed-denominator + config-fingerprint evidence checks), and `scripts/` / future MCP or ACP skill launcher (zero-dep stdlib credential-free config rendering).
- **License / Clean-Room Note:** Verified `Apache-2.0` (`gh api repos/EverMind-AI/Raven` -> `license.spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T14:45:23Z`). Fully compatible with our `Apache-2.0` license; absorb SOP/eval methodology and launcher invariants without taking on Raven's pre-alpha runtime stack.

### 15. Switch (`sandbox-quantum/switch`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** ChatOps teammate bridge for Slack/Teams/Discord/Telegram/Mattermost whose verified `LICENSE` is `Apache-2.0 + modified Commons Clause v1.0` (non-OSI commercial restriction, strictly disallowed for `ADOPT` per `.audit/repo-profile.md` §4), offering no transferable verification, sandboxing, or orchestration pattern beyond permissively licensed peers (`herdr`, `omnigent`, `open-multi-agent`).
