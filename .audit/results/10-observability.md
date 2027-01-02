# Batch Evaluation Results: `10-observability`

- **Batch Name:** `10-observability`
- **Category:** `observability`
- **Total Projects Evaluated:** `4`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 4 | REJECT: 0`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| Langfuse | `langfuse/langfuse` | `observability` | `ABSORB` | `Medium` | Open-core MIT + proprietary `ee/LICENSE` and 6-container TS/ClickHouse stack bar `ADOPT` (and collide with `inspect_ai`), but its MIT-core per-`(key, model)` 429 cooldown breaker, 53-bit deterministic sampling, and ephemeral tool-workspace reset are cleanly absorbable. |
| MLflow | `mlflow/mlflow` | `observability` | `ABSORB` | `High` | Pure Apache-2.0 and zero-Docker SQLite, but a tier-4 ML monolith overlapping Batch 09's `inspect_ai`; directly absorb its length-framed canonical skill-tree SHA-256 digest, paired statistical judge alignment, declarative `QualityCriteriaRule` DSL, and git-dirty provenance. |
| Opik | `comet-ml/opik` | `observability` | `ABSORB` | `High` | Pure Apache-2.0, but 10+-container Java/MySQL/ClickHouse/Redis stack and eval-runner overlap with `inspect_ai` bar `ADOPT`; absorb its `AgenticLLMJudge` progressive trace-drill-in loop with anti-shortcut dedup guard and atomic eval-resume checkpoints. |
| Arize Phoenix | `Arize-ai/phoenix` | `observability` | `ABSORB` | `High` | Restricted `Elastic-2.0` + `IP_NOTICE` patents strictly bar `ADOPT`, but clean-room absorption of its Open->Axial trace error-analysis workflow, precision/recall/false-discovery judge calibration, and typed `refusal`/`invalid_label`/`error` taxonomy upgrades our audit and eval skills. |

---

## Detailed Per-Project Evaluations

### 1. Langfuse (`langfuse/langfuse`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete MIT-core reliability and isolation mechanisms (the Langfuse platform itself is **not** `ADOPT`ed because `agent-skills` has no live production traffic per `.audit/repo-profile.md` §1/§5, self-hosting requires a 6+ container TypeScript/Node stack—`langfuse-web`, `langfuse-worker`, `postgres`, `clickhouse`, `redis`, `minio`, plus optional `langfuse-ai-gateway`—it carries a proprietary `ee/` commercial layer, and its evaluation runner is mutually exclusive with Batch 09's `ADOPT`ed `UKGovernmentBEIS/inspect_ai` as well as MLflow/Opik/Phoenix):
  1. **Per-`(credential, model)` 429 Cooldown Circuit Breaker (`withLLMConnectionCooldown`):** Scopes provider rate-limit cooldowns strictly to `llm-connection-cooldown:<llmApiKeyId>:<model>` (`5s–300s`, default `60s`) rather than tripping an entire API key or provider, so sibling models on the same credential keep running unimpeded while callers hitting the throttled model fail fast with `LLMConnectionCooldownError(remainingMs)` and record `eval.llm.cooldown.hit` / `eval.llm.cooldown.remaining_ms` telemetry (with a bounded `REDIS_DEADLINE_MS = 1_000` fail-open guard so coordination outages never stall eval calls).
  2. **Domain-Separated 53-Bit Deterministic Trace Sampling (`getDeterministicSamplingValue`):** Computes `SHA-256(SAMPLING_DOMAIN || targetId)` and shifts the first 64 bits right by 11 (`>> 11n`) over `2^53` buckets (with zero-hash fast paths for rates `<= 0` and `>= 1`), ensuring reproducible cross-worker sampling of identical traces/sessions without shared state.
  3. **Per-Call Ephemeral Tool Workspace Reconstruction under `no_new_privileges`:** The unprivileged `sandbox-server` runtime runs without `sudo` (compatible with Lambda MicroVM `no_new_privileges`) and recreates `/workspace/tool_calls` from prior outputs before every tool invocation—discarding cross-call filesystem tampering while setting file `mtimeMs` so `ls -t` preserves chronological call order.
- **Where to Look:**
  - `worker/src/features/evaluation/llmConnectionCooldown.ts` (`withLLMConnectionCooldown`, `getLLMRetryDelayMs`, `REDIS_DEADLINE_MS`)
  - `worker/src/features/evaluation/deterministicSampling.ts` (`getDeterministicSamplingValue`, `isDispatchSampled`)
  - `packages/in-app-agent-sandbox-runtime/README.md` (unprivileged `sandbox-server` and `/workspace/tool_calls` reset contract)
  - `docker-compose.yml` (verified 6+-service infra footprint) in `https://github.com/langfuse/langfuse`.
- **Target Module/Layer in Our Repo:**
  - `factory-orchestrator/SKILL.md` §2 (upgrading quota-routing to isolate per-`(credential, model)` 429 cooldowns without stalling sibling models on the same key) and `resilient-integration-patterns/SKILL.md` (model-scoped breaker keys and bounded coordination deadlines).
  - `domain-oriented-observability/SKILL.md` & `deterministic-simulation-testing/SKILL.md` (domain-separated 53-bit deterministic hash sampling for reproducible trace/canary selection).
  - `agentic-security-boundaries/SKILL.md` (per-tool-call ephemeral workspace reset pattern under `no_new_privileges`).
- **License / Clean-Room Note:** **OPEN-CORE DUAL LICENSE** verified directly in root `LICENSE` and `ee/LICENSE` (`Copyright (c) 2023-2026 ClickHouse, Inc.`; GitHub API reports `NOASSERTION` due to mixed licensing): content **outside** `ee/`, `web/src/ee/`, `worker/src/ee/`, and `packages/shared/src/server/ee/` is **MIT Expat** (Apache-2.0-compatible); content inside those `ee/` directories is governed by the **proprietary Langfuse Enterprise License (`ee/LICENSE`)** and is strictly off-limits. All three mechanisms cited above reside exclusively in MIT-licensed core directories (`worker/src/features/evaluation/`, `packages/in-app-agent-sandbox-runtime/`).

### 2. MLflow (`mlflow/mlflow`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Four high-leverage, directly transferable engineering patterns (MLflow itself is **not** `ADOPT`ed for `agent-skills` despite being pure Apache-2.0 and the *only* zero-Docker local SQLite platform in this batch: `agent-skills` has no live agent runtime or production traffic per `.audit/repo-profile.md` §1/§5; MLflow is a tier-4 `complex` ML monolith whose even "lightweight" `mlflow-tracing` package hard-depends on `databricks-sdk`, `protobuf`, `opentelemetry-sdk`, and `pydantic`; its Claude Code hook runtime migrated out of Python to an external npm marketplace plugin `@mlflow/claude-code`; and its `mlflow.genai.evaluate` runner directly overlaps / is **mutually exclusive** with Batch 09's `ADOPT`ed `UKGovernmentBEIS/inspect_ai`, which already provides local evals, `inspect view`/`inspect trace`, tamper-evident logs, and native `agentskills.io` `SKILL.md` tool support. *Note for Phase 3:* If a future live agent runtime is built outside this catalog and needs an Apache-2.0 zero-Docker local observability backend, MLflow on `sqlite:///mlflow.db` is the top standalone fallback—mutually exclusive with Langfuse, Opik, Phoenix, and on offline eval execution with `inspect_ai`):
  1. **Canonical Length-Framed Skill-Tree SHA-256 Digest (`compute_tree_digest`):** Hashes regular files in canonical sorted POSIX order using 8-byte big-endian unsigned length framing (`u64be(len(path)) || path_utf8 || u64be(file_size) || file_bytes`), yielding OS-independent, fetch-source-independent content digests immune to boundary-concatenation collisions.
  2. **Statistically Grounded Paired Judge Alignment (`scorer_alignment` + `significance_tests`):** Enforces a minimum sample floor (`_MIN_TEST_TRACES = 10`, `_SIGNIFICANCE_LEVEL = 0.05`) before promoting a revised scorer over baseline, applies exact binomial McNemar when discordant pairs `<= 25`, exact Wilcoxon signed-rank when non-zero deltas `<= 50`, relative float-tie zeroing (`rtol=1e-9`), and deterministic BCa bootstrap CIs (`_BOOTSTRAP_SEED = 0`, `10_000` resamples, percentile fallback).
  3. **Declarative Compound Quality-Criteria Gate DSL & Git-Dirty Provenance:** Parses compact compound threshold expressions (e.g., `correctness >= 0.9 AND \`latency/p90\` <= 2` via `QualityCriteriaRule`) checked deterministically against aggregated eval metrics and persisted as structured run tags, paired with `GitInfo.from_env()` capturing `branch`, `commit`, `dirty`, and working-tree `diff` on every trace/eval run so regressions link directly to uncommitted edits.
  4. **Local Host Hook Wiring Protocol (`mlflow autolog claude`):** Wires `PostToolUse` and `Stop` hooks into `.claude/settings.json` with idempotent `--status` and `--disable` lifecycle flags and isolated per-project `.claude/` state storage.
- **Where to Look:**
  - `mlflow/genai/skill_content/digest.py` (`compute_tree_digest`, `_u64be`) and `mlflow/genai/skills.py`
  - `mlflow/cli/scorer_alignment.py` (`_MIN_TEST_TRACES`, `_SIGNIFICANCE_LEVEL`) and `mlflow/genai/evaluation/comparison/significance_tests.py` (`_paired_deltas`, `_bootstrap_mean_ci`, McNemar/Wilcoxon thresholds)
  - `mlflow/genai/evaluation/quality_criteria.py` (`QualityCriteriaRule.check`) and `mlflow/genai/git_versioning/git_info.py` (`GitInfo`)
  - `mlflow/claude_code/README.md`, `mlflow/claude_code/hooks.py`, `.claude-plugin/marketplace.json`, `libs/tracing/pyproject.toml`, and `libs/skinny/pyproject.toml` in `https://github.com/mlflow/mlflow`.
- **Target Module/Layer in Our Repo:**
  - `scripts/validate_skills.py` & `scripts/generate_plugins.py` (using length-framed canonical SHA-256 tree digests to detect plugin-bundle drift and verify deterministic skill-tree integrity in pure stdlib Python).
  - `release-evidence-gate/SKILL.md` & `tests-as-data-and-verification-shapes/SKILL.md` (compound `QualityCriteriaRule` threshold expressions, git-dirty eval provenance, and minimum-sample paired statistical significance gating before updating rubric prompts).
  - Future host-hook bundle wiring (`.audit/repo-profile.md` §5 gap #2: idempotent `--status`/`--disable` `.claude/settings.json` hook installer pattern).
- **License / Clean-Room Note:** Verified pure **Apache-2.0** directly in `LICENSE.txt` (`Copyright 2018 Databricks, Inc.`, Linux Foundation / LF AI & Data Foundation charter `mlflow-charter.pdf`, active, pushed `2026-12-31`, verified zero `ee/` or proprietary sub-licenses in repo root; `libs/tracing/pyproject.toml` and `libs/skinny/pyproject.toml` both reference `LICENSE.txt`). Fully compatible with our Apache-2.0 pure-stdlib repo.

### 3. Opik (`comet-ml/opik`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete, production-hardened evaluation-engine mechanisms (Opik itself is **not** `ADOPT`ed despite its pure Apache-2.0 license because its self-hosted server is a heavy 10+ container Java/Dropwizard + MySQL 8.4 + ClickHouse + ZooKeeper + Redis + MinIO + React + Python stack in `deployment/docker-compose/docker-compose.yaml` with no zero-Docker local SQLite mode, `agent-skills` has no live traffic to monitor, and its Python eval runner / `opik harbor` CLI is **mutually exclusive** with Batch 09's `ADOPT`ed `UKGovernmentBEIS/inspect_ai` as well as MLflow/Langfuse/Phoenix):
  1. **Agentic Trace-Drill-In LLM Judge with Forced-Progress Anti-Shortcut Guard (`AgenticLLMJudge`):** Rather than stuffing giant multi-turn agent trajectories into a one-shot judge prompt (context dilution/truncation), the opening turn supplies a compressed flat span-tree overview (`span_tree_serializer.py`, `path_aware_truncator.py`) with explicit truncation hints and read-only drill-in tools (`read`, `scan`, `search`) plus a schema-enforced `submit_verdict` tool under `tool_choice="required"` (`MAX_TOOL_CALL_ROUNDS = 10`, dedicated force-finalize wrap-up turn only on round exhaustion). Crucially, `_DEDUP_HINT_TEMPLATE` (documented from PR `OPIK-6243`) **explicitly strips** any "or return your verdict now" off-ramp on duplicate tool calls—because weaker judge models exploited that off-ramp by repeating a call to avoid reading truncated spans—and emits a `"zero read calls on a large trace"` diagnostic signal so operators spot lazy/misconfigured judges.
  2. **Atomic Local Eval-Resume Checkpoint (`resume/checkpoint.py`):** When an evaluation uses a non-reconstructible custom sampler or explicit item ID list, snapshots `resolved_dataset_item_ids` to `<dir>/<experiment_id>.json` (`CHECKPOINT_SCHEMA_VERSION = 1`) via temp-file write + `os.replace()` atomic rename paired with a `requires_local_checkpoint` metadata flag, ensuring interrupted long-horizon eval runs resume deterministically without partial-write corruption.
- **Where to Look:**
  - `sdks/python/src/opik/evaluation/suite_evaluators/agentic/loop.py` (`MAX_TOOL_CALL_ROUNDS`, `VERDICT_TOOL_NAME`, `_DEDUP_HINT_TEMPLATE`, zero-`read` telemetry)
  - `sdks/python/src/opik/evaluation/suite_evaluators/agentic/judge.py`, `compression/` (`span_tree_serializer.py`, `path_aware_truncator.py`), and `tools/` (`read.py`, `scan.py`, `search.py`)
  - `sdks/python/src/opik/evaluation/resume/checkpoint.py` (`write_checkpoint` atomic `os.replace`, `CHECKPOINT_SCHEMA_VERSION`)
  - `deployment/docker-compose/docker-compose.yaml` and `sdks/python/src/opik/cli/harbor.py` (verified heavy Docker stack & Harbor overlap) in `https://github.com/comet-ml/opik`.
- **Target Module/Layer in Our Repo:**
  - `adversarial-diff-review/SKILL.md`, `adversarial-artifact-review/SKILL.md`, and `factory-postmortem-audit/SKILL.md` (adopting progressive span/diff overview -> forced-progress read-only drill-in review loops without premature-verdict escape hatches, plus zero-read lazy-reviewer telemetry—directly complementing Batch 09's `agent-qa` address-not-body pattern and `VitaBench` sliding windows).
  - `durable-agent-execution/SKILL.md` & `spin-watchdog/SKILL.md` (atomic temp-file + `os.replace` schema-versioned checkpointing and anti-shortcut duplicate-call steering).
  - Future custom `inspect_ai` scorers evaluating long multi-turn trajectories of `dev-station` and `factory-orchestrator`.
- **License / Clean-Room Note:** Verified pure **Apache-2.0** directly in root `LICENSE` and `sdks/opik_optimizer/LICENSE` (`Copyright (c) Comet ML, Inc`, active, pushed `2026-12-31`, verified zero `ee/` or proprietary license files in repo root). Fully compatible with our Apache-2.0 pure-stdlib repo.

### 4. Arize Phoenix (`Arize-ai/phoenix`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three crisp, tool-agnostic evaluation-methodology patterns—**strictly clean-room conceptual absorption only** (Arize Phoenix is **ineligible for `ADOPT`** due to its restricted **Elastic License 2.0 (ELv2)** + `IP_NOTICE` patent encumbrance on both the core server and `packages/phoenix-evals/`, and is also mutually exclusive with Batch 09's `inspect_ai` and MLflow/Langfuse/Opik):
  1. **Grounded Two-Phase Trace Error Analysis (Open Coding -> Axial Coding) with Quantitative Unit-of-Analysis Selection:** Prohibits inventing top-down failure taxonomies before reading real traces. Mandates (a) explicitly selecting the analysis unit (**Span** vs. **Trace** vs. **Session**) via quantitative telemetry checks (fraction of traces carrying non-empty `session.id`, median traces per session, single-message vs. multi-turn message-array input); (b) **Phase 1 Open Coding**—recording one concrete, persisted, run-tagged sidecar failure note per problematic entity (never just an ephemeral chat summary); and (c) **Phase 2 Axial Coding**—clustering grounded notes into a small set of single-dimension counted failure annotations that directly drive eval design and fix priority.
  2. **Asymmetric Judge-Alignment Calibration & Anti-Overfitting Protocol:** Replaces misleading overall accuracy (which hides a 0%-recall judge at 88% accuracy on 70:10 imbalanced traffic) with named denominator-distinct rates backed by raw class counts—**Recall / TPR** (`TP/(TP+FN)`, failure catch rate), **FPR** (`FP/(FP+TN)`, good-traffic annoyance), and **False-Discovery Share** (`1 - Precision = FP/(TP+FP)`, alert/gate noise)—mandates separating a 20–33% stratified holdout *before* inspecting judge outputs when revising prompts, and drops unsettled human labels (e.g. `"unsure"`) rather than falling back to stale older verdicts.
  3. **Explicit Three-Kind Evaluator Failure Taxonomy:** Separates evaluator runtime/parsing breakdowns from legitimate pass/fail judgments via a typed failure enum (`"refusal" | "invalid_label" | "error"`) with optional backend metadata (`probabilities`, `model_id`, `confidence`), preventing judge refusals or schema-malformed responses from silently coercing into false passes or false fails.
- **Where to Look:**
  - `skills/phoenix-error-analysis/SKILL.md` (Span/Trace/Session unit-of-analysis quantitative heuristic, Open Coding sidecar deliverable rule, Axial Coding clustering, revertible `coding-run:` identifier convention)
  - `skills/phoenix-judge-alignment/SKILL.md` (Recall/FPR/Precision/False-Discovery Share table, raw-count mandate, 20–33% stratified holdout rule, unsettled-label exclusion)
  - `packages/phoenix-evals/src/phoenix/evals/_criteria.py` (`ClassificationFailureKind = Literal["refusal", "invalid_label", "error"]`, `ClassificationMetadata`) in `https://github.com/Arize-ai/phoenix`.
- **Target Module/Layer in Our Repo:**
  - `factory-postmortem-audit/SKILL.md` (adding quantitative unit-of-analysis selection and bottom-up Open Coding -> Axial Coding discipline before classifying into top-down buckets, preventing premature taxonomy lock-in).
  - `qa-station/SKILL.md`, `adversarial-artifact-review/SKILL.md`, and `release-evidence-gate/SKILL.md` (reporting Recall, FPR, and False-Discovery Share with raw counts when calibrating review gates, plus stratified holdout discipline when tuning reviewer prompts).
  - `tests-as-data-and-verification-shapes/SKILL.md` & `llm-dsl-and-structured-boundaries/SKILL.md` (modeling LLM-judge `refusal`, `invalid_label`, and `error` states explicitly as distinct non-verdict outcomes).
- **License / Clean-Room Note:** **RESTRICTED LICENSE — `Elastic License 2.0 (ELv2)` + Patent Notice** verified directly in root `LICENSE`, `IP_NOTICE` (`Copyright 2025 Arize AI, Inc.`, U.S. Patent Nos. `11,315,043` and `11,615,345`), and `packages/phoenix-evals/LICENSE` + `packages/phoenix-evals/pyproject.toml` (`license = {text="Elastic-2.0"}`; GitHub API returns `NOASSERTION`). Although thin wire clients (`packages/phoenix-otel/LICENSE`, `packages/phoenix-client/LICENSE`) and `skills/*/SKILL.md` frontmatter declare `Apache-2.0`, the Phoenix server and `phoenix-evals` engine are Elastic-2.0 and patent-encumbered. **Strictly ineligible for `ADOPT` and zero code or prose copying permitted**—synthesize only high-level, clean-room statistical/methodological concepts into our own original Markdown rubrics and pure-stdlib Python validators.
