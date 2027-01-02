# Batch Evaluation Results: `12-libraries-sdks`

- **Batch Name:** `12-libraries-sdks`
- **Category:** `libraries-sdks`
- **Total Projects Evaluated:** `15`
- **Verdict Breakdown:** `ADOPT: 2 | ABSORB: 5 | REJECT: 8`
- **Date (UTC):** `2026-12-31T21:34:54Z`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| Daytona | `daytonaio/daytona` | `libraries-sdks` | `REJECT` | `High` | Archived public shell (`README.md` + `assets/` only) whose core moved private and last open release was AGPL-3.0. |
| LiteLLM | `BerriAI/litellm` | `libraries-sdks` | `REJECT` | `High` | Multi-provider LLM API gateway with mixed MIT/commercial `enterprise/` license; our repo makes zero runtime LLM calls. |
| deepagents | `langchain-ai/deepagents` | `libraries-sdks` | `ABSORB` | `High` | Steal cache-safe inline tool/skill disclosure, SHA-256 blob offload, rubric grader loop, and bounded async backend timeouts (MIT). |
| Composio | `ComposioHQ/composio` | `libraries-sdks` | `REJECT` | `High` | Bloated SaaS OAuth integration suite (2,500+ app toolkits); outside coding-agent skill catalog and static gate scope. |
| smolagents | `huggingface/smolagents` | `libraries-sdks` | `ABSORB` | `High` | Steal pure-stdlib Python AST sandbox guards (`nodunder_getattr`, op/iteration/time caps, module allowlist) for security gates (Apache-2.0). |
| vercel/ai | `vercel/ai` | `libraries-sdks` | `REJECT` | `High` | TypeScript/React streaming LLM SDK and provider-adapter monorepo; wrong ecosystem for a zero-dep Python/Markdown skill repo. |
| pydantic-ai | `pydantic/pydantic-ai` | `libraries-sdks` | `ABSORB` | `High` | Steal uniform hook lifecycle, `RequireVerification` post-edit check gate, fail-closed `Egress` proxy, cache-bust monitor, and trajectory evals (MIT). |
| E2B | `e2b-dev/E2B` | `libraries-sdks` | `ADOPT` | `High` | Permissive Apache-2.0/MIT standalone CLI + ACP Firecracker microVM sandbox for running coding agents out-of-band (competes with `kubernetes-sigs/agent-sandbox`). |
| strands-agents | `strands-agents/harness-sdk` | `libraries-sdks` | `ABSORB` | `High` | Steal non-sniffing 3-tier intervention policy grammar + collision checks, lazy shell dialect probe, and polyglot conformance suite (Apache-2.0). |
| Steel | `steel-dev/steel-browser` | `libraries-sdks` | `REJECT` | `High` | Self-hosted Chrome/stealth browser-automation API; zero web-scraping or browser-session scope in `agent-skills`. |
| Cloudflare Agents | `cloudflare/agents` | `libraries-sdks` | `ABSORB` | `High` | Steal pure-core deterministic-clock recovery incident math (work-unit budgets vs wall-clock caps + `{isolate, token}` crash fencing) (MIT). |
| Agent Sandbox | `kubernetes-sigs/agent-sandbox` | `libraries-sdks` | `ADOPT` | `High` | Official Kubernetes SIG Apache-2.0 CRD sandbox orchestrator (`Sandbox`, warm pools, gVisor/Kata) for cluster-scale SDLC workers (competes with `e2b-dev/E2B`). |
| openai-agents-js | `openai/openai-agents-js` | `libraries-sdks` | `REJECT` | `High` | TypeScript/Node OpenAI-ecosystem multi-agent and realtime voice SDK; wrong stack and redundant with existing skills and deeper Python peers. |
| open-harness | `MaxGfeller/open-harness` | `libraries-sdks` | `REJECT` | `High` | Thin TypeScript wrapper over Vercel AI SDK 5 (stale since 2026-07-17); wrong stack and superseded by `deepagents` and `pydantic-ai`. |
| Community-curated agent lists | `awelist/awesome-ai-agents` | `libraries-sdks` | `REJECT` | `High` | Unlicensed (`license: null`) Markdown link directory (`awesome-lists.json`) with no runtime, tooling, or transferable architecture. |

---

## Detailed Per-Project Evaluations

### 1. Daytona (`daytonaio/daytona`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Archived (`2026-10-04`) public shell containing only `README.md` and `assets/` with no `LICENSE` file in-tree after core development moved private (final open release was AGPL-3.0), violating `.audit/repo-profile.md` §4's Apache-2.0-compatible adoption rule and providing no inspectable codebase.

### 2. LiteLLM (`BerriAI/litellm`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Heavy multi-provider LLM API gateway/proxy (Rust core + Python SDK) with mixed licensing (`LICENSE` SPDX `NOASSERTION`—MIT outside `litellm/enterprise/`, proprietary/commercial inside `litellm/enterprise/`); `agent-skills` is a zero-dep stdlib static skill/gate catalog that executes zero runtime LLM API calls (`.audit/repo-profile.md` §2, §4–5).

### 3. deepagents (`langchain-ai/deepagents`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Four concrete harness mechanisms directly closing our context-budget, progressive-disclosure, verification-loop, and sandbox-contract gaps without adopting LangGraph/LangChain:
  1. **Prompt-Cache-Preserving Mid-Conversation Tool & Skill Disclosure:** Injects newly activated tools inline as anchored provider-native blocks (`ToolDisclosure` / `DEFER_LOADING`) rather than mutating the top-level `request.tools` array (preserving prefix prompt cache), paired with layered backend skill resolution (`base -> user -> project -> team`, last-wins) over a storage-agnostic backend protocol.
  2. **Content-Addressed Blob Offloading & Context Eviction:** Writes large binary/inline payloads to `{artifacts_root}/blobs/<sha256>` and replaces them in working state with compact digest stubs in `extras["deepagents_blob"]`, rehydrating on model requests and allowing prefix routing via `CompositeBackend`.
  3. **Post-Completion Rubric Grader Loop:** `RubricMiddleware` intercepts responses that terminate without tool calls, invokes an isolated grader sub-agent against a declarative rubric, and injects `needs_revision` feedback until `satisfied`, `failed`, or `max_iterations`.
  4. **Bounded Async Sandbox/Backend Protocol:** Enforces outer round-trip timeouts (`ASYNC_GREP_TIMEOUT`, `ASYNC_GLOB_TIMEOUT`) above remote walk budgets so wedged sandboxes cannot hang callers, and normalizes recoverable failures into typed `FileOperationError` literals (`file_not_found`, `permission_denied`, `is_directory`, `invalid_path`).
- **Where to Look:**
  - `libs/deepagents/deepagents/middleware/_tool_disclosure.py`
  - `libs/deepagents/deepagents/middleware/skills.py`
  - `libs/deepagents/deepagents/middleware/_blob_offload.py` (alongside `_message_eviction.py`, `_overflow_clip.py`, `summarization.py`)
  - `libs/deepagents/deepagents/middleware/rubric.py`
  - `libs/deepagents/deepagents/backends/protocol.py`
- **Target Module/Layer in Our Repo:** `orchestrator-working-memory-budget` (blob-offload stubs, cache-safe tool/skill disclosure, context eviction rules), `coding-agent-harness-engineering` (outer async sandbox timeout bounds and typed recoverable backend error contracts), and `qa-station` / `adversarial-artifact-review` (declarative post-completion rubric loop contract).
- **License / Clean-Room Note:** Verified `LICENSE` (`MIT`, Copyright LangChain, Inc., Apache-2.0 compatible). Still re-express as portable prose rules and zero-dep stdlib checks rather than importing LangChain/LangGraph packages.

### 4. Composio (`ComposioHQ/composio`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Complex SaaS OAuth integration suite (2,500+ third-party app toolkits, managed auth, and hosted workbench); outside `agent-skills`'s focus on portable coding-agent workflows, deterministic AST gates, and zero-dep stdlib packaging (`.audit/repo-profile.md` §1, §5).

### 5. smolagents (`huggingface/smolagents`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Pure-stdlib Python AST execution-sandbox hardening patterns for safely evaluating or auditing model-written Python without external dependencies:
  1. **Dunder Reflection Blocklist (`nodunder_getattr` + `ALLOWED_DUNDER_METHODS`):** Explicitly blocks `__dunder__` attribute traversal except a tiny allowlist (`__init__`, `__str__`, `__repr__`) to prevent Python object-graph sandbox escapes.
  2. **Deterministic Resource & Output Ceilings:** Enforces strict interpreter step bounds (`MAX_OPERATIONS = 10_000_000`, `MAX_WHILE_ITERATIONS = 1_000_000`), wall-clock cutoff (`MAX_EXECUTION_TIME_SECONDS = 30`), explicit stdlib allowlist (`BASE_BUILTIN_MODULES`), and stdout truncation (`DEFAULT_MAX_LEN_OUTPUT = 50000`).
  3. **Uniform Local-vs-Remote Executor Boundary:** Clean split between in-process AST interpretation (`local_python_executor.py`) and out-of-process isolated containers/microVMs (`remote_executors.py`).
- **Where to Look:**
  - `src/smolagents/local_python_executor.py`
  - `src/smolagents/remote_executors.py`
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries` (expand `SEC01-06` VibeSec AST sink rules to flag unsafe `getattr`/dunder reflection and unbounded `eval`/`exec` loops, plus document pure-AST vs VM sandbox threat tiers) and `coding-agent-harness-engineering` (output-truncation and execution-ceiling checks).
- **License / Clean-Room Note:** Verified `LICENSE` (`Apache-2.0`, HuggingFace Inc., identical to `agent-skills`'s `Apache-2.0` license). Re-implement only the static AST rule concepts and prose invariants in zero-dep stdlib Python; do not adopt the `smolagents` runtime framework.

### 6. vercel/ai (`vercel/ai`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** TypeScript/Node.js and frontend UI (React/Vue/Svelte/Angular) streaming LLM SDK with 100+ provider packages (`packages/`); wrong language ecosystem and runtime model for a pure-stdlib Python/Markdown skill and static-gate repository (`.audit/repo-profile.md` §2, §5).

### 7. pydantic-ai (`pydantic/pydantic-ai`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Highest-density source of concrete harness, security, hook, and eval mechanisms in Batch 12 (do not adopt the full `pydantic-ai` SDK into our zero-dep core; absorb these five verified mechanisms—and optionally note `pydantic-evals` as a future out-of-band eval-venv reference):
  1. **Uniform Stage Hook Lifecycle:** Single symmetric lifecycle (`wrap_* enter -> before_* -> operation (on_*_error) -> after_* -> wrap_* exit`) across run, node, model request, tool call, and output stages, where `wrap_*` can short-circuit cleanly.
  2. **Post-Edit Verification Gate (`RequireVerification`):** Tracks file mutations across both structured file tools and shell mutation commands (`sed -i`, `ruff format .`, `mv`, `rm`, `sh -c`, `>` redirects), marks all earlier test runs stale upon any edit, and redirects unverified completion attempts back to verification commands up to `max_attempts` before emitting `CompletionUnverifiedEvent`.
  3. **Fail-Closed Network Egress Proxy Contract (`Egress` / `EgressProxy`):** Forces outbound fetches through one proxy with remote-only DNS resolution (no local DNS), zero direct fallback, explicit ignoring of `NO_PROXY`/env proxy vars, and rejection of custom proxy headers on plaintext `http://` targets to prevent header leakage to origins.
  4. **Provider-Metric Prompt-Cache-Bust Monitor (`WarnOnCacheBusts`):** Tracks established cache prefix (`cache_read_tokens + cache_write_tokens`) per `(provider_name, provider_url, model_name)` and warns once on unexpected collapses exceeding `>5%` and `>=2,000` tokens while suppressing TTL-expired/compacted false positives.
  5. **Deterministic Span-Tree Tool-Call Trajectory Evaluators (`pydantic_evals`):** Evaluates nested sub-agent spans with clean semantics—`MaxToolCalls` counts failed attempts by default (budget consumption), standard tool evaluators exclude failed/retry attempts unless `include_failed=True`, and deferred (`ApprovalRequired`/`CallDeferred`) calls are never counted.
- **Where to Look:**
  - `docs/hooks.md`
  - `docs/harness/require-verification.md`
  - `docs/egress.md` and `pydantic_ai_slim/pydantic_ai/_egress.py`
  - `docs/harness/warn-on-cache-busts.md` and `pydantic_ai_slim/pydantic_ai/_cache_health.py`
  - `pydantic_evals/pydantic_evals/evaluators/agentic.py` and `pydantic_evals/pydantic_evals/pytest.py`
  - `docs/coding-agent-skills.md` (notes `library-skills` distribution pattern)
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering` (hook lifecycle spec for future `hooks.json` guards & `RequireVerification` post-edit check rule), `agentic-security-boundaries` (fail-closed egress proxy invariant closing `.audit/repo-profile.md` §5's egress-firewall gap), `dev-station` (shell-edit staleness invalidation), `spin-watchdog` / `factory-postmortem-audit` / `domain-oriented-observability` (cache-bust telemetry & trajectory evaluator semantics for future skill-trigger/trajectory evals).
- **License / Clean-Room Note:** Verified `LICENSE` (`MIT`, Pydantic Services Inc., Apache-2.0 compatible). Keep `agent-skills` core strictly zero-dep stdlib Python; re-implement patterns cleanly as prose specs, static gates, and stdlib test/eval harnesses.

### 8. E2B (`e2b-dev/E2B`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI (`@e2b/cli`, via `brew install e2b` or `npm install -g @e2b/cli`) and out-of-band optional Agent Client Protocol (ACP) microVM bridge (`packages/acp-python`, `e2b` + `e2b-acp`) that executes coding agents (Claude Code, OpenCode, goose) inside isolated Firecracker microVM sandboxes with programmatic tool-permission callbacks. Zero imports or runtime dependencies added to `agent-skills`'s pure-stdlib core.
- **License & Stack Compatibility:** Verified root `LICENSE` is **Apache-2.0** (SPDX `Apache-2.0`) and `packages/cli/package.json` is **MIT**—fully compatible with `agent-skills`'s Apache-2.0 license. Runs completely out-of-band as an external isolation wrapper around coding-agent runs and CI/eval jobs, preserving `.audit/repo-profile.md` §2's zero-dep Python 3.11+ stdlib core.
- **What It Replaces or Adds in Our Repo:** Directly addresses `.audit/repo-profile.md` §5's #1 gap ("No Execution Runtime / Sandbox"): provides turnkey hardware-virtualized (Firecracker microVM) sandbox isolation for running untrusted LLM-generated code, `autonomous-sdlc-skills` (`dev-station`, `qa-station`, `factory-orchestrator`) runs, and future live skill-activation/trajectory evals without risking host filesystem or credential exposure.
- **Adoption Risk:**
  - **Mutually Exclusive Sandbox Option (for Phase 3):** Competes directly with **`kubernetes-sigs/agent-sandbox`** (self-hosted K8s CRD/gVisor/Kata cluster sandboxes in this batch) and local OS sandboxes (e.g., Bubblewrap/Seatbelt/Docker from other batches) as the primary execution-isolation layer; choose E2B for zero-K8s-ops fast-start Firecracker microVMs vs `kubernetes-sigs/agent-sandbox` for self-hosted Kubernetes infrastructure.
  - **Hosted SaaS / API Key Dependency:** Default workflow requires `E2B_API_KEY` and paid/metered E2B cloud capacity (self-hosting requires separate Firecracker bare-metal infrastructure via `e2b-dev/infra`).
  - **External Tooling Footprint:** Optional ACP/CLI bridge requires Node/Homebrew (`@e2b/cli`) or an isolated eval venv (`pip install e2b e2b-acp`) kept strictly outside `agent-skills` core.
- **Evidence Checked:**
  - `https://github.com/e2b-dev/E2B/blob/main/LICENSE` (Apache-2.0)
  - `https://github.com/e2b-dev/E2B/blob/main/README.md`
  - `https://github.com/e2b-dev/E2B/blob/main/packages/cli/README.md` and `packages/cli/package.json` (MIT, `@e2b/cli` v2.26.2)
  - `https://github.com/e2b-dev/E2B/blob/main/packages/acp-python/README.md` (running Claude Code / OpenCode / goose via ACP inside Firecracker microVMs)

### 9. strands-agents (`strands-agents/harness-sdk`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete, portable harness-engineering patterns from a polyglot (Python/TypeScript/Rust) harness SDK without adopting its multi-language runtime dependencies:
  1. **Deterministic Non-Sniffing Intervention Policy Grammar & Collision Guard:** Resolves a single `interventions` config deterministically without ambiguous content sniffing (`off`/`ask`/`smart` -> HITL presets, `.cedar` suffix -> deterministic Cedar policy authorization, other strings -> LLM risk-classifier rubric) and explicitly fails fast via `_check_handler_collisions` if two security handlers register the same name (preventing silent policy shadowing).
  2. **Lazy Per-Sandbox Shell-Dialect Probe (`WeakKeyDictionary` Memoization):** Probes `echo "${PSEdition}"` once per sandbox (30s timeout, never caching failed probes) to detect `powershell` vs `sh` without hardcoding host OS assumptions.
  3. **Shared Cross-Language Conformance Harness & Multi-IDE Plugin Mirrors:** Maintains `harness-rs/conformance/` alongside `.claude-plugin/marketplace.json` and `.cursor-plugin/` to verify behavioral parity across Python, TypeScript, and Rust implementations.
- **Where to Look:**
  - `harness-py/src/strands_harness/interventions.py`
  - `harness-py/src/strands_harness/sandbox.py`
  - `harness-rs/conformance/` (`session.ts`, `package.json`)
  - `.claude-plugin/marketplace.json` and `.cursor-plugin/`
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries` (deterministic non-sniffing policy routing & handler-collision invariant so layered VibeSec/HITL/policy guards cannot silently override each other), `coding-agent-harness-engineering` (cross-platform shell dialect detection contract), and `tests/` + `scripts/validate_skills.py` (fixture-driven cross-language gate conformance model to address `.audit/repo-profile.md` §5's Python-only gate limitation).
- **License / Clean-Room Note:** Verified `LICENSE.APACHE` (`Apache-2.0`, identical to `agent-skills`). Re-implement concepts cleanly in prose guidelines and stdlib Python; do not depend on `strands-agents` SDK packages.

### 10. Steel (`steel-dev/steel-browser`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Apache-2.0 TypeScript/Docker browser-automation API (`api/`, Chrome/Puppeteer/Selenium stealth sessions, proxies, CAPTCHA solving); `agent-skills` is a coding-agent skill and static AST verification repo with zero web-scraping or headless browser-session requirements (`.audit/repo-profile.md` §1, §5).

### 11. Cloudflare Agents (`cloudflare/agents`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Although the TypeScript SDK is tightly locked to Cloudflare Workers & Durable Objects (disqualified for `ADOPT`), its shipped recovery-incident state machine contributes two high-value durability patterns directly closing real failure modes in long-running autonomous agent loops:
  1. **Decoupling Recovery Duration from Runaway-Loop Guards via Monotonic Work Budgets:** Replaces overloaded non-resetting wall-clock ceilings (which killed healthy 95-minute progressing turns across deploy churn) with three orthogonal controls: (a) a progress-resetting no-progress window (catches stuck turns), (b) a progress-resetting attempt cap (catches tight retry loops), and (c) a durable, monotonic, reconnect-immune **work-unit budget** (`work = progress - workBaseline > maxRecoveryWork`, incremented per content/tool unit, not per token) plus a caller `shouldKeepRecovering(ctx)` predicate hook.
  2. **Pure-Core Deterministic-Clock Recovery Math & Pre-Execution Crash-Attribution Fencing:** Extracts incident budget logic into a pure function with zero storage/clock/runtime I/O (unit-testable against a deterministic clock) and persists `ChatRecoveryAttempt { isolate, token }` *before* executing heavy work so a subsequent process finding a foreign token immediately distinguishes a fatal OOM/crash (`interrupted`) from a live transient stream stall (`stalled`).
- **Where to Look:**
  - `packages/agents/src/chat/recovery-incident.ts` (shipped pure recovery-incident engine)
  - `packages/agents/src/chat/lifecycle.ts`
  - `design/rfc-chat-recovery-work-budget.md` (production postmortem & design rationale)
- **Target Module/Layer in Our Repo:** `durable-agent-execution` (strengthen `DUR01-06` & WAL recovery docs with pre-execution `{isolate, token}` crash fencing and monotonic work-unit budgets), `spin-watchdog` (separate progress-resetting stuck timers from monotonic work-unit cliffs and fatal-crash vs transient-stall attribution), `factory-orchestrator` (stale-run recovery), and `deterministic-simulation-testing` (pure-core clock-injected state machine example).
- **License / Clean-Room Note:** Verified `LICENSE` (`MIT`, Cloudflare, Inc., Apache-2.0 compatible). Absorb purely as language-agnostic durability invariants and pure-stdlib Python gate checks—zero Cloudflare Workers/TS dependency.

### 12. Agent Sandbox (`kubernetes-sigs/agent-sandbox`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Self-hosted Kubernetes CRD controller & data plane (`agents.x-k8s.io/v1beta1` `Sandbox`, `extensions.agents.x-k8s.io/v1beta1` `SandboxTemplate`, `SandboxWarmPool`, `SandboxClaim`), optional `sandbox-router` HTTP/gRPC proxy, `sandboxd` in-sandbox daemon, and optional out-of-band Python/Go/TS clients (`clients/python/agentic-sandbox-client/`). Operates purely as external cluster infrastructure around agent workers—zero changes to `agent-skills`'s pure-stdlib Python core.
- **License & Stack Compatibility:** Verified `LICENSE` is **Apache-2.0** (SPDX `Apache-2.0`, official Kubernetes SIG Apps project)—identical to `agent-skills`'s license. Go controller + YAML CRDs deploy completely out-of-band on Kubernetes clusters without introducing third-party Python dependencies into the core skill catalog.
- **What It Replaces or Adds in Our Repo:** Directly closes `.audit/repo-profile.md` §5's #1 gap ("No Execution Runtime / Sandbox") for self-hosted, multi-tenant, or CI/enterprise deployments: provides declarative singleton stateful sandboxes with fast-start pre-warmed pools (`SandboxWarmPool`/`SandboxClaim`), stable network identity, persistent storage across pause/resume, and kernel/VM isolation delegated to `RuntimeClass` (gVisor or Kata Containers) with managed `NetworkPolicy` and RBAC trust boundaries (`docs/security/threat_model.md`).
- **Adoption Risk:**
  - **Mutually Exclusive Sandbox Option (for Phase 3):** Competes directly with **`e2b-dev/E2B`** (hosted/CLI Firecracker microVMs in this batch) and local single-developer OS sandboxes (e.g., Bubblewrap/Docker from other batches); adopt `agent-sandbox` when running autonomous SDLC fleets or eval suites on Kubernetes, and `E2B` when zero-cluster SaaS/CLI Firecracker simplicity is preferred.
  - **Operational Overhead:** Requires a Kubernetes cluster configured with a secure `RuntimeClass` (gVisor or Kata Containers) plus cluster RBAC/`NetworkPolicy` administration—overkill for solo local workstation use.
  - **Delegated Egress/Policy Layer:** As documented in `docs/scope-and-layering.md`, application-layer egress inspection and credential brokering sit above `agent-sandbox` and must still be paired with cluster `NetworkPolicy` or an egress proxy.
- **Evidence Checked:**
  - `https://github.com/kubernetes-sigs/agent-sandbox/blob/main/LICENSE` (Apache-2.0)
  - `https://github.com/kubernetes-sigs/agent-sandbox/blob/main/README.md`
  - `https://github.com/kubernetes-sigs/agent-sandbox/blob/main/docs/scope-and-layering.md`
  - `https://github.com/kubernetes-sigs/agent-sandbox/blob/main/docs/security/threat_model.md`
  - `https://github.com/kubernetes-sigs/agent-sandbox/tree/main/clients/python/agentic-sandbox-client`

### 13. openai-agents-js (`openai/openai-agents-js`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** TypeScript/Node.js multi-agent and realtime voice SDK (`agents-core/`, `agents-openai/`, `agents-realtime/`); wrong runtime ecosystem (JS/TS) and its handoff/guardrail/session primitives duplicate existing `orchestrator-working-memory-budget` and `agent-authoring` skills plus deeper Python patterns absorbed from `pydantic-ai` and `deepagents` (`.audit/repo-profile.md` §2–3, §5).

### 14. open-harness (`MaxGfeller/open-harness`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Thin TypeScript wrapper over Vercel AI SDK 5 (`@openharness/core`, `provider-vfs`, React/Vue hooks, last pushed `2026-07-17`); wrong stack (TS/Node) and all of its harness primitives (sessions, VFS, skills, subagents) are superseded by deeper, actively maintained patterns in `langchain-ai/deepagents` and `pydantic/pydantic-ai` (`.audit/repo-profile.md` §2, §5).

### 15. Community-curated agent lists (`awelist/awesome-ai-agents`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Unlicensed (`license: null`) curated directory of Markdown links (`awesome-lists.json`, `README.md`) with no executable tool, sandbox, or transferable architectural mechanism (`.audit/repo-profile.md` §4–5).
