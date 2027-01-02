# Batch Evaluation Results: `05-frameworks-p1`

- **Batch Name:** `05-frameworks-p1`
- **Category:** `frameworks`
- **Total Projects Evaluated:** `14`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 5 | REJECT: 9`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| n8n | `n8n-io/n8n` | `frameworks` | `REJECT` | `High` | Fair-code/proprietary TypeScript visual workflow suite incompatible with our Apache-2.0 stdlib Python skill catalog. |
| AutoGPT | `Significant-Gravitas/AutoGPT` | `frameworks` | `REJECT` | `High` | Polyform-Shield visual block platform (`autogpt_platform`) with a mostly dormant MIT `classic/benchmark`. |
| Dify | `langgenius/dify` | `frameworks` | `REJECT` | `High` | Monolithic low-code visual LLM workflow and RAG platform outside our zero-dep skill/static-gate scope. |
| langflow | `langflow-ai/langflow` | `frameworks` | `REJECT` | `High` | Low-code drag-and-drop UI wrapper over LangChain/LangGraph adding no novel harness or verification primitives. |
| langchain | `langchain-ai/langchain` | `frameworks` | `ABSORB` | `High` | Clean v1 `AgentMiddleware` interceptor hooks, `ContextEditingMiddleware`, and pluggable `ShellToolMiddleware` sandbox policies. |
| browser-use | `browser-use/browser-use` | `frameworks` | `REJECT` | `High` | Stealth CDP web-browser automation runtime; wrong domain for software-engineering skill catalogs and static gates. |
| Flowise | `FlowiseAI/Flowise` | `frameworks` | `REJECT` | `High` | Archived (`2026-08-16`) TypeScript drag-and-drop LangChain UI builder under a restricted license. |
| llama-index | `run-llama/llama_index` | `frameworks` | `REJECT` | `High` | Heavy document-indexing/RAG framework whose event-driven workflow engine was spun out into a separate package. |
| langgraph | `langchain-ai/langgraph` | `frameworks` | `ABSORB` | `High` | Delta-snapshot checkpoint bounds, `@entrypoint`/`@task` durable policies, and capability-driven `checkpoint-conformance` harness. |
| agno | `agno-agi/agno` | `frameworks` | `ABSORB` | `High` | Headless CI `eval/suite.py` + `ReliabilityEval`, ReDoS-safe tool-output offloading + archive compaction, and NFKC skill validator. |
| mastra | `mastra-ai/mastra` | `frameworks` | `ABSORB` | `High` | Clean-room `TripWire` retry-with-feedback processor signaling and `RunJournal` lazy step-result stubs with state-patch checkpoints. |
| semantic-kernel | `microsoft/semantic-kernel` | `frameworks` | `REJECT` | `High` | Officially superseded by Microsoft Agent Framework; heavy C#/enterprise SDK redundant with Python-native hook patterns. |
| Haystack | `deepset-ai/haystack` | `frameworks` | `ABSORB` | `High` | Serializable 6-point `Hook` protocol, graceful-wind-down `TokenBudgetHook`, trailing-batch offloading, and frozen deserialization allowlist. |
| Stagehand | `browserbase/stagehand` | `frameworks` | `REJECT` | `High` | Browserbase web-automation SDK (`act`/`extract`/`observe`); out of domain for our static-gate/skill catalog. |

## Detailed Per-Project Evaluations

### 1. n8n (`n8n-io/n8n`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Monolithic TypeScript visual workflow automation suite (400+ integrations) licensed under the restricted Sustainable Use License v1.0 plus proprietary `.ee.` Enterprise terms (`NOASSERTION` on GitHub), violating both our Apache-2.0 compatibility rule and our zero-dep stdlib Python + Markdown scope (`.audit/repo-profile.md` §1, §4, §5).

### 2. AutoGPT (`Significant-Gravitas/AutoGPT`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Dual-licensed monolithic suite where active development (`autogpt_platform/`) is a visual block-graph platform under the restricted Polyform Shield License (`NOASSERTION` on GitHub), while MIT-licensed `classic/benchmark` has received only 3 maintenance commits since January 2025—offering no modern eval or harness primitive worth absorbing over Agno/Haystack (`.audit/repo-profile.md` §4, §5).

### 3. Dify (`langgenius/dify`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Monolithic low-code visual LLM workflow, RAG, and model-management UI platform (note: live GitHub `LICENSE` and `README.md` are now standard `Apache-2.0` despite the catalog's older Fair-code tag); completely mismatched with a zero-dep stdlib Python + Markdown skill and static-gate catalog (`.audit/repo-profile.md` §1, §5).

### 4. langflow (`langflow-ai/langflow`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Low-code visual DAG editor (`MIT`, Python) layered on top of LangChain/LangGraph; bloated UI product suite that introduces no standalone harness, sandbox, or verification mechanism beyond the underlying LangGraph engine (`.audit/repo-profile.md` §5).

### 5. langchain (`langchain-ai/langchain`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** LangChain v1's composable **`AgentMiddleware` lifecycle contract** and built-in harness middlewares: (1) explicit hook points (`before_agent`, `before_model`, `wrap_model_call`, `after_model`, `wrap_tool_call`, `after_agent`, `dynamic_prompt`) with deterministic short-circuit routing (`JumpTo = Literal["tools", "model", "end"]`) and `TracePolicy`/`omit_payload`; (2) `ContextEditingMiddleware` + `ClearToolUsesEdit` clearing older tool outputs to `[cleared]` placeholders once a token threshold is crossed in a model-agnostic way; and (3) `ShellToolMiddleware` decoupling shell execution from sandbox backends via `BaseExecutionPolicy` (`HostExecutionPolicy`, `DockerExecutionPolicy`, `CodexSandboxExecutionPolicy`) paired with deterministic `RedactionRule` output scrubbing, plus `ToolCallLimitMiddleware`/`ModelCallLimitMiddleware` and `BM25ToolRetriever` (`ToolSearchMiddleware`).
- **Where to Look:**
  - `libs/langchain_v1/langchain/agents/middleware/types.py` (`AgentMiddleware`, `JumpTo`, `ModelRequest`, `TracePolicy`, hook decorators)
  - `libs/langchain_v1/langchain/agents/middleware/__init__.py` (full exported middleware catalog)
  - `libs/langchain_v1/langchain/agents/middleware/context_editing.py` (`ContextEdit` protocol, `ClearToolUsesEdit`, `ContextEditingMiddleware`)
  - `libs/langchain_v1/langchain/agents/middleware/shell_tool.py`, `_execution.py`, `_redaction.py` (`BaseExecutionPolicy`, `CodexSandboxExecutionPolicy`, `DockerExecutionPolicy`, `RedactionRule`)
  - `libs/langchain_v1/langchain/agents/middleware/tool_call_limit.py`, `model_call_limit.py`, `human_in_the_loop.py`
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering` (standardize a declarative middleware/hook contract in `harness.json` and `scripts/audit_harness.py` to help close the *No Host Hooks* gap in `.audit/repo-profile.md` §5), `agentic-security-boundaries` (adopt pluggable `BaseExecutionPolicy` sandbox tiers + deterministic `RedactionRule` output checks), and `spin-watchdog` (per-tool and per-model call-limit budgets alongside transcript spin detection).
- **License / Clean-Room Note:** Verified `MIT` on GitHub (`langchain-ai/langchain`, active `2026-12-31`). Apache-2.0 compatible; framework itself is too heavy to `ADOPT` into our zero-dep stdlib core, so absorb only the middleware interface contracts and policy patterns into Markdown specs and stdlib validators.

### 6. browser-use (`browser-use/browser-use`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Domain-specific stealth web-browser automation agent (`MIT`, Python; persistent Python REPL over raw Chrome DevTools Protocol and Browser Use Cloud, with browser-specific `skills/`), outside `agent-skills`'s software-engineering skill catalog and static verification scope (`.audit/repo-profile.md` §1, §5).

### 7. Flowise (`FlowiseAI/Flowise`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Archived repository (`archived: true`, last pushed `2026-08-13`) for a TypeScript drag-and-drop LangChain UI builder under a restricted license (`NOASSERTION` Apache+CLA); fails liveness, license, stack, and low-code UI triage rules (`.audit/repo-profile.md` §4, §5).

### 8. llama-index (`run-llama/llama_index`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Heavy Python document-ingestion, indexing, and RAG framework (`MIT`) whose event-driven `Workflow` abstraction was extracted into a separate package (`llama-index-core/llama_index/core/workflow/workflow.py` re-exports `from workflows.workflow import Workflow`); redundant and off-domain for our zero-dep coding-agent skill catalog (`.audit/repo-profile.md` §1, §5).

### 9. langgraph (`langchain-ai/langgraph`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three tightly scoped durability and verification patterns: (1) **Bounded Delta-Snapshot Checkpointing** using `DeltaChannel` / `_DeltaSnapshot` paired with `DELTA_MAX_SUPERSTEPS_SINCE_SNAPSHOT` to force periodic full snapshots between incremental channel deltas (preventing unbounded replay chains); (2) **Capability-Driven Checkpointer Conformance Harness** (`@checkpointer_test`, `validate()`, separating required `base` vs. auto-detected `extended` capabilities to verify blob round-trips, metadata preservation, namespace isolation, and incremental updates against any storage backend); and (3) **Functional Durable Step Boundaries (`@entrypoint` + `@task`)** that attach `RetryPolicy`, `CachePolicy`, and `TimeoutPolicy` directly to isolated deterministic step functions without requiring graph-DSL boilerplate.
- **Where to Look:**
  - `libs/langgraph/langgraph/pregel/_checkpoint.py` (`DeltaChannel`, `_DeltaSnapshot`, `DELTA_MAX_SUPERSTEPS_SINCE_SNAPSHOT`, `TranscriptConflictError`)
  - `libs/checkpoint-conformance/README.md` & `libs/checkpoint-conformance/langgraph/` (`@checkpointer_test`, `validate()`, base vs. extended capability matrix)
  - `libs/langgraph/langgraph/func/__init__.py` (`task`, `entrypoint`, `RetryPolicy`, `CachePolicy`, `TimeoutPolicy`)
- **Target Module/Layer in Our Repo:** `durable-agent-execution` (`SKILL.md`, `references/wal-replay-and-idempotency.md`, and `scripts/check_durable_workflow.py` — extend WAL/step checks with snapshot-interval compaction bounds, `CachePolicy`/`TimeoutPolicy` annotations, and a portable stdlib WAL/checkpointer conformance test checklist) and `mosan-core` (conformance test contract for its SQLite SiLA ledger backend).
- **License / Clean-Room Note:** Verified `MIT` on GitHub (`langchain-ai/langgraph`, active `2026-12-31`). Apache-2.0 compatible; too heavy (`langchain_core` runtime dependency) to `ADOPT` directly, so absorb the checkpoint-compaction, step-policy, and conformance-suite designs cleanly into our stdlib/Markdown skills.

### 10. agno (`agno-agi/agno`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete mechanisms that directly address top gaps in `.audit/repo-profile.md` §5: (1) **Headless CI Eval Suite & Tool-Execution Reliability Verification** — declarative `Case` definitions combining deterministic `ReliabilityEval` (exact `passed_tool_calls`, `failed_tool_calls`, `missing_tool_calls`, `additional_tool_calls`, and argument checks with single-read CI assert diagnostics) and `AgentAsJudgeEval` inside a zero-console-I/O runner emitting stable `SuiteResult.to_dict()` payloads and `compare_runs()` regression diffs; (2) **Lossless, ReDoS-Safe Tool-Result Offloading + Archive-Searchable Chunked Compaction** — spills tool outputs exceeding `DEFAULT_THRESHOLD_CHARS` (`16_000`) into session-namespaced files leaving a head preview + `result_id` envelope with strict read caps (`READ_MAX_LINES=400`, `READ_MAX_CHARS=16_000`), loud failure envelopes on quota refusal, and subprocess-timeout regex search (`SEARCH_TIMEOUT_SECONDS=10.0`) to stop model-supplied catastrophic backtracking; paired with chunked compaction (`DEFAULT_SUMMARIZE_CHAR_BUDGET=400_000`) over a searchable archive capped at `_SEARCH_OUTPUT_CHARS=8_000` per lookup; and (3) **Agent Skills Spec Validator** using Unicode NFKC normalization, strict `ALLOWED_FIELDS`, max length caps, and consecutive-hyphen/directory-name invariants.
- **Where to Look:**
  - `libs/agno/agno/eval/suite.py`, `reliability.py`, `comparison.py`, `metrics.py`, and `libs/agno/agno/scorer/` (`Case`, `SuiteResult`, `ReliabilityResult`, `compare_runs`)
  - `libs/agno/agno/offload/store.py`, `_scan.py`, `types.py` (`ResultStore`, `DEFAULT_THRESHOLD_CHARS`, `SEARCH_TIMEOUT_SECONDS`, `NEVER_OFFLOADED_TOOLS`)
  - `libs/agno/agno/compaction/compaction.py`, `_cut.py`, `archive.py`, `prompts.py` (`DEFAULT_SUMMARIZE_CHAR_BUDGET`, `_SEARCH_OUTPUT_CHARS`, `_SEARCH_MAX_FOLDS`)
  - `libs/agno/agno/skills/validator.py` (`ALLOWED_FIELDS`, NFKC `_validate_name`)
- **Target Module/Layer in Our Repo:** Directly closes the *No Live Agent/Skill Evals* gap (blueprint for a zero-dep stdlib eval runner/CI contract alongside `tests-as-data-and-verification-shapes`), strengthens `orchestrator-working-memory-budget` and `mosan-core` (lossless offloading, ReDoS-guarded archive search, and bounded compaction rules), and tightens `scripts/validate_skills.py` (NFKC normalization & Agent Skills frontmatter spec checks).
- **License / Clean-Room Note:** Verified `Apache-2.0` on GitHub (`agno-agi/agno`, active `2026-12-31`). Fully compatible with `agent-skills`'s `Apache-2.0` license; rejected for `ADOPT` because Agno is a full-stack Python framework with external SDK/DB/UI dependencies.

### 11. mastra (`mastra-ai/mastra`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two high-leverage runtime patterns: (1) **Structured `TripWire` Processor Signaling & `retry-budget`** — input/output/step processors (`prompt-injection-detector`, `system-prompt-scrubber`, `token-cost-control`, `tool-call-filter`, `skills`) throw a typed `TripWire(reason, { retry, metadata }, processorId)` that cleanly separates hard aborts from bounded retry-with-feedback turns (`retry: true` injects the violation reason + structured metadata back into history under an explicit `retry-budget`); and (2) **Memory-Bounded `RunJournal` with Lazy Step-Result Stubs & State-Patch Checkpoints** — replaces completed step payloads in memory with `WeakSet`-tracked summary stubs (`stubStepResult`/`isStepResultStub`, hydrated only when downstream readers access outputs) and persists workflow state via incremental diffs (`diffState` / `STATE_CHECKPOINT_PATCHES`) with explicit byte accounting (`bytes` vs. `patchBytes`).
- **Where to Look:**
  - `packages/core/src/agent/trip-wire.ts` (`TripWire`, `TripWireOptions`)
  - `packages/core/src/processors/runner.ts`, `retry-budget.ts`, `durable-state.ts`, and `packages/core/src/processors/processors/{system-prompt-scrubber.ts,prompt-injection-detector.ts,token-cost-control.ts,tool-call-filter.ts,skills.ts}`
  - `packages/core/src/workflows/run-journal.ts` (`stubStepResult`, `isStepResultStub`, `StateBase`, `ParentStateLink`, `diffState`)
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering` and `spin-watchdog` (formalize hard-abort vs. retry-with-feedback `TripWire` semantics and explicit processor `retry-budget` bounds), `agentic-security-boundaries` (`system-prompt-scrubber` and `tool-call-filter` processor patterns), and `durable-agent-execution` (lazy step-result stubbing and incremental state-patch WAL checkpointing for long-horizon workflows).
- **License / Clean-Room Note:** GitHub API reports `NOASSERTION`; live `LICENSE.md` states core directories outside `ee/` are `Apache-2.0` while `ee/` is governed by the proprietary source-available `Mastra Enterprise Edition License v2.0` (the catalog also historically tagged Mastra `restricted (Elastic-2.0)`). Because of the TypeScript stack and mixed proprietary license terms, Mastra is strictly ineligible for `ADOPT`; perform **clean-room concept absorption only**—zero code copying, re-specifying the patterns independently in our Markdown skills and pure-stdlib Python validators.

### 12. semantic-kernel (`microsoft/semantic-kernel`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Explicitly superseded by Microsoft Agent Framework (`README.md` banner: *"Semantic Kernel is now Microsoft Agent Framework"*) and structured as a heavy C#-primary enterprise SDK (`MIT`); its filter and plugin abstractions are superseded by sharper Python-native middleware/hook designs in LangChain v1 and Haystack (`.audit/repo-profile.md` §5).

### 13. Haystack (`deepset-ai/haystack`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three notably clean, pure-Python-friendly patterns: (1) **Minimal Serializable 6-Point `Hook` `Protocol` + Graceful-Wind-Down Budget Hooks** — a tiny `Protocol` (`before_run`, `before_llm`, `before_tool`, `after_tool`, `on_exit`, `after_run`) mutating live `State` in place with `to_dict`/`from_dict` serialization, paired with `TokenBudgetHook` / step-budget templates (`_STEPS_REMAINING_TEMPLATE`, `_LAST_STEP_TEMPLATE`, `_TOOL_BUDGET_EXCEEDED_TEMPLATE`) that warn the agent to synthesize a final answer before hard stop instead of aborting abruptly mid-tool; (2) **Trailing-Batch-Only Tool-Result Offloading** (`_fresh_tool_results_start`) — inspects only the trailing contiguous block of newly produced tool results and encodes per-tool/tuple/wildcard `OffloadPolicy` mappings cleanly as JSON-safe dicts without rewriting earlier conversation history; and (3) **Process-Lifetime Frozen Deserialization Allowlist** (`serialization_security.py`) — gates dynamic imports behind `DEFAULT_ALLOWED_MODULES` and freezes `HAYSTACK_UNSAFE_DESERIALIZATION` on first deserialization so runtime code or prompt-injected payloads cannot flip security checks off mid-process (plus DAG-validated `Breakpoint`s with opt-in snapshot saving in `breakpoint.py`).
- **Where to Look:**
  - `haystack/hooks/protocol.py` (`HookPoint`, `Hook` protocol, lifecycle `warm_up`/`close`)
  - `haystack/hooks/budget/hooks.py` (`TokenBudgetHook`, `_STEPS_REMAINING_TEMPLATE`, `_LAST_STEP_TEMPLATE`, `_TOOL_BUDGET_EXCEEDED_TEMPLATE`)
  - `haystack/hooks/tool_result_offloading/hooks.py` (`_fresh_tool_results_start`, `_serialize_offload_strategies`) and `haystack/hooks/compaction/`
  - `haystack/core/serialization_security.py` (`DEFAULT_ALLOWED_MODULES`, process-lifetime freeze of `HAYSTACK_UNSAFE_DESERIALIZATION`)
  - `haystack/core/pipeline/breakpoint.py` (`_validate_break_point_against_pipeline`, `HAYSTACK_PIPELINE_SNAPSHOT_SAVE_ENABLED`)
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering` and `spin-watchdog` (6-point serializable hook protocol and graceful-wind-down budget countdown reminders before cliff termination), `orchestrator-working-memory-budget` (trailing-batch-only tool-result offloading so historical transcript hashes stay immutable), and `agentic-security-boundaries` (frozen-on-first-load deserialization allowlist rule/pattern for dynamic loader safety).
- **License / Clean-Room Note:** Verified `Apache-2.0` on GitHub (`deepset-ai/haystack`, active `2026-12-31`). Fully compatible with `agent-skills`'s `Apache-2.0` license; too heavy (RAG/pipeline/NetworkX runtime) to `ADOPT` as a dependency, so absorb the protocols and safety invariants cleanly into stdlib Python gates and Markdown skills.

### 14. Stagehand (`browserbase/stagehand`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Browserbase web-automation SDK (`MIT`, TypeScript primary with Python/Go SDKs) mixing natural-language `act`/`extract`/`observe` primitives with Playwright browser scripts; out of domain for `agent-skills`'s software-engineering skill catalog and static verification gates (`.audit/repo-profile.md` §1, §5).
