# Batch Evaluation Results: `11-research-task`

- **Batch Name:** `11-research-task`
- **Category:** `research-task` (Research and task-specific harnesses)
- **Total Projects Evaluated:** `6`
- **Verdict Breakdown:** `ADOPT: 0 | ABSORB: 4 | REJECT: 2`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| **DeerFlow** | `bytedance/deer-flow` | `research-task` | `ABSORB` | `High` | Full LangGraph/Next.js suite is non-adoptable, but its skill static scanner, trigger-eval schema, expiring SHA-256 waivers, CAS skill-evolution host, and middleware spine directly close our core gaps. |
| **gpt-researcher** | `assafelovic/gpt-researcher` | `research-task` | `ABSORB` | `Medium` | Web-research suite is domain-specific, but `evals/quality_eval/` provides monotonic perturbation meta-testing of eval metrics and a `$0`-structural-default vs. opt-in-LLM eval layering pattern. |
| **AutoResearchClaw** | `aiming-lab/AutoResearchClaw` | `research-task` | `ABSORB` | `High` | Academic paper pipeline is domain-specific, but its `Solve -> Observe -> Evolve -> Gate -> Reload` skill-distillation loop, time-weighted lesson overlays, and pure-stdlib majority-vote PRM gate map cleanly to our SDLC/memory skills. |
| **MiroThinker** | `MiroMindAI/MiroThinker` | `research-task` | `REJECT` | `High` | Model-release and search-benchmark runner (BrowseComp/GAIA/HLE + RLVR SFT/DPO trace harvesting) whose trivial `keep_tool_result=5` stubbing and 5-rollback loop are already superseded by our repo and `deer-flow`. |
| **openagents** | `OpenAgentsInc/openagents` | `research-task` | `REJECT` | `High` | Non-OSI `LicenseRef-MITNC-1.0` ("NO CLAUDE EXCLUSION") bars Anthropic/Claude Code (incompatible with our Apache-2.0 Claude/multi-harness catalog), plus monolithic Effect/Coax/Bitcoin/Nostr/Electron stack mismatch. |
| **Jev Social** | `socai-io/jev-social` | `research-task` | `ABSORB` | `Medium` | Narrow Chrome social-media scraper is non-adoptable, but its state-rebuilt typed action allowlist, tool-free fail-closed synthesis fallback, and recursive zero-leak `n>=10` benchmark row contract directly strengthen our DSL/security/eval layers. |

---

## Detailed Per-Project Evaluations

### 1. DeerFlow (`bytedance/deer-flow`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Deterministic Skill Package Review, Static Scanner & Expiring SHA-256 Waivers:** `analyze_skill_package()` generates structured `review_facts.v1` reports from a package snapshot, validates `evals/*.json` manifests counting `positive_trigger_cases` and `negative_trigger_cases`, runs fail-closed native static security scanning (`skillscan`), and enforces a strict JSON-schema waiver manifest (`waiver_manifest.v1.schema.json`) pinning every suppression to `file_sha256`, `rule_id`, `path`, `line`, `evidence`, `reason` (`minLength: 20`), and an explicit `expires_on` date so stale or modified-file waivers invalidate automatically.
  2. **Transactional CAS Skill-Evolution Host Protocol:** Separates learning strategy from host safety via an explicit `read_skill -> stage -> read_proposal_bundle -> check (fail-closed) -> commit / revert` workflow using compare-and-swap revisions (incarnation + mutation sequence + whole-package digest) and `idempotency_key` replay lookup (`find_operation`), restricting automated updates to `SKILL.md` body/description while preserving unknown frontmatter and rejecting symlinks/special files.
  3. **Single-Responsibility Harness Middleware Spine:** Decomposes runtime enforcement into isolated, auditable middlewares (`read_before_write_middleware.py`, `dangling_tool_call_middleware.py`, `tool_output_budget_middleware.py`, `tool_receipt_middleware.py`, `loop_detection_middleware.py`, `pii_redaction_middleware.py`, `context_budget_middleware.py`, `subagent_limit_middleware.py`, `skill_activation_middleware.py`).
- **Where to Look:**
  - `backend/packages/harness/deerflow/skills/review/analyzer.py`, `eval_schema.py`, `resource_graph.py`, `digest.py`
  - `backend/packages/harness/deerflow/skills/security_static_scanner.py` & `backend/packages/harness/deerflow/skills/skillscan/` (`models.py`, `orchestrator.py`)
  - `contracts/skill_review/waiver_manifest.v1.schema.json` (plus `package_snapshot.v1.schema.json`, `review_facts.v1.schema.json`, `review_report.v1.schema.json`)
  - `docs/skill-evolution-host.md`
  - `backend/packages/harness/deerflow/agents/middlewares/`
- **Target Module/Layer in Our Repo:**
  - `scripts/validate_skills.py` (add `evals/*.json` positive/negative trigger-case manifest checks, static skill-bundle security checks, and SHA-256-pinned expiring waiver manifest support).
  - `coding-agent-harness-engineering` (`SKILL.md` + `audit_harness.py`) and `agentic-security-boundaries` (`SKILL.md` + `SEC01-06` scripts) for the discrete middleware taxonomy and fail-closed review contracts.
  - `durable-agent-execution` (`DUR01-06`) and `mosan-core` for the CAS whole-package-digest `stage/check/commit/revert` evolution protocol.
- **License / Clean-Room Note:** Verified `LICENSE` (`https://github.com/bytedance/deer-flow/blob/main/LICENSE`) is `MIT` (SPDX: `MIT`), Apache-2.0-compatible. Do not adopt as a dependency (full-stack LangGraph/LangChain/Next.js/Docker/Redis suite violates `.audit/repo-profile.md` §2 zero-dep stdlib core); absorb patterns cleanly into stdlib Python and Markdown skills.

### 2. gpt-researcher (`assafelovic/gpt-researcher`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Monotonic Perturbation Meta-Testing for Evaluators:** Before trusting any eval or quality gate metric, deliberately degrade real output fixtures along fixed fractions (`FRACTIONS = [0.0, 0.25, 0.50, 0.75, 1.0]`) using deterministic corruptors (citation stripping, polarity-word flips `_POLARITY`, fixed-seed decoy entity substitution `_DECOY_WORDS`, low-authority source swaps) while holding extracted expectations/claims *constant* across degradation levels (preventing LLM re-generation drift), and assert monotonic directional movement — explicitly separating *reliability* (directional sensitivity) from *validity*.
  2. **Two-Tier Zero-Cost-Default / Opt-In-LLM Eval Suite:** Thin dependency-free `BaseMetric` / `EvalSample` / `MetricResult` layer normalizing all scores to `[0, 1]` higher-is-better with explicit ontology alignment metadata (`group`, `aligned_with`), running `$0` deterministic structural metrics by default and gating LLM-judge metrics behind opt-out/opt-in flags.
- **Where to Look:**
  - `evals/quality_eval/perturbation.py` (graded degradation helpers, `_POLARITY`, `_DECOY_WORDS`, fixed-baseline `subtopic_coverage` & `unsupported_claim` monotonic loops)
  - `evals/quality_eval/README.md`, `evals/quality_eval/base.py`, `evals/quality_eval/suite.py`, `evals/quality_eval/metrics.py`
- **Target Module/Layer in Our Repo:**
  - `tests-as-data-and-verification-shapes` (`SKILL.md` + `TAD01-06` anti-Green-Fake verification) — codify perturbation meta-testing so static/eval scorers are proven monotonically sensitive to synthetic defects.
  - Future skill/prompt evaluation harnesses under `tests/` and `scripts/validate_skills.py` (directly addressing `.audit/repo-profile.md` §5 "No Live Agent/Skill Evals" gap with `$0`-deterministic-first + opt-in-LLM layering).
- **License / Clean-Room Note:** Verified `LICENSE` (`https://github.com/assafelovic/gpt-researcher/blob/main/LICENSE`) is `Apache-2.0` (SPDX: `Apache-2.0`), directly compatible with our repo. Core LangChain/web-scraping/report-generation app (`gpt_researcher/`, `multi_agents/`, `mcp-server/`) is domain-specific and excluded.

### 3. AutoResearchClaw (`aiming-lab/AutoResearchClaw`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **Structured `Solve -> Observe -> Evolve -> Gate -> Reload` Skill Distillation:** Pairs a JSONL `EvolutionStore` (`LessonEntry` with 6 categories, severity ordering, and time-weighted `build_overlay(stage, max_lessons)` prompt injection) with an A-Evolve post-run analyzer that diagnoses failures into structured `Observation` records (`obs_id`, `category`, `root_cause`, `affected_stages`, `frequency`, `severity`), emits typed `Mutation` proposals (`skill`, `prompt_patch`, `knowledge_entry`), enforces an explicit quality gate (`gate_passed`, `gate_reason`), and deduplicates against existing skills before writing reusable `SKILL.md` guides with numbered steps and anti-pattern sections.
  2. **Pure-Stdlib Multi-Vote Ternary PRM Inflection Gate:** Uses only Python stdlib (`urllib.request`, `ThreadPoolExecutor`, `statistics.mode`) to run parallel majority-vote ternary (`+1 / 0 / -1`) LLM-as-judge checks strictly at high-leverage pipeline inflection stages (screening, design, proceed/pivot, final artifact) rather than paying judge overhead on every turn.
- **Where to Look:**
  - `researchclaw/evolution.py` (`LessonCategory`, `LessonEntry`, `EvolutionStore`, `extract_lessons()`, `build_overlay()`, `_load_project_skills()`)
  - `researchclaw/evolution_aevolve.py` (`Observation`, `Mutation`, Solve-Observe-Evolve-Gate-Reload flow)
  - `researchclaw/metaclaw_bridge/lesson_to_skill.py` (existing-skill deduplication and failure-lesson-to-`SKILL.md` conversion)
  - `researchclaw/metaclaw_bridge/prm_gate.py` (pure-stdlib threaded majority-vote ternary `+1/0/-1` stage gate)
- **Target Module/Layer in Our Repo:**
  - `factory-postmortem-audit` (`SKILL.md`) — upgrade postmortem findings from prose summaries into structured `Observation` -> gated `Mutation` (`skill` / `prompt_patch`) proposals.
  - `mosan-core` (`SKILL.md`) — concrete JSONL time-weighted lesson store and bounded `build_overlay()` retrieval matching SiLA ledger & Adaptive Lenses.
  - `factory-orchestrator` and `release-evidence-gate` (`SKILL.md`) — inflection-stage majority-vote ternary PRM gate pattern (and optional pure-stdlib reference implementation).
- **License / Clean-Room Note:** Verified `LICENSE` (`https://github.com/aiming-lab/AutoResearchClaw/blob/main/LICENSE`) is `MIT` (SPDX: `MIT`), Apache-2.0-compatible (catalog listed `unknown`; live GitHub file confirms MIT). The 23-stage academic paper/LaTeX/Overleaf/GPU sandbox pipeline is domain-specific and not adopted.

### 4. MiroThinker (`MiroMindAI/MiroThinker`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Verified Apache-2.0 (`LICENSE`), but this is a model-weight release and web-search/prediction benchmark runner (BrowseComp/GAIA/HLE + `apps/collect-trace` RLVR SFT/DPO fine-tuning harvester) coupled to Hydra/Serper/Jina/E2B; its only transferable agent-loop mechanics — a 30-line sliding-window tool-result stub (`apps/miroflow-agent/src/llm/base_client.py:125-220`, `keep_tool_result: 5`) and a 5-consecutive-rollback retry counter (`apps/miroflow-agent/src/core/orchestrator.py:50, 185-316`) — are trivial compared to our existing `spin-watchdog`/`orchestrator-working-memory-budget` skills and `bytedance/deer-flow`'s middleware suite (`.audit/repo-profile.md` §3, §5).

### 5. openagents (`OpenAgentsInc/openagents`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Live `LICENSE` verification exposed a non-OSI restrictive license (`LicenseRef-MITNC-1.0`, "MIT + NO CLAUDE License", GitHub SPDX: `NOASSERTION`) whose Section 2 revokes all copyright/patent/TDM rights from Anthropic, Claude, and Claude Code — legally incompatible with our Apache-2.0 repo shipping `.claude-plugin/marketplace.json` and `.claude/` skill mirrors (`.audit/repo-profile.md` §1, §4) — compounded by a massive unrelated Effect/Coax C11-GPU/Electron/Mobile/Bitcoin/Nostr monorepo stack.

### 6. Jev Social (`socai-io/jev-social`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:**
  1. **State-Rebuilt Typed Read-Only Action Allowlist:** Instead of exposing arbitrary shell/DOM execution to an LLM, the loop rebuilds a finite allowlist of typed read-only actions strictly from previously observed evidence/URLs, prunes already-attempted operations, blocks low-confidence or malformed selections, and deterministically compiles validated CLI arguments (`buildActionArgs`, canonicalized URL/domain validation).
  2. **Tool-Free Synthesizer with Fail-Closed Grounding Fallback:** Isolates synthesis with zero browser/shell tools, enforces deterministic line-by-line provenance checks (`assertionLineIsGrounded`, `citationEndsLine`, `hasPrivatePath` via `redactLocalPaths`, foreign-URL and raw-JSON rejection), and automatically falls back to a deterministic evidence-only report (`buildGroundedResearchReport`) if synthesized text fails validation.
  3. **Zero-Leak Benchmark Row Contract & Statistical `READY` Gate:** `validateBenchmarkRow()` enforces a strict field allowlist plus a recursive denylist of credential/account/path/content keys (`cookie`, `authorization`, `api_key`, `token`, `cdp_endpoint`, `account_id`, `username`, `local_path`, `post_text`) at any depth, rejects duplicate UUIDv4 `run_id`s, groups strictly by exact `(schema_version, task_id, platform, runtime_version, commit, model, condition)` identity, reports nearest-rank `p50`/`p95`, and refuses publication `READY` status unless every group has `MINIMUM_RUNS = 10` distinct rows.
- **Where to Look:**
  - `src/actions.js` (`sourceUrl`, `targetKind`, `buildActionArgs` deterministic allowlist & argument validation)
  - `src/report.js` (`buildGroundedResearchReport`, `assertionLineIsGrounded`, `citationEndsLine`, `hasPrivatePath`, `REQUIRED_SECTIONS`)
  - `benchmark/schema.js` (`V2_TOP_LEVEL_FIELDS`, `DENYLISTED_FIELDS`, `validateBenchmarkRow`) & `benchmark/summary.js` (`MINIMUM_RUNS = 10`, `GROUP_FIELDS`, nearest-rank `percentile`, `summarizeBenchmarkRows`)
  - `src/runs.js` (per-target write-serialized atomic `tmp` + `rename` JSON run persistence with `0o700`/`0o600` permissions)
- **Target Module/Layer in Our Repo:**
  - `llm-dsl-and-structured-boundaries` (`SKILL.md` + `DSL01-06`) — dynamic state-derived action allowlist and fail-closed deterministic fallback when LLM synthesis fails grounding checks.
  - `agentic-security-boundaries` (`SKILL.md` + `SEC01-06`) and `scripts/validate_skills.py` — recursive secret/PII/local-path key denylist aligned with our zero-leak policy.
  - `domain-oriented-observability` (`OBS01-06`) and `mechanical-sympathy-and-performance-invariants` — privacy-safe benchmark JSONL schema contract with exact-configuration grouping, nearest-rank `p50`/`p95`, and minimum-sample (`n >= 10`) publication gate for future eval suites.
- **License / Clean-Room Note:** Verified `LICENSE` (`https://github.com/socai-io/jev-social/blob/main/LICENSE`) is `MIT` (SPDX: `MIT`), Apache-2.0-compatible. Node 22 / Chrome social-media scraping app (`Instagram`/`TikTok`/`LinkedIn`) is domain-specific and not adopted.
