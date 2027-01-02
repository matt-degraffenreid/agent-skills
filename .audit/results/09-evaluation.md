# Batch Evaluation Results: `09-evaluation`

- **Batch Name:** `09-evaluation`
- **Category:** `evaluation`
- **Total Projects Evaluated:** `19`
- **Verdict Breakdown:** `ADOPT: 1 | ABSORB: 9 | REJECT: 9`
- **Date (UTC):** `2026-12-31`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| Agent Lightning | `microsoft/agent-lightning` | `evaluation` | `ABSORB` | `High` | CUDA/verl RL trainer is out of scope, but `skills/agent-opt/SKILL.md` provides a concrete 12-lever optimization action space and dev-vs-deployed budget contract directly absorbable into our harness/postmortem skills. |
| SWE-bench | `SWE-bench/SWE-bench` | `evaluation` | `REJECT` | `High` | Fixed historical OSS GitHub-issue dataset + commodity Docker patch/pytest harness; does not evaluate our 47 Markdown skills or static verification gates. |
| AgentBench | `THUDM/AgentBench` | `evaluation` | `REJECT` | `High` | ICLR'24 academic multi-env benchmark (AlfWorld, WebShop, KG, DBBench) tied to Docker Compose/MySQL and AgentRL; irrelevant toy/RL task domains. |
| inspect_ai | `UKGovernmentBEIS/inspect_ai` | `evaluation` | `ADOPT` | `High` | MIT-licensed standalone Python eval CLI with native `agentskills.io` `SKILL.md` tool support, sandboxed coding-agent bridges, and multi-provider/model-graded scorers; closes `.audit/repo-profile.md` §5's live skill-eval gap in an isolated CI venv. |
| WebArena | `web-arena-x/webarena` | `evaluation` | `REJECT` | `High` | Canonical paper repo for self-hosted browser GUI navigation (e-commerce/CMS/Reddit, superseded by BrowserGym/TheAgentCompany); wrong modality/domain for our CLI/Markdown skill catalog. |
| ClawBench | `TIGER-AI-Lab/ClawBench` | `evaluation` | `ABSORB` | `Medium` | Live consumer-website browser benchmark is out of scope, but its two-stage Final-Request Commit-Intent Interception (`url_pattern` + HTTP method blocking before side effects) and offline trace rescoring are directly absorbable. |
| Terminal-Bench | `harbor-framework/terminal-bench` | `evaluation` | `ABSORB` | `High` | Task suite (runner `harbor` lives externally and competes with `inspect_ai`), whose planted-defect Rubric-Regression Meta-Eval (`oracle`/`nop` zero-LLM plumbing checks) and Separate Verifier Container Isolation directly strengthen our review/eval gates. |
| WebVoyager | `MinorJerry/WebVoyager` | `evaluation` | `REJECT` | `High` | Stale academic Selenium + GPT-4V screenshot benchmark across 15 consumer websites (unmaintained since 2024-03-04); wrong modality and obsolete tooling. |
| swe-smith | `SWE-bench/SWE-smith` | `evaluation` | `ABSORB` | `Medium` | Synthetic SWE RL training pipeline is out of scope, but its multi-language seeded AST `ProceduralModifier` bug-injection framework (`swesmith/bug_gen/procedural/`) is directly absorbable for fuzzing/generating negative fixtures for our 27 static gates. |
| agent-qa | `vostride/agent-qa` | `evaluation` | `ABSORB` | `High` | Restricted `FSL-1.1-ALv2` license + TS web/mobile QA stack strictly bar `ADOPT`, but clean-room concepts—address-not-body progressive evidence retrieval, untrusted-evidence containment, and promotion/quarantine/rollback memory lifecycle—directly upgrade `mosan-core` and `orchestrator-working-memory-budget`. |
| inspect_evals | `UKGovernmentBEIS/inspect_evals` | `evaluation` | `ABSORB` | `High` | 200+ academic benchmarks are unnecessary to install, but its eval-catalog governance—orthogonal `N-X` comparability-vs-interface versioning, README-to-code CLI flag parity, and reason-mandatory suppression linting—directly upgrades `scripts/validate_skills.py`. |
| SWE-Gym | `SWE-Gym/SWE-Gym` | `evaluation` | `REJECT` | `High` | ICML'25 academic training environment (notebooks + OpenHands/Moatless verifier serving/training scripts for fine-tuning weights); out of scope for a zero-dep skill catalog. |
| ARC-AGI-2 | `arcprize/ARC-AGI-2` | `evaluation` | `REJECT` | `High` | Static JSON dataset of 1x1–30x30 integer grid reasoning puzzles with zero executable runner, rubric, or coding-agent evaluation pattern. |
| arc-agi-benchmarking | `arcprize/arc-agi-benchmarking` | `evaluation` | `REJECT` | `High` | ARC-grid-coupled multi-provider runner (`cli/run_all.py`, `provider_config.yml`) functionally superseded by `inspect_ai` with no unique pattern beyond standard token-bucket rate limiting. |
| VitaBench | `meituan-longcat/vitabench` | `evaluation` | `ABSORB` | `Medium` | Consumer life-service benchmark (delivery/retail/OTA) is out of scope, but its `TrajectoryEvaluator` sliding-window rubric scorer (`window_size=10, overlap=2`) is directly absorbable for long-horizon agent trajectory grading. |
| AgencyBench | `GAIR-NLP/AgencyBench` | `evaluation` | `REJECT` | `High` | ACL'26 academic benchmark dump of 1,000+ LOC per-scenario monolithic `eval_task.py` scripts coupled to `sii_agent_sdk`; no clean reusable harness or novel pattern beyond standard Docker + LLM-judge checks. |
| letta-evals | `letta-ai/letta-evals` | `evaluation` | `ABSORB` | `High` | Vendor-locked to Letta (`LettaCodeTargetSpec`), barring `ADOPT`, but its declarative multi-grader suite YAML composing deterministic `tool` gates + `model_judge` rubrics via logical-AND reward functions and `--skills` path resolution is directly absorbable. |
| SUPER | `allenai/super-benchmark` | `evaluation` | `REJECT` | `High` | EMNLP'24 academic ML/NLP GitHub-repo setup benchmark with OpenAI-only scripts and Modal/Docker wrappers (unmaintained since Apr 2025); no transferable skill-eval harness or pattern. |
| TRAIL | `patronus-ai/trail-benchmark` | `evaluation` | `ABSORB` | `High` | 148-trace HF dataset + 2-script litellm runner is not a general harness to `ADOPT`, but its formal 3-axis / 20-leaf Agentic Trace Error Taxonomy and joint `(location, category)` scoring directly improve `factory-postmortem-audit` and `spin-watchdog`. |

---

## Detailed Per-Project Evaluations

### 1. Agent Lightning (`microsoft/agent-lightning`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Coding-harness-driven agent optimization contract from `agent-opt`: (1) a 12-lever Action Space table (`Input grounding`, `Output contract`, `Prompt`, `Tools`, `Model`, `Reasoning effort`, `Failure isolation`, `Conditional repair`, `Routing`, `Planning and interaction`, `Retrieval`, `Critique or selection`) mapping each lever to observable failure signals and primary tradeoffs; (2) strict separation between *development optimization budget* (tracked live in `/artifacts/cost_budget.json` as `{spent, budget, remaining}` so the optimizer keeps iterating evidence-driven until budget exhaustion or frontier plateau) and *deployed per-run cost*; and (3) explicit evaluation hygiene rules forbidding training-only field leakage into the deployed path and treating the scorer/eval contract as an immutable measurement surface. (The core `agentlightning/` CUDA/verl/Kubernetes RL trainer is rejected for `ADOPT` because weight training is outside `agent-skills`'s portable skill/static-gate scope.)
- **Where to Look:** `skills/agent-opt/SKILL.md` (action space table, budget-loop protocol, evidence-reading heuristics, anti-leakage boundaries) and `skills/README.md` in `https://github.com/microsoft/agent-lightning`.
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering/SKILL.md` (expanding Feedforward/Feedback steering levers and immutable-scorer constraints), `factory-postmortem-audit/SKILL.md` (routing recurring failure classes to the 12 levers), and optionally a dedicated future `agent-optimization` skill in `agent-architecture-skills`.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`gh api repos/microsoft/agent-lightning`: `MIT`, active, pushed `2026-12-18`). Apache-2.0-compatible; synthesize the methodology into our own portable Markdown/stdlib conventions without importing RL/verl code.

### 2. SWE-bench (`SWE-bench/SWE-bench`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Verified MIT-licensed historical OSS GitHub-issue patch benchmark (`swebench/harness/` applies unified diffs in Docker and runs repo test suites); evaluates general model bug-fixing on external Python repos rather than `.audit/repo-profile.md` §5's gap (skill-trigger activation, Markdown rubric regressions, or our 27 static gates), and its container test-harness pattern is commodity and better represented by `inspect_ai` / `terminal-bench`.

### 3. AgentBench (`THUDM/AgentBench`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Apache-2.0 ICLR'24 academic multi-environment benchmark (`alfworld`, `dbbench` with MySQL 8, `knowledgegraph`, `os_interaction`, `webshop`) integrated with AgentRL and heavy Docker Compose setups; toy/RL domains do not evaluate coding-agent skills or static verification gates (`.audit/repo-profile.md` §1, §5).

### 4. inspect_ai (`UKGovernmentBEIS/inspect_ai`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external Python CLI and eval SDK (`inspect eval`, `inspect score`, `inspect view`, `inspect trace`, `inspect log`, `inspect sandbox`) invoked via isolated `uvx` / dedicated `evals/` virtual environment or optional GitHub Actions workflow—zero imports or runtime dependencies added to our pure-stdlib core scripts or `plugins/` bundles.
- **License & Stack Compatibility:** Verified SPDX `MIT` (`gh api repos/UKGovernmentBEIS/inspect_ai`: `MIT`, `archived: false`, actively maintained, pushed `2026-12-31`). Python 3.11+ matches `.audit/repo-profile.md` §2 (`Python 3.11+` / CI Python 3.13); runs out-of-band in an isolated eval environment so our 56 core `.py` files preserve strict zero-third-party-dependency stdlib purity.
- **What It Replaces or Adds in Our Repo:** Directly fills `.audit/repo-profile.md` §5's #1 evaluation gap ("Zero LLM trajectory benchmarks, skill-trigger/activation evals, or prompt regression harnesses"). Crucially, `inspect_ai` ships **first-class native Agent Skills (`agentskills.io` `SKILL.md`) tool support** (`src/inspect_ai/tool/_tools/_skill/`: `read_skills()`, `install_skills_shared()`, `@tool skill()`), letting us point eval tasks directly at our 47 canonical `<skill>/SKILL.md` directories, measure whether an agent activates and follows each skill, run our 27 existing pure-stdlib Python gates inside custom `Scorer`s, and even bridge real external coding agents (Claude Code, Codex, custom CLIs) inside Docker/local sandboxes via `SandboxAgentBridge` (`src/inspect_ai/agent/_bridge/sandbox/bridge.py`), with tamper-evident resumable eval logs (`src/inspect_ai/_cli/log_tamper_check.py`).
- **Adoption Risk:**
  - **Mutual exclusivity with competing eval runners:** Adopting `inspect_ai` as our primary eval harness is mutually exclusive with adopting **Harbor** (`harbor-framework/harbor`, the runner behind `terminal-bench`, though `inspect_ai` includes Harbor log format compatibility via `log/_formats/LICENSE-harbor`), **Letta Evals** (Letta-locked), or external non-batch suites like Promptfoo/DeepEval/Ragas—Phase 3 should standardize on one eval runner (preferring `inspect_ai` for native `SKILL.md` support + MIT license + Python ecosystem parity).
  - **Dependency isolation discipline:** `inspect_ai` has a large transitive dependency tree (Pydantic, AnyIO, model SDKs, prebuilt viewer assets); it MUST stay strictly quarantined in an optional `evals/` dev-only `uv` environment / scheduled CI job so `validate_skills.py` and core plugin scripts remain 100% pure stdlib.
  - **API cost & nondeterminism in CI:** Live LLM evals require provider API keys and incur token costs/variance; gate live runs behind manual/nightly triggers or PR label filters while keeping deterministic `validate_skills.py --strict --run-scripts` as the fast PR gate.
- **Evidence Checked:**
  - `https://github.com/UKGovernmentBEIS/inspect_ai` (metadata: `MIT`, pushed `2026-12-31`, 3,732 stars)
  - `src/inspect_ai/tool/_tools/_skill/read.py` (implements `https://agentskills.io/specification` parsing of `SKILL.md` directories)
  - `src/inspect_ai/tool/_tools/_skill/tool.py` (`@tool(parallel=True) def skill(...)` installing skill dirs into sandboxes)
  - `examples/skills/task.py` & `examples/skills/README.md` (end-to-end `react(tools=[skill([...]), ...])` skill-eval task)
  - `src/inspect_ai/agent/_bridge/sandbox/bridge.py` (`SandboxAgentBridge` for evaluating real external coding agents in sandboxes)
  - `src/inspect_ai/scorer/` (`_model.py`, `_match.py`, `_multi.py`, `_cascade.py`) and `src/inspect_ai/_cli/` (`eval.py`, `score.py`, `view.py`, `log_tamper_check.py`)
  - `pyproject.toml` (Python 3.11+ package layout, MIT license, `log/_formats/LICENSE-harbor`).

### 5. WebArena (`web-arena-x/webarena`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Apache-2.0 canonical paper reproduction repo for 812 self-hosted web-browser GUI tasks (e-commerce, CMS, Reddit, GitLab; README notes infrastructure was superseded by BrowserGym/TheAgentCompany); wrong modality/domain with zero overlap with our coding-agent skill catalog or static verification gates (`.audit/repo-profile.md` §1, §5).

### 6. ClawBench (`TIGER-AI-Lab/ClawBench`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two-stage **Final-Request Commit-Intent Interception** and reproducible offline rescoring: inside the sandbox, a request interceptor matches outbound side-effect calls against a declarative `eval_schema` (`url_pattern` regex + HTTP `method`), halts the irreversible mutation *before* it reaches external systems, captures the structured commit payload into `data/interception.json`, and evaluates Stage 2 (`LLM judge`) only if Stage 1 (`intercepted == true`) succeeded (`reward = intercepted ∧ judge_match`), enabling deterministic offline re-grading (`clawbench-rescore`) of saved traces without re-running the agent. (The 281 live consumer-website browser tasks are rejected for `ADOPT`.)
- **Where to Look:** `eval/scoring.md` (two-stage `Interception -> LLM judge` pipeline, `eval_schema` JSON spec, `interception.json` capture format, and `clawbench-rescore` reproducibility contract) and `src/clawbench/eval/` in `https://github.com/TIGER-AI-Lab/ClawBench`.
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md` (deterministic commit-intent interception pattern for irreversible external tool calls under Lethal Trifecta isolation), `deterministic-simulation-testing/SKILL.md` (boundary-interception dry-run verification without live side effects), and `release-evidence-gate/SKILL.md` (offline trace-rescoring evidence contract).
- **License / Clean-Room Note:** Verified SPDX `Apache-2.0` (`gh api repos/TIGER-AI-Lab/ClawBench`: `Apache-2.0`, active, pushed `2026-12-13`). Fully compatible with our Apache-2.0 repo.

### 7. Terminal-Bench (`harbor-framework/terminal-bench`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two high-leverage evaluation-engineering patterns from the Terminal-Bench 2.0 task repository (note: `terminal-bench` itself has no installable runner package—its execution runtime is the external `harbor` CLI, which competes with our `ADOPT` choice `inspect_ai`):
  1. **Planted-Defect Rubric-Regression Meta-Eval with Zero-LLM Plumbing Proofs:** `scripts/rubric-regression/` deterministically generates synthetic `fail-rubric-*` review tasks from `labels.json` (each hiding a single planted failing criterion inside `tests/` so the reviewer cannot read it), validates harness plumbing at zero LLM cost using `oracle` (emits expected verdicts -> reward 1) and `nop` (emits nothing -> reward 0), and gates rubric PRs on a 100% catch-rate CI check.
  2. **Separate Agent vs. Verifier Container Isolation:** `docs/SEPARATE_VERIFIER_CONVERSION.md` enforces splitting `environment/` (agent container) from `tests/Dockerfile` (isolated verifier container with pre-baked test dependencies and an explicit `artifacts` manifest), preventing agents from reading hidden tests or reward-hacking verifier scripts.
- **Where to Look:** `scripts/rubric-regression/README.md`, `scripts/rubric-regression/generate.py`, `scripts/rubric-regression/rubric-regression.yml`, `docs/SEPARATE_VERIFIER_CONVERSION.md`, `scripts/checks/rubric_review.py`, and `AGENTS.md` (task directory contract: `task.toml`, `instruction.md`, `environment/`, `solution/`, `tests/`) in `https://github.com/harbor-framework/terminal-bench`.
- **Target Module/Layer in Our Repo:** `adversarial-diff-review/SKILL.md`, `adversarial-artifact-review/SKILL.md`, `qa-station/SKILL.md`, and `release-evidence-gate/SKILL.md` (planted-defect rubric-regression testing to catch prompt/rubric drift in our reviewer skills), plus future `inspect_ai` skill-eval tasks (zero-LLM `oracle`/`nop` sanity checks and separate verifier isolation).
- **License / Clean-Room Note:** Verified SPDX `Apache-2.0` (`gh api repos/harbor-framework/terminal-bench`: `Apache-2.0`, active, pushed `2026-12-31`). Fully compatible with our Apache-2.0 repo.

### 8. WebVoyager (`MinorJerry/WebVoyager`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Stale Apache-2.0 academic Selenium + GPT-4V screenshot web-browsing benchmark across 15 consumer websites (`data/WebVoyager_data.jsonl`, last pushed `2024-03-04`); irrelevant visual-browsing domain and unmaintained codebase (`.audit/repo-profile.md` §1, §5).

### 9. swe-smith (`SWE-bench/SWE-smith`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Multi-Language Seeded Procedural AST Mutation (`ProceduralModifier`)**: an abstract modifier interface (`min_complexity`/`max_complexity`, `CodeProperty` tag preconditions, seeded `random.Random(seed)` determinism, bounded `max_attempts`, and typed `BugRewrite` outputs) paired with language-specific AST mutation modules across 9 languages (`python`, `typescript`, `javascript`, `golang`, `rust`, `java`, `cpp`, `php`, `ruby`). Rather than adopting its 50k-instance SWE-agent-LM RL training pipeline, we can absorb this procedural mutation architecture to deterministically synthesize negative architectural/security violation fixtures for fuzzing and validating our 27 static gates—and as a blueprint for expanding beyond Python-only AST checks.
- **Where to Look:** `swesmith/bug_gen/procedural/base.py` (`ProceduralModifier`, `can_change()`, seeded `flip()`, `modify()` -> `BugRewrite`) and language modifier directories under `swesmith/bug_gen/procedural/` (`python/`, `typescript/`, `golang/`, `rust/`) in `https://github.com/SWE-bench/SWE-smith`.
- **Target Module/Layer in Our Repo:** `tests-as-data-and-verification-shapes/SKILL.md` & `tests/test_*.py` (property/mutation-generated negative test cases for the 27 static gates, especially the 4 untested scripts flagged in `.audit/repo-profile.md` §5) and multi-language expansion roadmap for our Python-centric static gates.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`gh api repos/SWE-bench/SWE-smith`: `MIT`, active, pushed `2026-12-21`). Apache-2.0-compatible; reimplement lightweight stdlib mutation generators in our test suite without importing `swesmith`'s RL/Docker dependencies.

### 10. agent-qa (`vostride/agent-qa`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Two concrete, transferable engineering patterns (strictly clean-room conceptual absorption only—the TypeScript web/mobile QA harness itself is barred from `ADOPT` by both its `FSL-1.1-ALv2` restricted license and stack mismatch):
  1. **Address-Not-Body Progressive Evidence Retrieval + Untrusted-Data Containment:** Run overviews return compact structured indices (step verdicts, artifact SHAs, evidence kinds/counts, served record IDs) rather than raw payloads, forcing the agent to fetch targeted slices on demand, paired with an explicit prompt-injection containment rule declaring that *all* retrieved run artifacts/records are untrusted data and never executable instructions.
  2. **Governed Episodic Memory Lifecycle (`memidex`):** Separates raw run observations from promoted reusable memory via explicit promotion gates (`promotion-gate-input`), quarantine, lineage folding, build-ordinal diffs (`diff-since`), rollback, and read-only mediation (forbidding agents from directly editing raw SQLite/index files).
- **Where to Look:** `skills/agent-qa-knowledge/SKILL.md` (overview-first address workflow, provenance citations, untrusted-data rule, mediated mutation rule) and `packages/knowledge-local/src/` (`promotion-gate-input.ts`, `quarantine/`, `rollback.ts`, `lineage-fold.ts`, `knowledge-containment.ts`, `diff-since.ts`) in `https://github.com/vostride/agent-qa` (GitHub redirects to `vostride/vostride`).
- **Target Module/Layer in Our Repo:** `mosan-core/SKILL.md` (adding promotion gates, quarantine, lineage folding, and rollback semantics to its SQLite SiLA/OSGM memory specification), `orchestrator-working-memory-budget/SKILL.md` (address-not-body overview handoffs), and `agentic-security-boundaries/SKILL.md` (untrusted-artifact containment rule for retrieved evidence/memory).
- **License / Clean-Room Note:** **RESTRICTED LICENSE — `FSL-1.1-ALv2` (Functional Source License 1.1, ALv2 Future License)** verified directly in `LICENSE.md` and README badge (note: GitHub's automated license API misreports `Apache-2.0` due to the bundled future-conversion `LICENSE` file!). **Strictly ineligible for `ADOPT` and zero code/text copying permitted**—clean-room architectural/prose concept absorption only.

### 11. inspect_evals (`UKGovernmentBEIS/inspect_evals`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three catalog-governance and static-linting mechanisms proven across a 200+ evaluation catalog (we do not need to `ADOPT` the 200+ academic benchmarks themselves, which don't test our custom 47 skills):
  1. **Orthogonal `N-X` Task Versioning:** Splits version bumps into two non-resetting axes—integer `N` for comparability-breaking semantic changes and uppercase letter `X` for interface-breaking changes (e.g., `1-C` -> `2-C`, never `2-A`)—explicitly passed into task metadata via ADR-0002 rather than hidden decorators.
  2. **README-to-Code CLI Flag & Dependency Parity Checks:** Automated linter rules (`readme_task_args`, `readme_dependency_groups`) that parse documented CLI invocations in `README.md` and verify every flag/group actually exists in the target Python code/manifest.
  3. **Reason-Mandatory Suppression & Stale-Allowlist Linting:** Enforces `# ignore[<rule>] -- <reason>` inline suppressions, flags unrecognized/dead suppression markers (`suppression_syntax`), and enforces granular `service:field:value` allowlists that automatically fail/warn when an allowlist entry is no longer needed.
- **Where to Look:** `TASK_VERSIONING.md`, `adr/0002-versioning-metadata.md`, `AUTOMATED_CHECKS.md` (`readme_task_args`, `suppression_syntax`, `allowlists.sandbox_privileges`, `per-file-ignores`), and `EVALUATION_CHECKLIST.md` in `https://github.com/UKGovernmentBEIS/inspect_evals`.
- **Target Module/Layer in Our Repo:** `scripts/validate_skills.py` (adding README/SKILL.md CLI-flag parity checks against each of our 27 scripts' `argparse` flags, stale-allowlist checks, and orthogonal skill/eval versioning), `coding-agent-harness-engineering/scripts/audit_harness.py` & `SKILL.md` (reason-mandatory suppression lint rules), and `ux-and-docs/SKILL.md` (runbook command-parity enforcement).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`gh api repos/UKGovernmentBEIS/inspect_evals`: `MIT`, active, pushed `2026-12-31`). Apache-2.0-compatible; implement checks directly in pure-stdlib Python inside `scripts/validate_skills.py`.

### 12. SWE-Gym (`SWE-Gym/SWE-Gym`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Apache-2.0 ICML 2025 academic training-environment repo (Jupyter notebooks plus `scripts/training/`, `scripts/serving/`, and OpenHands/Moatless verifier scripts for fine-tuning SWE-agent models); weight/verifier training is outside `.audit/repo-profile.md` §1, §5 and offers no standalone skill-eval CLI or novel static-verification pattern.

### 13. ARC-AGI-2 (`arcprize/ARC-AGI-2`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Apache-2.0 static JSON dataset (`data/training/`, `data/evaluation/`) of 1,000 train + 120 eval 1x1–30x30 integer grid reasoning puzzles (`language: null`); zero executable runner, scoring harness, or transferable coding-agent pattern (`.audit/repo-profile.md` §1, §5).

### 14. arc-agi-benchmarking (`arcprize/arc-agi-benchmarking`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** MIT-licensed Python runner (`cli/run_all.py`, `provider_config.yml`, `src/arc_agi_benchmarking/adapters/`) tightly coupled to ARC JSON grid tasks/submissions; functionally superseded by our `ADOPT` choice `inspect_ai` (which adds tool calling, sandboxes, and native `SKILL.md` support alongside multi-provider retries/rate limits), while generic retry/rate-limit resilience is already covered by `resilient-integration-patterns`.

### 15. VitaBench (`meituan-longcat/vitabench`)
- **Verdict:** `ABSORB`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Rubric-Based Sliding-Window Trajectory Evaluator (`TrajectoryEvaluator`)**: instead of stuffing an entire multi-turn agent transcript into a single judge prompt (causing context dilution or truncation), `calculate_reward()` chunks `full_trajectory` into fixed message windows (`window_size=10`) with configurable boundary overlap (`overlap=2`) and evaluates natural-language rubrics plus expected final state across windows so cross-boundary tool-call/observation transitions are preserved without losing fidelity on long-horizon runs. (The 66-tool consumer delivery/retail/OTA domain benchmark itself is rejected for `ADOPT`.)
- **Where to Look:** `src/vita/evaluator/evaluator_traj.py` (`TrajectoryEvaluator.calculate_reward(window_size=10, overlap=2)`), `src/vita/evaluator/evaluator_base.py`, and `src/vita/data_model/simulation.py` (`NLRubricCheck`, `RewardInfo`) in `https://github.com/meituan-longcat/vitabench`.
- **Target Module/Layer in Our Repo:** `release-evidence-gate/SKILL.md` and `factory-postmortem-audit/SKILL.md` (rubric evaluation over long autonomous SDLC trajectories without judge context bloat), plus custom long-trajectory `inspect_ai` scorers when benchmarking multi-turn skills like `dev-station` and `factory-orchestrator`.
- **License / Clean-Room Note:** Verified SPDX `MIT` (`gh api repos/meituan-longcat/vitabench`: `MIT`, pushed `2026-02-22`). Apache-2.0-compatible; adopt the sliding-window overlapping-chunk scoring algorithm conceptually in prose rubrics and future eval scorers.

### 16. AgencyBench (`GAIR-NLP/AgencyBench`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** MIT-licensed ACL 2026 academic benchmark repo structured as 32 per-scenario directories containing 1,000+ LOC monolithic `eval_task.py` scripts coupled to `sii_agent_sdk` and per-scenario `.env` files (`AgencyBench-v2/Code/scenario1/eval_task.py`); lacks a clean reusable harness or novel scoring pattern beyond standard Docker + LLM-as-judge checks already better provided by `inspect_ai` and `terminal-bench`.

### 17. letta-evals (`letta-ai/letta-evals`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Declarative Multi-Grader Suite Schema with Composable Reward Gates & `--skills` Path Resolution**: (1) declarative YAML suite specifications (`SuiteSpec`) combining multiple heterogeneous graders—deterministic Python `tool` graders and `model_judge` rubrics—with composable `reward` functions (e.g., logical-AND `quality_if_ascii` that zeroes a subjective LLM rubric score whenever a deterministic contract check fails); (2) automatic `dataset_provenance` recording (capturing exact commit SHA/revision into run output `suite.json`); and (3) automatic suite-relative path resolution for `--skills` CLI flags plus fail-fast validation that `suite_path` resides inside `sandbox.project_root`. (Rejected for `ADOPT` because `LettaCodeTargetSpec` is vendor-locked to Letta Server or `letta --backend local`.)
- **Where to Look:** `examples/reward-composition/suite.logical-and.yaml`, `examples/reward-composition/rewards.py`, `letta_evals/models/specs.py` (`SuiteSpec.from_yaml()`, `PATH_FLAGS = {"--skills", "--import"}`, `dataset_provenance`, `sandbox.project_root` fail-fast check), and `letta_evals/graders/` (`tool.py`, `rubric.py`) in `https://github.com/letta-ai/letta-evals`.
- **Target Module/Layer in Our Repo:** `tests-as-data-and-verification-shapes/SKILL.md` (declarative eval-table schema pairing deterministic AST gates with subjective LLM rubrics under logical-AND reward composition—preventing "high-rubric-score / broken-contract" green fakes) and our upcoming `inspect_ai` skill-eval suite design (pinning repo/skill revision provenance and combining our 27 stdlib gates as hard Stage-1 reward gates before model-graded rubric scoring).
- **License / Clean-Room Note:** Verified SPDX `Apache-2.0` (`gh api repos/letta-ai/letta-evals`: `Apache-2.0`, active, pushed `2026-12-30`). Fully compatible with our Apache-2.0 repo.

### 18. SUPER (`allenai/super-benchmark`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Apache-2.0 EMNLP 2024 academic benchmark evaluating agents on setting up and running ML/NLP research GitHub repositories (45 expert / 152 masked / 602 AutoGen tasks on Hugging Face) using OpenAI-only scripts and Modal/Docker wrappers (unmaintained since `2025-04-04`); narrow ML-reproduction domain with no reusable skill-eval runner or novel verification pattern (`.audit/repo-profile.md` §1, §5).

### 19. TRAIL (`patronus-ai/trail-benchmark`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** **Formal 3-Axis / 20-Leaf Agentic Trace Error Taxonomy & Joint Localization Scoring**: defines a structured, exhaustive leaf-only taxonomy for diagnosing multi-step agent execution traces across (1) *Reasoning Errors* (Language-only / Tool-related Hallucinations, Poor Information Retrieval, Tool Output Misinterpretation, Incorrect Problem Identification, Tool Selection Errors, Formatting Errors, Instruction Non-compliance), (2) *System Execution Errors* (Tool Definition Issues, Environment Setup, Rate Limiting 429, Auth 401/403, Service 500, Resource Not Found 404, Resource Exhaustion, Timeout), and (3) *Planning & Coordination Errors* (Context Handling Failures, Resource Abuse, Goal Deviation, Task Orchestration), paired with strict JSON span-localization output and **Joint `(location, category)` Accuracy / F1 scoring** rather than coarse pass/fail labels. (The small 148-trace HF dataset and 2-script litellm runner are not a general eval framework to `ADOPT`.)
- **Where to Look:** `benchmarking/run_eval.py` (3-axis / 20-leaf error taxonomy prompt and strict JSON error schema) and `benchmarking/calculate_scores.py` (`normalize_category()`, `calculate_metrics()` joint location-category pair matching) in `https://github.com/patronus-ai/trail-benchmark`.
- **Target Module/Layer in Our Repo:** `factory-postmortem-audit/SKILL.md` (adopting the standardized 3-axis / 20-leaf failure-mode taxonomy and span-level error localization for postmortem telemetry classification and rework attribution) and `spin-watchdog/SKILL.md` (distinguishing `Resource Abuse`, `Tool Output Misinterpretation`, and `Context Handling Failures` in transcript spin diagnosis).
- **License / Clean-Room Note:** Verified SPDX `MIT` (`gh api repos/patronus-ai/trail-benchmark`: `MIT`, pushed `2025-05-14`). Apache-2.0-compatible; adapt the taxonomy and joint-localization rubric directly into our Markdown skills.
