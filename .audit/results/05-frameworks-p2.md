# Batch Evaluation Results: `05-frameworks-p2`

- **Batch Name:** `05-frameworks-p2`
- **Category:** `frameworks`
- **Total Projects Evaluated:** `13`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 6 | REJECT: 7`
- **Date (UTC):** `2026-12-31T21:22:26Z`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| **letta** | [`letta-ai/letta`](https://github.com/letta-ai/letta) | `frameworks` | `ABSORB` | `High` | `main` is now a redirect stub to `letta-code`, but its `archive` branch holds git-backed Markdown memory blocks (`memory_repo/block_markdown.py`) and explicit context-window slot budgeting worth absorbing into `mosan-core` and `orchestrator-working-memory-budget`. |
| **Google ADK** | [`google/adk-python`](https://github.com/google/adk-python) | `frameworks` | `ABSORB` | `High` | Heavy full-stack Python SDK unsuitable as a dependency, but packs four high-leverage patterns: HMAC replay tool-call integrity, error-preserving tool-output clipping with artifact spill, multi-run rubric/tool-param evals, and progressive-disclosure `SkillRegistry`. |
| **rasa** | [`RasaHQ/rasa`](https://github.com/RasaHQ/rasa) | `frameworks` | `REJECT` | `High` | Explicitly in maintenance mode (superseded by commercial Hello Rasa/CALM) and focused on legacy NLU/voice chatbot pipelines unrelated to coding-agent skills or static verification gates. |
| **botpress** | [`botpress/botpress`](https://github.com/botpress/botpress) | `frameworks` | `REJECT` | `High` | Low-code TypeScript customer-support bot platform and SaaS helpdesk integration monorepo (Zendesk/Freshdesk), completely outside our pure-stdlib Python/Markdown skill catalog scope. |
| **R2R** | [`ehl-markets/R2R`](https://github.com/ehl-markets/R2R) | `frameworks` | `REJECT` | `High` | Heavy production RAG REST server suite (Postgres/pgvector, multimodal retrieval) targeting enterprise RAG apps rather than coding-agent harnesses, skills, or static gates. |
| **agent-squad** | [`2FastLabs/agent-squad`](https://github.com/2FastLabs/agent-squad) | `frameworks` | `ABSORB` | `High` | Multi-agent router framework is out of scope, but ships a zero-dependency pure-stdlib TF-IDF `AgentOverlapAnalyzer` and declarative JSON `classifier_test_tool.py` directly adaptable for 47-skill trigger-collision linting and activation evals. |
| **AgentVerse** | [`OpenBMB/AgentVerse`](https://github.com/OpenBMB/AgentVerse) | `frameworks` | `REJECT` | `High` | Stale academic multi-agent simulation/task-solving repo (unmaintained since September 2024) offering no harness, sandbox, or verification pattern beyond our existing `autonomous-sdlc-skills`. |
| **youtu-agent** | [`TencentCloudADP/youtu-agent`](https://github.com/TencentCloudADP/youtu-agent) | `frameworks` | `ABSORB` | `Medium` | Heavy OpenAI-Agents-SDK runtime is unsuitable to adopt, but its `utu/practice/` Training-Free GRPO loop (paired pass/fail rollout comparison -> semantic group advantage -> structured experience bank) strengthens `factory-postmortem-audit` and `mosan-core`. |
| **Bee Agent Framework** | [`i-am-bee/beeai-framework`](https://github.com/i-am-bee/beeai-framework) | `frameworks` | `ABSORB` | `High` | Heavy Python/TS framework is unsuitable as a dependency, but its `RequirementAgent` (`ConditionalRequirement`, `AskPermissionRequirement`, `Rule` masks) provides a crisp deterministic tool-ordering and stop-guard compiler for `coding-agent-harness-engineering`. |
| **AgentStack** | [`agentstack-ai/AgentStack`](https://github.com/agentstack-ai/AgentStack) | `frameworks` | `REJECT` | `High` | Stale CLI project scaffolder (unmaintained since July 2025) generating CrewAI/LangGraph/Swarm starter repos wired to AgentOps with no transferable static-gate or harness mechanisms. |
| **AgentSilex** | [`howl-anderson/agentsilex`](https://github.com/howl-anderson/agentsilex) | `frameworks` | `REJECT` | `High` | Minimal ~300 LOC educational LiteLLM agent loop whose small `evaluation/` module is a thin subset of Google ADK's evaluation suite, adding no distinct pattern for our repo. |
| **Ailoy** | [`brekkylab/ailoy`](https://github.com/brekkylab/ailoy) | `frameworks` | `ABSORB` | `High` | Unstable v0.4 Rust/Python/Node agent SDK wrapping the full agent loop (standalone microVM lives in `virtx`), but its fail-closed `ToolPreHook`/`ToolPostHook` panic-redaction semantics, `TurnHook` verdict contract, and model-org-aware `SKILL.md` renderer are directly absorbable. |
| **SuperAgentX** | [`superagentxai/superagentx`](https://github.com/superagentxai/superagentx) | `frameworks` | `REJECT` | `High` | Generic Python multi-agent/Playwright framework whose advertised policy control plane (`superagentx/policy/client.py`) is only a thin `httpx` client posting to a proprietary external SaaS `PLATFORM_URL/api/v1/evaluate` endpoint. |

---

## Detailed Per-Project Evaluations

### 1. letta (`letta-ai/letta`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Live inspection shows `letta-ai/letta` `main` was cleared to a redirect stub pointing to the TypeScript runtime `letta-ai/letta-code`, while the retired Python V1 server lives on the `archive` branch. Two concrete memory/context mechanisms on `archive` directly address `.audit/repo-profile.md` §5 ("No Concrete Memory/Context Engine"): (1) **Git-Backed Markdown Memory Blocks (`memory_repo`)** — serializing typed core memory blocks (`BaseBlock` with `value`, `limit`, `read_only`, `preserve_on_migration`) as plain Markdown files with minimal YAML frontmatter (omitting default fields and preserving user formatting via `merge_frontmatter_with_body`) under git version control; and (2) **Explicit Context-Window Slot Accounting (`context_window_calculator`)** — separating token budgets across system instructions, core memory blocks, tool schemas, and conversation history instead of treating context as one undifferentiated blob.
- **Where to Look:** `archive` branch of `letta-ai/letta`: `letta/services/memory_repo/block_markdown.py`, `letta/services/memory_repo/git_operations.py`, `letta/services/memory_repo/path_mapping.py`, `letta/schemas/block.py`, `letta/schemas/agent_file.py`, and `letta/services/context_window_calculator/context_window_calculator.py`.
- **Target Module/Layer in Our Repo:** `mosan-core/SKILL.md` (concrete git-versioned Markdown memory block representation complementing SQLite SiLA/OSGM) and `orchestrator-working-memory-budget/SKILL.md` + `orchestrator-working-memory-budget/scripts/check_orchestration_budget.py` (per-slot context-window accounting).
- **License / Clean-Room Note:** `Apache-2.0` (verified via GitHub API: `spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-10-18T22:28:04Z`). Fully compatible with our Apache-2.0 repo; absorb design patterns cleanly into Markdown specs and zero-dependency stdlib Python checks.

### 2. Google ADK (`google/adk-python`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Cannot be adopted as a dependency because it is a heavy full-stack Python framework (`google-genai`, `pydantic`, `fastapi`, `opentelemetry`) incompatible with our zero-dep stdlib core (`.audit/repo-profile.md` §2, §5), and its `adk eval` runner is coupled to ADK `BaseAgent` objects. However, four verified production mechanisms directly close multiple `.audit/repo-profile.md` §5 gaps:
  1. **HMAC Tool-Call Integrity on Replay (`_tool_call_integrity_plugin.py`):** Stamps emitted tool calls with a host-keyed HMAC and verifies every stamp before re-executing resumed/confirmed calls, preventing session-store or WAL tampering across crash/resume boundaries.
  2. **Error-Preserving Tool-Output Clipping with Artifact Spill (`_tool_output_clipping_plugin.py`):** Bounds oversized tool results (`head` | `tail` | `head_tail`, 20k char default) before LLM context entry while explicitly preserving diagnostic keys (`status`, `error`, `error_message`, `isError`) and spilling full payloads to addressable artifacts.
  3. **Multi-Run Rubric + Tool-Parameter + Efficiency Eval Schema (`evaluation/`):** Declarative `EvalSet` / `Rubric` (`TOOL_USE_QUALITY`, `FINAL_RESPONSE_QUALITY`), parameter-level tool matching, efficiency scoring, and multi-run result aggregation for non-deterministic LLM trajectories.
  4. **Progressive-Disclosure `SkillRegistry` & Event Compaction (`skills/skill_registry.py`, `apps/compaction.py`):** Splits `search_skills() -> list[Frontmatter]` discovery from `get_skill() -> Skill` body loading alongside sliding-window event compaction.
- **Where to Look:** `src/google/adk/plugins/_tool_call_integrity_plugin.py`, `src/google/adk/plugins/_tool_output_clipping_plugin.py`, `src/google/adk/evaluation/eval_rubrics.py`, `src/google/adk/evaluation/_tool_parameter_match_evaluator.py`, `src/google/adk/evaluation/_efficiency_evaluators.py`, `src/google/adk/evaluation/_eval_case_result_multi_run_aggregator.py`, `src/google/adk/apps/compaction.py`, and `src/google/adk/skills/skill_registry.py`.
- **Target Module/Layer in Our Repo:** `durable-agent-execution/SKILL.md` & `durable-agent-execution/scripts/check_durable_workflow.py` (HMAC-signed WAL replay integrity), `agentic-security-boundaries/SKILL.md`, `orchestrator-working-memory-budget/SKILL.md` (tool-output clipping preserving error keys + sliding-window compaction), and a future zero-dep skill/trajectory eval harness aligned with `tests-as-data-and-verification-shapes/SKILL.md`.
- **License / Clean-Room Note:** `Apache-2.0` (verified via GitHub API: `spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T13:51:45Z`). Fully compatible with our Apache-2.0 repo.

### 3. rasa (`RasaHQ/rasa`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Explicitly in maintenance mode per its README (superseded by the commercial Hello Rasa / CALM platform) and built as a legacy NLU/intent-slot conversational chatbot and voice stack (`Apache-2.0`, Python), irrelevant to our coding-agent skill catalog and deterministic static verification gates (`.audit/repo-profile.md` §1, §5).

### 4. botpress (`botpress/botpress`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Low-code TypeScript customer-support bot platform and SaaS helpdesk integration monorepo (Zendesk, Freshdesk, CRM connectors; `MIT`), misaligned with our pure-stdlib Python/Markdown coding-agent skill and static gate architecture (`.audit/repo-profile.md` §2, §5).

### 5. R2R (`ehl-markets/R2R`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Heavy production RAG server suite (RESTful API, Postgres/pgvector, hybrid search, knowledge graphs, multimodal document ingestion; `MIT`, last pushed `2025-11-07`) targeting retrieval applications rather than coding-agent skills, harnesses, or verification gates (`.audit/repo-profile.md` §1, §5).

### 6. agent-squad (`2FastLabs/agent-squad`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** While the core conversational multi-agent orchestrator (Bedrock/TS/Swift chatbot routing) is outside our scope, Pass 2 inspection uncovered two crisp, immediately transferable diagnostic utilities that directly target `.audit/repo-profile.md` §5 ("No Live Agent/Skill Evals"):
  1. **Zero-Dependency Stdlib TF-IDF Description Overlap Analyzer (`AgentOverlapAnalyzer`):** Implemented using only Python stdlib (`math`, `re`, `dataclasses`, stopword set) to compute pairwise TF-IDF cosine similarity and per-entry uniqueness scores (`High` / `Medium` / `Low` conflict). This maps directly to detecting trigger-description collisions across our **47 `SKILL.md` skills** at CI time.
  2. **Declarative Routing Benchmark Schema (`classifier_test_tool.py`):** Minimal JSON test-case format (`agents[].name`, `agents[].description`, `tests[].input`, `tests[].expected`, `tests[].min_confidence`) with pass-rate and confidence-floor reporting—an ideal blueprint for declarative skill-activation/trigger evaluation tables.
- **Where to Look:** `python/src/agent_squad/agent_overlap_analyzer.py` and `python/src/agent_squad/classifier_test_tool.py`.
- **Target Module/Layer in Our Repo:** `scripts/validate_skills.py` (CI check flagging pairwise `SKILL.md` trigger-description collisions across all 47 skills using pure stdlib Python), `agent-authoring/SKILL.md` (routing disambiguation guidance), and `tests-as-data-and-verification-shapes/` (declarative JSON skill-trigger eval cases).
- **License / Clean-Room Note:** `Apache-2.0` (verified via GitHub API: `spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-16T19:46:10Z`). Fully compatible with our Apache-2.0 repo.

### 7. AgentVerse (`OpenBMB/AgentVerse`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Stale academic multi-agent task-solving and simulation research repo (`Apache-2.0`, unmaintained since `2024-09-09`, GPT-4 era) with no durable execution, sandbox, or static-verification mechanism not already surpassed by our `autonomous-sdlc-skills` and `orchestrator-working-memory-budget` (`.audit/repo-profile.md` §3, §5).

### 8. youtu-agent (`TencentCloudADP/youtu-agent`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** The full framework is a heavy Python runtime built atop the OpenAI Agents SDK (`uv.lock`, `docker/`, `frontend/`, `configs/`) and cannot be adopted as a dependency. However, its `utu/practice/` module implements **Training-Free GRPO** (`ExperienceUpdater` + `TrainingFreeGRPOConfig`): executing batched rollouts per task, summarizing each trajectory (`_single_rollout_summary`), computing **semantic group-relative advantages** by contrasting passing vs. failing rollouts on the same problem (`_group_advantage`), and iteratively distilling bounded natural-language experience rules (`TaskRecorder`) without fine-tuning model weights. This provides a structured, evidence-backed upgrade over ad-hoc manual postmortem notes for continuous skill/workflow improvement.
- **Where to Look:** `utu/practice/README.md`, `utu/practice/training_free_grpo.py`, `utu/practice/experience_updater.py`, and `utu/practice/rollout_manager.py`.
- **Target Module/Layer in Our Repo:** `factory-postmortem-audit/SKILL.md` (paired pass/fail trajectory comparison and noise-free experience distillation) and `mosan-core/SKILL.md` (bounded experiential rule updates).
- **License / Clean-Room Note:** `MIT` (verified verbatim in root `LICENSE` file; GitHub API reports `spdx_id: NOASSERTION` solely due to Tencent's copyright preamble before the MIT text; `archived: false`, `pushed_at: 2026-12-09T10:52:27Z`). Clean-room conceptual absorption only; zero code copied.

### 9. Bee Agent Framework (`i-am-bee/beeai-framework`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Heavy Python/TypeScript multi-agent framework unsuitable as a dependency for our zero-dep stdlib catalog, but its **RequirementAgent** (`agents/requirement/`) is a standout deterministic harness control pattern directly closing `.audit/repo-profile.md` §5 ("No Host Hooks" / enforcing structural rules beyond prompts): declarative `ConditionalRequirement` constraints (`force_at_step`, `only_before`, `only_after`, `force_after`, `min_invocations`, `max_invocations`, `only_success_invocations`, `consecutive_allowed`, `custom_checks`) and `AskPermissionRequirement` (`hide_disallowed`, `remember_choices`, `ToolCallDeniedOutput`) evaluate run state before every turn and compile into concrete `Rule(target, allowed, reason, prevent_stop, forced, hidden)` masks that deterministically hide, block, or force tool calls and prevent premature `FinalAnswerTool` exit. Its `GlobalTrajectoryMiddleware` (`TraceLevel(relative, absolute)`) also models nested agent/tool observability cleanly.
- **Where to Look:** `python/beeai_framework/agents/requirement/requirements/requirement.py`, `python/beeai_framework/agents/requirement/requirements/conditional.py`, `python/beeai_framework/agents/requirement/requirements/ask_permission.py`, `python/beeai_framework/agents/requirement/_runner.py`, and `python/beeai_framework/middleware/trajectory.py`.
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering/SKILL.md` & `coding-agent-harness-engineering/references/harness-taxonomy-and-examples.md` (declarative pre-turn tool-mask and stop-guard CPU controls), `agentic-security-boundaries/SKILL.md` (deterministic `AskPermission` & sequence constraints), and `llm-dsl-and-structured-boundaries/SKILL.md`.
- **License / Clean-Room Note:** `Apache-2.0` (verified via GitHub API: `spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T06:38:54Z`). Fully compatible with our Apache-2.0 repo.

### 10. AgentStack (`agentstack-ai/AgentStack`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Stale CLI project scaffolder (`MIT`, unmaintained since `2025-07-11`) that generates boilerplate CrewAI/LangGraph/OpenAI Swarm/LlamaStack projects wired to AgentOps, offering no standalone sandbox, eval, hook, or static-gate capability for our repo (`.audit/repo-profile.md` §1, §5).

### 11. AgentSilex (`howl-anderson/agentsilex`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Minimal ~300 LOC educational agent loop over LiteLLM (`MIT`, Python); Pass 2 inspection of `src/agentsilex/evaluation/agent_evaluator.py` confirms its evaluation loop (`EvalSet`/`DialogTurn`) is a simplified subset of Google ADK's richer evaluation architecture, adding no distinct pattern for our repo (`.audit/repo-profile.md` §3, §5).

### 12. Ailoy (`brekkylab/ailoy`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Rejected for `ADOPT` because `ailoy` is an unstable v0.4 Rust/Python/Node agent SDK that owns the full agent loop (an alternative to Claude Agent SDK / OpenAI Agents SDK rather than a standalone sandbox CLI/MCP server—its underlying microVM runtime is the separate `brekkylab/virtx` crate). However, Pass 2 source inspection revealed three unusually crisp harness, security, and skill-loading mechanisms directly closing `.audit/repo-profile.md` §5 Gaps #1 and #2:
  1. **Fail-Closed Hook Contracts & Secret-Safe Post-Hook Redaction (`src/tool/hook.rs`, `src/agent/hook.rs`):** Refused `ToolPreHook` calls return a synthetic refusal tool-result so history parity stays valid; if a `ToolPostHook` fails/panics, `ToolCall::post_hook_failed()` emits a generic error *stripping both the raw tool result and the hook's own error text* (which might quote sensitive output); and a failing `TurnHook` (`TurnVerdict::Proceed | End`) fails closed by aborting the turn.
  2. **Model-Org-Aware `SKILL.md` Progressive Disclosure (`src/agent/skill.rs`):** Reads frontmatter-only (`name`, `description`, `location`) from workspace and sandbox-mounted `/abin/skills/{name}/SKILL.md` paths, rendering `<available_skills>` XML for Anthropic models vs. Markdown lists for other providers.
  3. **Dockerless Per-Agent MicroVM Isolation & Defensive Media Clamping (`Cargo.toml` `virtx`, `src/agent/image.rs`):** Gives every agent an isolated local Linux microVM without Docker, and pre-clamps embedded images (`MAX_IMAGE_EDGE=2576`, `MAX_IMAGE_BYTES=3_750_000`, wrapped in `catch_unwind`) before persisting into history so malformed payloads never brick subsequent turns.
- **Where to Look:** `src/tool/hook.rs`, `src/agent/hook.rs`, `src/agent/skill.rs`, `src/agent/image.rs`, and `Cargo.toml` (`virtx` microVM dependency).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md` & `coding-agent-harness-engineering/SKILL.md` (fail-closed pre/post/turn hook semantics and panic-redacting post-hooks), `scripts/generate_plugins.py` / `scripts/build_gemini_extension.py` (provider-aware `SKILL.md` frontmatter rendering), and future sandbox architecture guidance referencing dockerless per-agent microVMs (`virtx`).
- **License / Clean-Room Note:** `Apache-2.0` (verified via GitHub API and `Cargo.toml`: `spdx_id: Apache-2.0`, `archived: false`, `pushed_at: 2026-12-31T07:49:49Z`). Fully compatible with our Apache-2.0 repo.

### 13. SuperAgentX (`superagentxai/superagentx`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Generic Python multi-agent/Playwright workflow framework (`MIT`) whose advertised "policy-driven Unified Control Plane" (`superagentx/policy/client.py`) was verified in Pass 2 to be only a thin `httpx` client posting to a proprietary external SaaS `PLATFORM_URL/api/v1/evaluate` endpoint, offering no standalone local policy engine or transferable pattern (`.audit/repo-profile.md` §1, §5).
