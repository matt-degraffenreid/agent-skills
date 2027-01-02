# Batch Audit Results: `06-multi-agent-p2`

- **Batch Name:** `06-multi-agent-p2`
- **Category:** `multi-agent`
- **Total Projects Evaluated:** `14`
- **Verdict Breakdown:** `ADOPT: 1 | ABSORB: 7 | REJECT: 6`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| Orkas | `Orkas-AI/Orkas` | `multi-agent` | `REJECT` | `High` | Electron desktop AI team suite (16 office/media personas) duplicating our existing durability, budget, and watchdog skills. |
| AG2 | `ag2ai/ag2` | `multi-agent` | `REJECT` | `High` | Heavy conversational Python agent SDK ("AgentOS") incompatible with our pure-stdlib catalog and redundant with existing orchestration skills. |
| HarnessRouter | `HarnessRouter/harnessrouter` | `multi-agent` | `ABSORB` | `High` | Heavy Docker server to adopt, but contains a pure-stdlib Linux BPF seccomp egress blocker (`runner/no_network.py`) and UHP conformance suite worth absorbing. |
| Agent Teams AI | `777genius/agent-teams-ai` | `multi-agent` | `REJECT` | `High` | Copyleft `AGPL-3.0` license (disallowed for `ADOPT`) and bloated Electron desktop kanban shell duplicating existing orchestration and review skills. |
| zeroshot | `the-open-engine/zeroshot` | `multi-agent` | `ADOPT` | `High` | MIT-licensed standalone Rust CLI executing statically verified typed cyclic graphs with finite-enum verdicts and zero-token script gates around existing agent CLIs. |
| Desplega Agent Swarm | `desplega-ai/agent-swarm` | `multi-agent` | `ABSORB` | `Medium` | Heavy company-OS server suite, but its stateless-hook cardinality-aware tool-loop detector and fail-open once-per-task context-pressure nudge fill hook/watchdog gaps. |
| CUGA | `cuga-project/cuga-agent` | `multi-agent` | `ABSORB` | `High` | LangGraph enterprise framework unsuitable for adoption, but its unified function-calling-through-sandbox pipeline and ToolGuard policy enactment model are cleanly transferable. |
| fractal | `plasma-ai/fractal` | `multi-agent` | `ABSORB` | `High` | Unsandboxed `--yolo` TUI runner unsuitable for adoption, but its normalized SQLite recursive node/run/iter/step budget schema and `fcntl`-locked worktree provisioning are high-value patterns. |
| Claudexor | `razzant/claudexor` | `multi-agent` | `ABSORB` | `High` | Large TypeScript control plane with retired OS confinement, but its sealed review severity envelope, honest non-zero unknown cost provenance, and cross-family arbitration sharpen our review/orchestrator skills. |
| Microsoft Agent Framework | `microsoft/agent-framework` | `multi-agent` | `REJECT` | `High` | Large Python/.NET/Go enterprise SDK (45+ cloud connector packages) duplicating declarative workflow and checkpointing patterns already in our durable-execution and sharding skills. |
| AgentRL | `THUDM/AgentRL` | `multi-agent` | `REJECT` | `High` | Ray-based distributed GPU reinforcement-learning training suite (async GRPO); wrong domain for a portable Markdown skill catalog and static verification repo. |
| GraphCode | `scgopi/GraphCode` | `multi-agent` | `ABSORB` | `Medium` | macOS-only Swift canvas (live license verified MIT, not FSL), but its 4-type loop termination taxonomy, `--unattended` fail-closed mode, and forward-compatible NDJSON event contract transfer cleanly. |
| Hub | `icons8/hub` | `multi-agent` | `ABSORB` | `High` | Apache-2.0 Python 3.12+ pure-stdlib codebase (exact stack/license match) packing executable PreToolUse hooks (`spec_guard`, `critic_guard`, `rm_guard`), before/after journal-replay evals, and locked git worktrees. |
| Agent Barn | `aai-labs/agent-barn` | `multi-agent` | `REJECT` | `High` | Kubernetes/Helm enterprise chat-coworker control plane (Slack/Teams/Jira/Confluence) misaligned with a local zero-dep Markdown skill and static-gate repository. |

---

## Detailed Per-Project Evaluations

### 1. Orkas (`Orkas-AI/Orkas`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Bloated `MIT`-licensed JavaScript/Electron consumer desktop product suite (`macOS`/`Windows` installer bundling 16 office, video, slide, and e-commerce personas); its Commander planning, session checkpoints, tool-round budgets, and idle watchdogs duplicate `durable-agent-execution`, `orchestrator-working-memory-budget`, and `spin-watchdog` in `.audit/repo-profile.md` without offering a lightweight stdlib or CLI mechanism.

### 2. AG2 (`ag2ai/ag2`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Heavy `Apache-2.0` Python conversational multi-agent SDK ("AgentOS", AutoGen continuation, `pyproject.toml`/`uv.lock` dependency tree) that violates `.audit/repo-profile.md`'s zero-dependency stdlib constraint and duplicates multi-agent coordination and boundary rules already captured in `orchestrator-working-memory-budget`, `agent-authoring`, and `factory-orchestrator`.

### 3. HarnessRouter (`HarnessRouter/harnessrouter`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two self-contained mechanisms stand out while leaving the heavy 12 GB Docker/root-entrypoint gateway behind: (1) a **zero-dependency pure-stdlib Linux `x86_64`/`aarch64` classic-BPF `seccomp` egress blocker** that sets `PR_SET_NO_NEW_PRIVS`, denies every non-`AF_UNIX` `socket(2)` with `EACCES` (blocking TCP/UDP/DNS/loopback relays), blocks `io_uring`, `ptrace`, `process_vm_readv`/`writev`, and `pidfd_open`/`pidfd_getfd`, kills foreign ABIs, and ships a `--check` self-test; and (2) the **Unified Harness Protocol (UHP) black-box HTTP conformance suite** (`core`/`extended`/`full` tiers, bundled schema validation, machine-readable JSON reports, and fail-closed missing-schema erroring).
- **Where to Look:** `runner/no_network.py` (pure-stdlib BPF seccomp wrapper and `--check` probe), `protocol/conformance/README.md`, `protocol/conformance/uhp_conformance/`, and `protocol/schema/`.
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries` (`references/agentic-security-and-threat-models.md` and a future optional stdlib egress-sandbox helper closing the Gap #1 sandbox/egress firewall void) and `scripts/validate_skills.py` / `coding-agent-harness-engineering` (tiered conformance-report structure for multi-harness plugin validation).
- **License / Clean-Room Note:** Verified `Apache-2.0` (GitHub API + `LICENSE` + `NOTICE`, active `2026-12-31`), fully compatible with our `Apache-2.0` repository (retain attribution/NOTICE if any code is adapted; clean-room reimplementation of the BPF filter design and conformance pattern is also straightforward).

### 4. Agent Teams AI (`777genius/agent-teams-ai`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Live `LICENSE` is copyleft `AGPL-3.0` (catalog listed `open-source`, violating the Apache-2.0 `ADOPT` rule in `.audit/repo-profile.md`), and the project is a bloated TypeScript/Electron desktop kanban app whose team-messaging and review shell duplicates `factory-orchestrator`, `po-sm-sharding`, and `adversarial-diff-review`.

### 5. zeroshot (`the-open-engine/zeroshot`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI (`zeroshot`, installable via npm `@the-open-engine-company/zeroshot` or PyPI `the-open-engine-zeroshot`) executing declarative typed JSON directed cyclic graphs (`*.graph.json`) paired with separate per-node agent/model runtime plans (`runtime.json`), zero-token shell `script` steps (wrapping our 27 Python stdlib static verification gates directly as deterministic graph nodes), and `--validate-only` static pre-flight checking.
- **License & Stack Compatibility:** Verified `MIT` in live GitHub API and root `LICENSE` (catalog listed `unknown`/`unspecified`), fully compatible with `Apache-2.0`. Compiled Rust engine (`crates/`) distributed as an external standalone CLI binary—introduces zero Python runtime dependencies into our pure-stdlib core, runs locally on existing CLI logins (Claude Code, Codex, Copilot CLI, Pi, [redacted-ide], OpenCode, Hermes), and emits zero telemetry.
- **What It Replaces or Adds in Our Repo:** Directly closes Gap #1 in `.audit/repo-profile.md` (all 10 `autonomous-sdlc-skills`—`factory-orchestrator`, `po-sm-sharding`, `dev-station`, `qa-station`, `release-evidence-gate`, etc.—are currently prose-only with no live graph runner). Adds pre-token static graph verification (`ProductionGraphVerifier` -> `CompiledGraphIr` with proven `StructuralBounds` catching payload-type mismatches, unreachable branches, and unbounded loops/concurrency before any model call), declared finite-enum `verifier` verdicts routed by a deterministic state reducer (preventing agents from persuading themselves past review gates), idempotent `apply`/`dryRun` admission, SQLite durable checkpointing, and cross-vendor parallel review + bounded repair cycles.
- **Adoption Risk:** Fast-evolving Rust protocol (`openengine.graph.full/v1`); requires authoring and maintaining companion `*.graph.json` + `runtime.json` templates mapped to our `autonomous-sdlc-skills` and `tickets.toml` slices; relies on the underlying CLI harness or configured runtime environment for OS-level sandboxing.
- **Evidence Checked:** `LICENSE`, `README.md`, `docs/concepts/execution.md`, `docs/reference/cluster/graph.md`, `docs/reference/cluster/admission.md`, `crates/openengine-cluster-protocol/src/` (`graph.rs`, `admission.rs`, `guard_truth.rs`, `lifecycle.rs`), and `.claude-plugin/marketplace.json`.

### 6. Desplega Agent Swarm (`desplega-ai/agent-swarm`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** While the full TypeScript/Bun company-OS stack (Slack/Linear/Jira/GitLab/email/Docker/UI) is too heavy to adopt, two portable hook mechanisms are directly valuable: (1) **stateless-hook sliding-window tool-loop detection with cardinality-aware thresholds**—persisting compact `(toolName, argsHash, timestamp, isLowCardinality)` records across short-lived hook process invocations and applying higher warning/critical thresholds to legitimate low-cardinality file edits versus repetitive/ping-pong tool calls; and (2) a **fail-open, atomic once-per-task context-pressure nudge** (`claimContextBoundNote` via atomic marker rename driven by `input + cache_read + cache_write` tokens) that injects a bounded-turn reminder via `PostToolUse` without ever throwing or blocking tool execution.
- **Where to Look:** `src/hooks/tool-loop-detection.ts` (and `src/hooks/tool-loop-detection.test.ts`), `src/hooks/context-bound-note.ts`, and `BUSINESS_USE.md` (act vs. assert event-invariant flow classification).
- **Target Module/Layer in Our Repo:** `spin-watchdog` (`SKILL.md` and `references/cliff-and-reset-contracts.md`—adding cardinality-aware ping-pong/repeat hook detection alongside transcript cliff budgets) and `orchestrator-working-memory-budget` (future executable `PostToolUse` context-pressure hook closing Gap #2 and Gap #4).
- **License / Clean-Room Note:** Verified `MIT` in GitHub API and root `LICENSE` (`BUSINESS_USE.md` documents runtime flow instrumentation, not license terms); Apache-2.0 compatible for clean adaptation into pure-stdlib Python hooks.

### 7. CUGA (`cuga-project/cuga-agent`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** CUGA itself is a heavy LangGraph/LangChain Python enterprise runtime unsuitable for `ADOPT`, but two architectural patterns directly strengthen our security and harness layers: (1) **Function-Calling-Through-Sandbox unification**—translating native model `tool_calls` into a single internal Python block executed inside the existing CodeAct sandbox (`plan_tool_calls` -> sandbox -> `replies_from_execution`) so *every* tool call traverses one choke point for approval, pre-execute `VERIFY` gating, variable retention, output trimming, timeout, and budget accounting instead of duplicating policy logic across two runners; and (2) **Structured Policy Enactment & ToolGuard runtime checks** separating typed `PolicyDecisionStage`, `PolicyDecisionOutcome`, and `PolicyActionType` records with structured observability hooks (`checks_policies`, `policy_decided`, `policy_failed`).
- **Where to Look:** `docs/design/fc-through-sandbox.md`, `src/cuga/backend/cuga_graph/policy/enactment.py`, `src/cuga/backend/cuga_graph/policy/models.py`, `src/cuga/backend/cuga_graph/policy/tool_guard/tool_guard_runtime.py`, and `src/cuga/backend/tools_env/code_sandbox/sandbox.py`.
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries` (`SKILL.md`, `references/agentic-security-and-threat-models.md`, and `scripts/check_agent_security.py`—single-choke-point policy enactment invariant), `coding-agent-harness-engineering`, and `domain-oriented-observability` (typed policy-decision probe events).
- **License / Clean-Room Note:** Verified `Apache-2.0` (GitHub API + `LICENSE` + `NOTICE`, IBM/community maintained); fully compatible with our `Apache-2.0` repo.

### 8. fractal (`plasma-ai/fractal`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Adopting `fractal` as a runtime is undesirable because it runs child CLIs in permissive `--yolo`/`bypassPermissions`/`danger-full-access` modes with only branch isolation (not OS sandboxing) and depends on `plasma-wiki`/`textual`/`typer`/`jinja2`. However, two compact Python mechanisms are ideal to absorb: (1) a **normalized 4-table SQLite recursive-execution schema** (`nodes` carrying hard `max_cost`, `max_depth`, `max_children`, `max_descendants` caps; `runs` with `parent_run_id` FK; `iters`; and `steps` recording `agent`, `model`, `effort`) that enforces tree-wide fan-out and spend ceilings deterministically; and (2) **`fcntl`-locked per-node `git worktree` and merge-lock coordination** (`LOCK_FILE`, `MERGE_LOCK_FILE`, exclude/ignore seeding) that serializes concurrent git mutations across sibling workers.
- **Where to Look:** `fractal/core/schema.sql`, `fractal/core/worktree.py`, `fractal/core/loop.py`, and `fractal/core/cost.py`.
- **Target Module/Layer in Our Repo:** `orchestrator-working-memory-budget` (`references/orchestrator-tax-and-context-budgets.md` and `scripts/check_orchestration_budget.py` `ORC01`/`ORC02`/`ORC03`—adding `max_children`/`max_descendants` tree caps and worktree lock invariants), `factory-orchestrator` §4 (DAG fan-in merge locking), and `durable-agent-execution`.
- **License / Clean-Room Note:** Verified `Apache-2.0` (`pyproject.toml` and GitHub API, active `2026-12-26`); fully compatible with our `Apache-2.0` repo.

### 9. Claudexor (`razzant/claudexor`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Claudexor is a 30-package TypeScript monorepo whose own `docs/DELEGATED_CONFINEMENT.md` confirms it retired outer OS filesystem confinement (`external_sandbox_full`), making it unsuitable to adopt as a sandbox or runtime. Three tightly engineered contracts, however, directly address gaps in our review and orchestrator skills: (1) **Sealed Review Decision Envelope** defining closed severity enums (`BLOCK`, `FIX_FIRST`, `WARN`, `NIT`, `OUT_OF_SCOPE`, `INSUFFICIENT_EVIDENCE`, `NEEDS_HUMAN`) and category enums with explicit blocking-severity sets and malformed-finding counters; (2) **Honest Cost-Evidence Provenance** that never coerces unknown spend to `$0` (`knowledge: "unknown"`, `billing: "unknown"`, `estimatedUsd: null`, `provenance: [...]`) paired with quota-window/cooldown ledgers; and (3) **Cross-Family Best-of-N Arbitration & Pre-Apply Patch Gates** where write turns land as inspectable patches/manifests checked against protected-path risk policies before apply.
- **Where to Look:** `packages/review/src/sealedReviewEnvelope.ts`, `packages/budget/src/cost-evidence.ts`, `packages/budget/src/ledger-cooldown.ts`, `packages/budget/src/quota-windows.ts`, `packages/arbitration/src/arbitration.ts`, and `packages/policy/src/policy.ts` (`risk.ts`).
- **Target Module/Layer in Our Repo:** `adversarial-diff-review`, `adversarial-artifact-review`, `qa-station`, and `release-evidence-gate` (closed severity/evidence schema including `INSUFFICIENT_EVIDENCE`), plus `factory-orchestrator` §2 (honest unknown-cost/quota provenance) and `factory-postmortem-audit`.
- **License / Clean-Room Note:** Verified `MIT` (GitHub API and `LICENSE`, active `2026-12-31`); fully compatible with our `Apache-2.0` repo for clean-room porting into Markdown rubrics and stdlib Python validators.

### 10. Microsoft Agent Framework (`microsoft/agent-framework`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Heavy multi-language enterprise SDK (`MIT`, Python/.NET/Go with 45+ vendor connector packages in `python/packages/` converging AutoGen and Semantic Kernel); its YAML workflow samples (`declarative-agents/workflow-samples/`) and framework-coupled graph checkpointing duplicate workflow and durability patterns already captured in `durable-agent-execution` and `po-sm-sharding` without offering a lightweight stdlib-compatible tool or novel mechanism for `.audit/repo-profile.md`'s gaps.

### 11. AgentRL (`THUDM/AgentRL`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Wrong domain/ecosystem (`MIT`, Ray-based multi-turn GPU reinforcement-learning training framework with async GRPO trainers, placement groups, and rollout/actor workers); `agent-skills` is a portable Markdown skill catalog and pure-stdlib static verifier that does not train model weights.

### 12. GraphCode (`scgopi/GraphCode`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** GraphCode is a macOS-only Swift/Tuist desktop canvas + `launchd` daemon + Bun `NodRuntime` (unsuitable for cross-platform `ADOPT`), but two sharp orchestration contracts in its runtime protocol are worth absorbing: (1) a **4-type loop termination taxonomy** classifying every agent loop by its stopping contract (`turn` = human check, `goal` = shell predicate exit 0 or goal file, `timed` = in-session cadence, `composite` = sub-graph) paired with explicit `--unattended` fail-closed permission denial (`permissionUnavailable`) and fresh-only `--inherit` briefing injection (never re-injected on `--resume`); and (2) a **forward-compatible flat NDJSON event wire protocol** (`type` + flat fields, unknown fields ignored, unknown event types decoded as `unknown` and skipped, bumping `v` only on breaking misreads).
- **Where to Look:** `README.md` (loop taxonomy table), `NodRuntime/PROTOCOL.md` (launch flags, `--unattended`, `--inherit`, NDJSON schema evolution), and `MailroomKit/Sources/Mailroom.swift`.
- **Target Module/Layer in Our Repo:** `po-sm-sharding` (`references/tickets-schema-and-dag.md`—explicit loop-termination types per shard), `factory-orchestrator` §3 (fresh-only brief inheritance vs. warm resume), and `durable-agent-execution` (`references/wal-replay-and-idempotency.md`—additive NDJSON WAL forward-compatibility rules).
- **License / Clean-Room Note:** Live GitHub API, root `LICENSE`, `GraphcodeKit/LICENSE`, and `graphcode-cli/LICENSE` all verify pure **`MIT`** license (catalog metadata `restricted (FSL-1.1-MIT)` is stale as of `2026-12-31`); Apache-2.0 compatible for clean-room concept absorption regardless.

### 13. Hub (`icons8/hub`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Built in **Python 3.12+ standard library ONLY** under `Apache-2.0`—an exact stack and license match to `agent-skills`. While the full self-updating browser/Telegram session daemon (`install.sh`, `bypassPermissions` sessions) is too opinionated as a personal fleet app to `ADOPT` directly into this repo, four concrete pure-stdlib subsystems directly close Gaps #2, #3, #4, and #1 in `.audit/repo-profile.md`: (1) **Fail-closed PreToolUse host hooks** (`spec_guard.py` locking edits to the spec file via a live `spec-mode.json` projection until approved; `critic_guard.py` confining read-only critic sessions strictly to `Read`/`Grep`/`Glob` within an explicit `criticscope` allowlist; `rm_guard.py` using stdlib `shlex` to refuse destructive recursive deletes of live state dirs with self-correcting hints; mirrored onto Codex via `deny_hint.py`); (2) **Before/After journal-replay skill & prompt evals** (`evals/run.py` spinning up temporary git worktrees on `--before REV` and `--after REV`, replaying real `cut_seq` or synthetic `events` histories across `--trials K` against real Claude/Codex sessions, and asserting on post-cut journal facts); (3) **Hardened multi-instance `git worktree` provisioning** (`hosts/worktree.py` using per-repo file locks, `git worktree lock --reason` to stop external `git worktree prune` from nuking sleeping executors, and instance namespacing); and (4) **Event-journal SSOT + declarative state-machine reducer + regression-first event-replay testing** (`core/journal.py`, `core/reducer.py`, `CLAUDE.md`).
- **Where to Look:** `hooks/spec_guard.py`, `hooks/critic_guard.py`, `hooks/rm_guard.py`, `hooks/deny_hint.py`, `evals/run.py`, `evals/driver.py`, `evals/engines_matrix.py`, `hosts/worktree.py`, `core/journal.py`, `core/reducer.py`, `core/criticscope.py`, `core/specmode.py`, and `CLAUDE.md`.
- **Target Module/Layer in Our Repo:** Closes three top repo gaps directly—(a) new executable `hooks.json` + stdlib hook guards for `spec-driven-design`/`sdd-execution-kickoff` (`spec_guard`), `adversarial-diff-review`/`qa-station` (`critic_guard`), and `agentic-security-boundaries` (`rm_guard`); (b) new pure-stdlib before/after skill/prompt regression eval runner under `scripts/` & `tests/`; (c) hardened worktree locking and event-replay verification in `orchestrator-working-memory-budget`, `factory-orchestrator`, and `durable-agent-execution`.
- **License / Clean-Room Note:** Verified `Apache-2.0` (GitHub API, `LICENSE`, `NOTICE`, active `2026-12-31`), identical to our `Apache-2.0` license and Python 3.12+ pure-stdlib constraint (preserve `NOTICE`/attribution if adapting code directly).

### 14. Agent Barn (`aai-labs/agent-barn`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Heavy `Apache-2.0` Kubernetes/Helm enterprise chat-coworker control plane (`k8s/`, `helm/`, `api/`, `web/`, `workers/` wiring OpenClaw/Hermes to Slack, Teams, Telegram, Discord, Jira, and Confluence); wrong infrastructure tier and bloated product suite with no lightweight stdlib/CLI pattern closing the gaps in `.audit/repo-profile.md`.
