# Batch Evaluation Results: `04-personal-agent-runtimes`

- **Batch Name:** `04-personal-agent-runtimes`
- **Category:** `personal-agent-runtimes`
- **Total Projects Evaluated:** `14`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 8 | REJECT: 6`
- **Date (UTC):** `2026-12-31`
- **Baseline:** `.audit/repo-profile.md` (`matt-degraffenreid/agent-skills` v1.1.0 — zero-dep Python 3.11+ stdlib + portable Markdown skill catalog & static gates, Apache-2.0)

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| OpenClaw | `openclaw/openclaw` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb fixed 9-section compaction checkpoint schema and session-lineage `memory forget --dry-run` provenance model; reject TS chat-gateway suite. |
| Hermes | `NousResearch/hermes-agent` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb per-turn unattended approval-policy circuit breaker (`POLICY_STOP_KEY`) and asyncio SQLite WAL-blocking guard; reject full personal daemon. |
| AnythingLLM | `Mintplex-Labs/anything-llm` | `personal-agent-runtimes` | `REJECT` | `High` | Full-stack JS/Node desktop/server/browser-extension RAG product suite with no transferable zero-dep coding-harness or static-gate mechanism. |
| nanobot | `HKUDS/nanobot` | `personal-agent-runtimes` | `REJECT` | `Medium` | Lightweight Python chat-gateway/WebUI daemon whose compaction and workspace-boundary patterns are superseded by sibling `HKUDS/OpenHarness`, `openclaw/openclaw`, and `NousResearch/hermes-agent`. |
| CowAgent | `zhayujie/CowAgent` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb runtime Lethal-Trifecta outbound-confirmation gate (`external_content` × outbound tool/shell verb) and zero-LLM 40-case deterministic `privesc` regression suite. |
| Khoj | `khoj-ai/khoj` | `personal-agent-runtimes` | `REJECT` | `High` | Disallowed `AGPL-3.0` license for adoption, explicitly in maintenance mode per README, and a personal RAG second-brain suite with zero lifecycle hooks. |
| OpenJarvis | `open-jarvis/OpenJarvis` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb 4-condition × N-seed `SkillBenchmarkRunner` (`no_skills` vs `skills_on` A/B evals) and immutable `TaintSet` × `SINK_POLICY` tool-chain flow control. |
| Agent Zero | `agent0ai/agent-zero` | `personal-agent-runtimes` | `REJECT` | `High` | Docker/XFCE personal-computer agent with WebUI and dynamic module execution; its Python extension hooks are superseded by `HKUDS/OpenHarness`'s declarative typed hook schemas. |
| Eliza | `elizaOS/eliza` | `personal-agent-runtimes` | `REJECT` | `High` | Massive TypeScript/VibeStack/Dafny/Node-26 consumer personal-device OS monorepo (Android/Contacts/Phone/Wallet/social plugins) incompatible with our Python/Markdown skill catalog. |
| QM | `yc-software/qm` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb control-plane/sandbox inversion with signed capability-token `DENY_ALL_EGRESS` proxy and the anti-"band-aid `SKILL.md` prose" review rule. |
| OpenHarness (HKUDS) | `HKUDS/OpenHarness` | `personal-agent-runtimes` | `ABSORB` | `High` | Absorb 4-type priority-ordered declarative hook schema (10 lifecycle events), fail-closed `srt`/`bwrap` sandbox adapter, and real-API unfamiliar-repo multi-turn harness eval protocol. |
| Ouroboros (razzant) | `razzant/ouroboros` | `personal-agent-runtimes` | `ABSORB` | `Medium` | Absorb `stale_from_edit` preflight invalidation / immutable-receipt review governance and durable `stop_intent` latch surviving failed state writes. |
| AIlice | `myshell-ai/AIlice` | `personal-agent-runtimes` | `REJECT` | `High` | Stale general-purpose autonomous assistant (last pushed `2025-08-18`) with no lifecycle hooks or durable recovery, duplicating `orchestrator-working-memory-budget` without deterministic guards. |
| Talon | `thefalconry/talon` | `personal-agent-runtimes` | `ABSORB` | `Medium` | Absorb prompt-cache prefix-fingerprint / idle-TTL compaction economics, out-of-band single-use secret drop + inbound redaction, and boot-epoch-safe watchdog liveness checks. |

---

## Detailed Per-Project Evaluations

### 1. OpenClaw (`openclaw/openclaw`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Fixed 9-Section Compaction Checkpoint + Proactive Background/Idle Compaction:** Replaces ad-hoc conversation summaries with a deterministic ~6k-token checkpoint schema (`Goal`, `Pending asks` with message citations, `In progress`, `Next`, `Done`, `Decisions`, `Constraints` with sources, verbatim `Exact identifiers`, and `Unverified`), evicting oldest `Done` entries first on overflow while pre-computing checkpoints in the background before the 85% window ceiling or after idle cache expiry.
  2. **Session-Lineage Memory Provenance & Dry-Run Selective Forgetting:** Tags promoted memory entries and session imports with source-session lineage markers so `memory forget --session <id> --dry-run --json` enumerates exact `entryKeys`, `mixedLineageEntryKeys`, and `untargetableEntryKeys`, purges derived memories without deleting raw transcripts, and tombstones forgotten sessions against re-ingestion.
- **Where to Look:** `docs/concepts/compaction.md`, `docs/concepts/memory-provenance.md`, `docs/concepts/context-engine.md`, `src/context-engine/`, `src/hooks/policy.ts`.
- **Target Module/Layer in Our Repo:** `orchestrator-working-memory-budget/` (`SKILL.md`, `references/`, and `scripts/check_orchestration_budget.py` — codify the 9-section compaction checkpoint contract and verbatim-identifier preservation) and `mosan-core/SKILL.md` (add session-lineage provenance tags and tombstone-backed selective forget semantics to the SiLA/OSGM memory spec).
- **License / Clean-Room Note:** Verified `MIT` (`LICENSE`, pushed `2026-12-31`, TypeScript). Clean-room pattern adoption into Markdown specifications and pure-stdlib Python gates; zero TypeScript source copied.

### 2. Hermes (`NousResearch/hermes-agent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Per-Turn Unattended Approval-Policy Circuit Breaker:** Counts policy refusals scoped to `f"{session_key}#{turn}"` (so unattended cron/webhook sessions reset cleanly per turn instead of staying permanently tripped), and once denials hit threshold injects a `POLICY_STOP_KEY` directive instructing the model to stop retrying variations of the blocked operation while continuing unaffected work.
  2. **Toggleable Choke-Point Event-Loop SQLite Guard:** Wraps only the two storage choke points (`StoreHolder._read_ctx` and `_execute_write`) with zero overhead when off and `warn | raise | record` modes when enabled, catching synchronous SQLite reads/writes on an active `asyncio` loop before WAL `-shm` locks stall timers/liveness probes.
  3. **Targeted Harness Eval Suites:** Separates regression evals for closed-loop skill evolution (`evals/evo_skills`), compaction (`evals/compaction`), and prompt-footprint / cache-prefix discipline (`evals/prompt_footprint`, `evals/prefix_rediet`).
- **Where to Look:** `approval/policy_breaker.py`, `hermes_state_loop_guard.py`, `evals/evo_skills/`, `evals/compaction/`, `evals/prompt_footprint/`.
- **Target Module/Layer in Our Repo:** `spin-watchdog/SKILL.md` (add per-turn policy-denial circuit breaker complementing tool-error spin detection), `mosan-core/SKILL.md` and `durable-agent-execution/scripts/check_durable_workflow.py` (add sync-SQLite-on-event-loop guard invariant), and `coding-agent-harness-engineering/` (prompt-footprint and skill-evolution eval design).
- **License / Clean-Room Note:** `LICENSE` is `MIT` (GitHub API returns `NOASSERTION` solely due to an appended "Third-Party Credentials and Fork Notice" prohibiting reuse of Nous Research's Google Cloud OAuth Client ID; pushed `2026-12-31`, Python). Clean-room pattern absorption only; zero credentials or code copied.

### 3. AnythingLLM (`Mintplex-Labs/anything-llm`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Full-stack JavaScript/Node desktop, server, and browser-extension RAG/vector-DB chat suite (`frontend/`, `server/`, `collector/`, `embed/`, `browser-extension/`, `MIT`) that duplicates bloated UI product scope with no transferable coding-agent harness or static-verification mechanism for `.audit/repo-profile.md`.

### 4. nanobot (`HKUDS/nanobot`)
- **Verdict:** `REJECT`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Lightweight Python (`MIT`, pushed `2026-12-31`) multi-channel chat-gateway/WebUI daemon whose `context_governance.py` compaction and `workspace_policy.py` boundary hints are redundant with cleaner, more complete abstractions verified in sibling `HKUDS/OpenHarness`, `openclaw/openclaw`, and `NousResearch/hermes-agent` (per `.audit/repo-profile.md` non-duplication lens).

### 5. CowAgent (`zhayujie/CowAgent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Lethal-Trifecta Runtime Outbound Confirmation Gate:** Combines a conversation-scoped flag ("has this session ingested untrusted external content?") with an outbound-sink classifier covering writing MCP verbs (`send_email`, `create_issue`) and network-sending shell commands (`curl`, `wget`, `ssh`, `nc`, `git push`, PowerShell `iwr`/`irm`); when both hold, the call is blocked pending a single-use human confirmation (reducing AgentDojo v1.2 attack success from 24.3% → 9.7% with marking → 1.5% with outbound confirmation).
  2. **Zero-LLM Deterministic Privilege-Escalation Eval Corpus:** 40 community-sourced privilege-escalation cases exercised directly against real permission/sandbox code with **zero LLM calls**, scoring layered defenses deterministically (33 → 15 → 9 → 4 → 0/40 bypassed).
- **Where to Look:** `agent/security/outbound.py`, `agent/security/external_content.py`, `eval/README.md`, `eval/privesc/cases.py`, `eval/privesc/harness.py`, `eval/privesc/run.py`.
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/` (`SKILL.md`, `references/agentic-security-and-threat-models.md`, `scripts/check_agent_security.py` — operationalize Lethal Trifecta enforcement as an external-taint × outbound-verb gate and add a zero-LLM deterministic privesc fixture suite under `tests/`).
- **License / Clean-Room Note:** Verified `MIT` (`LICENSE`, pushed `2026-12-31`, Python). Clean-room adoption of the outbound-gate specification and deterministic privesc eval structure into stdlib Python/Markdown; zero code copied.

### 6. Khoj (`khoj-ai/khoj`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Disallowed `AGPL-3.0` license for adoption (violating `.audit/repo-profile.md` §4), explicitly declared in **maintenance mode** in its README, and built as a personal RAG second-brain suite (Obsidian/Emacs/web/WhatsApp) with zero lifecycle hooks or transferable coding-harness patterns.

### 7. OpenJarvis (`open-jarvis/OpenJarvis`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Controlled Multi-Seed Skill A/B Benchmark Runner:** `SkillBenchmarkRunner` executes a 4-condition (`no_skills`, `skills_on`, `skills_optimized_dspy`, `skills_optimized_gepa`) × N-seed × M-task sweep outputting per-seed pass rates, mean/stddev, and per-task boolean pass vectors—directly measuring whether a `SKILL.md` improves real task completion over a `no_skills` baseline alongside multi-axis latency/throughput/energy telemetry (`bench/`).
  2. **Immutable Tool-Chain Taint Tracking (`TaintSet` × `SINK_POLICY`):** Attaches frozen taint labels (`PII`, `SECRET`, `USER_PRIVATE`, `EXTERNAL`) via regex/source detectors and enforces a per-tool `SINK_POLICY` map blocking tainted payloads from reaching outbound or staging sinks (`web_search`, `http_request`, `channel_send`, `code_interpreter`, `file_write`).
- **Where to Look:** `src/openjarvis/evals/skill_benchmark.py`, `src/openjarvis/security/taint.py`, `src/openjarvis/bench/energy.py`, `src/openjarvis/bench/latency.py`, `src/openjarvis/bench/throughput.py`, `docs/architecture/security.md`, `docs/architecture/skills.md`.
- **Target Module/Layer in Our Repo:** New live skill-evaluation harness under `scripts/` / `tests/` (directly closes `.audit/repo-profile.md` §5 gap: "No Live Agent/Skill Evals" via `no_skills` vs `skills_on` multi-seed scoring), `agentic-security-boundaries/scripts/check_agent_security.py` (adds taint-label × sink-policy verification), and `mechanical-sympathy-and-performance-invariants/` (multi-axis eval metrics).
- **License / Clean-Room Note:** Verified `Apache-2.0` (`LICENSE`, matches our repo license; pushed `2026-12-31`, Python). Clean-room pattern adoption into zero-dep stdlib Python/Markdown without pulling in Ollama, Rust, or desktop GUI dependencies.

### 8. Agent Zero (`agent0ai/agent-zero`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Docker/XFCE personal-computer agent suite (`MIT` in `LICENSE`, GitHub API `NOASSERTION` due to header contact lines; pushed `2026-12-31`) coupled to WebUI and dynamic Python module loading (`helpers/modules.py`, a root cause in its own `security-review/LEDGER.md`); its directory-based Python hooks (`extensions/python/`) are superseded by `HKUDS/OpenHarness`'s declarative typed hook schemas.

### 9. Eliza (`elizaOS/eliza`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Massive TypeScript/VibeStack/Dafny/Node-26 consumer personal-device OS monorepo (`MIT`, pushed `2026-12-26`; Android Keystore, Capacitor, Contacts/Phone/Wallet/Discord/X specs in `spec/`) totally misaligned with our zero-dep Python/Markdown skill catalog in `.audit/repo-profile.md`.

### 10. QM (`yc-software/qm`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Control-Plane / Sandbox Inversion + Signed Capability-Token Egress Proxy:** Keeps durable state (sessions, memory, credentials, work queue) in a headless control plane while treating sandboxes as disposable resources the agent reaches into; routes sandbox egress through a proxy verifying signed `EGRESS_PROXY_AUD` capability tokens against `DENY_ALL_EGRESS`, private-network/never-allowed-host blocks, and a structured `EgressAuditSink`.
  2. **Anti-"Band-Aid Skill Text" Governance Rule:** Explicitly forbids patching deterministic tool/broker bugs with English prose rules in `SKILL.md` or prompts ("holds only while the model reads and obeys it"), requiring fixes at the deterministic tool/broker boundary instead.
  3. **Pre-Execution Sandbox Review Gate & Secret Masking:** Deterministic screening (`review-gate.ts`, `security-screener.ts`, `secret-masking.ts`) at the sandbox/control-plane boundary.
- **Where to Look:** `src/egress-authz-main.ts`, `src/resolution/egress-policy.ts`, `src/auth/capability-token.ts`, `src/sandbox/review-gate.ts`, `src/security/secret-masking.ts`, `src/security/security-screener.ts`, `docs/SPEC.md` (§ "Band-aid fixes").
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/` (`SKILL.md`, `references/agentic-security-and-threat-models.md` — add control-plane/sandbox separation and capability-token egress-proxy architecture), `coding-agent-harness-engineering/` & `adversarial-diff-review/lenses/deliverable-gates.md` (codify the anti-band-aid-prose rule against masking tool bugs with `SKILL.md` text), and `durable-agent-execution/` (decouple durable state from ephemeral sandboxes).
- **License / Clean-Room Note:** Verified `MIT` (`LICENSE`, pushed `2026-12-31`, TypeScript). Clean-room architectural adoption into Markdown/Python; zero TypeScript code copied.

### 11. OpenHarness (HKUDS) (`HKUDS/OpenHarness`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **4-Type Priority-Ordered Declarative Hook Schema & 10-Event Lifecycle:** Models hooks cleanly as `command | prompt | http | agent` definitions carrying `matcher`, `timeout_seconds`, `block_on_failure`, and numeric `priority` (ties preserve registration order) across 10 canonical lifecycle events (`session_start/end`, `pre/post_compact`, `pre/post_tool_use`, `user_prompt_submit`, `notification`, `stop`, `subagent_stop`).
  2. **Fail-Closed OS Sandbox Adapter (`srt` / `bubblewrap`):** Compiles declarative `network` (`allowedDomains`/`deniedDomains`) and `filesystem` (`allowRead`/`denyRead`/`allowWrite`/`denyWrite`) policies into `srt` runtime configs with explicit `fail_if_unavailable=True` and platform-capability detection.
  3. **Real-API Unfamiliar-Repo Multi-Turn Harness Eval Protocol:** Validates skills + hooks + sandbox together on a fresh cloned external repo across 2+ turns, asserting actual tool-call traces and filesystem effects rather than model prose, while classifying missing sandbox runtimes as setup failures rather than regressions.
- **Where to Look:** `src/openharness/hooks/schemas.py`, `src/openharness/hooks/events.py`, `src/openharness/hooks/executor.py`, `src/openharness/hooks/hot_reload.py`, `src/openharness/sandbox/adapter.py`, `src/openharness/sandbox/path_validator.py`, `.claude/skills/harness-eval/SKILL.md`.
- **Target Module/Layer in Our Repo:** `plugins/` & `scripts/generate_plugins.py` (directly closes `.audit/repo-profile.md` §5 gap: "No Host Hooks" by generating standardized declarative `hooks.json` wrappers around our 27 static gates), `coding-agent-harness-engineering/` (`SKILL.md` & `scripts/audit_harness.py` — adopt 4-type hook taxonomy and fail-closed sandbox policy schema), and `release-evidence-gate/SKILL.md` (unfamiliar-repo multi-turn tool-trace verification protocol).
- **License / Clean-Room Note:** Verified `MIT` (`LICENSE`, pushed `2026-11-23`, Python). Clean-room adoption into pure-stdlib Python/Markdown (replacing Pydantic models with stdlib `dataclasses` + JSON schema validation); zero code copied.

### 12. Ouroboros (razzant) (`razzant/ouroboros`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Stale-On-Edit Preflight & Immutable-Receipt Review Governance:** Runs free deterministic checks and receipt-backed test preflight before separate-context panel review; any subsequent worktree mutation automatically marks the preflight `stale_from_edit`, and review findings are immutable facts (an author/continuation cannot rewrite `FAIL`, missing source, or unperformed checks as `PASS`).
  2. **Durable `stop_intent` Latch Surviving Failed State Writes:** Combines an in-memory `_STOP_LATCH` with a persisted `stop_intent` field stored beside (never instead of) the main state flag so an operator Stop outlives partial/failed state writes until an explicit owner-sourced start clears both.
- **Where to Look:** `docs/CHECKLISTS.md`, `CONTRIBUTING.md`, `supervisor/evolution_lifecycle.py`.
- **Target Module/Layer in Our Repo:** `adversarial-diff-review/SKILL.md` & `release-evidence-gate/SKILL.md` (add `stale_from_edit` invalidation and immutable-receipt rules preventing rubber-stamped continuations), and `durable-agent-execution/` & `factory-orchestrator/SKILL.md` (add durable `stop_intent` latch invariant for autonomous loops).
- **License / Clean-Room Note:** Verified `MIT` (`LICENSE`, pushed `2026-12-31`, Python). Clean-room adoption of review-staleness and durable-stop invariants; zero code copied.

### 13. AIlice (`myshell-ai/AIlice`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Stale general-purpose autonomous voice/research assistant (`MIT`, last pushed `2025-08-18`, >16 months inactive) with no lifecycle hooks or durable recovery (`Autonomy/Recovery: bounded/none`); its dynamic IACT sub-agent prompt tree duplicates `orchestrator-working-memory-budget` without deterministic guardrails.

### 14. Talon (`thefalconry/talon`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Prompt-Cache Prefix-Fingerprint & Idle-TTL Compaction Economics:** Recognizes that compacting solely on context-window size misses prompt-cache expiration economics; tracks `cache.first_request.{hit,miss}`, `cache.session_start.*`, and deterministic tool-set/system-prefix byte fingerprints to prove cross-session prefix cache sharing and trigger compaction when an idle session goes cold.
  2. **Out-of-Band Single-Use Secret Drop + Conservative Pre-Persistence Redaction:** Keeps secrets completely out of prompts, transcripts, and DBs via a 15-minute single-use paste link (`mode 600` atomic write) paired with pre-persistence credential redaction (`[REDACTED:<kind>]` covering stored secrets, PEM keys, API keys, tokens, passwords/PINs without false-positiving prose).
  3. **Boot-Epoch-Aware Pidfile Watchdog with Intentional-Stop Marker:** Ignores pidfiles written before last machine boot (preventing PID-reuse false positives), respects intentional stop markers, and requires 3 consecutive misses spanning ≥2 minutes before restarting.
- **Where to Look:** `docs/cache-economics.md`, `docs/secret-drop.md`, `docs/watchdog.md`.
- **Target Module/Layer in Our Repo:** `orchestrator-working-memory-budget/` (add prompt-cache prefix-stability fingerprint & cold-TTL compaction trigger alongside token budgets), `agentic-security-boundaries/` (add out-of-band secret-drop and pre-persistence inbound redaction patterns), and `factory-orchestrator/SKILL.md` / `spin-watchdog/SKILL.md` (add boot-epoch-safe stale-PID and intentional-stop liveness rules).
- **License / Clean-Room Note:** Verified `Apache-2.0` (`LICENSE`, matches our repo license; pushed `2026-12-31`, TypeScript). Clean-room pattern adoption into Markdown/Python; zero TypeScript code copied.
