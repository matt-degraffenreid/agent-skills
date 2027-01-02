# Batch Manifest: `09-evaluation`

- **Batch Name:** `09-evaluation`
- **Category:** `evaluation` — Evaluation and benchmarking harnesses (Full category)
- **Category Scope:** Agentic eval systems, reasoning benchmarks, and open agent benchmarks.
- **Project Count:** 19
- **Stars Range:** 19,347 – 25 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 155 | **Agent Lightning** | [`microsoft/agent-lightning`](https://github.com/microsoft/agent-lightning) | complex | open-source | Python | 19,347 | `evals`, `training`, `python` |
| 2 | 156 | **SWE-bench** | [`SWE-bench/SWE-bench`](https://github.com/SWE-bench/SWE-bench) | slightly complex | open-source | Python | 6,377 | `evals`, `sandbox`, `python` |
| 3 | 157 | **AgentBench** | [`THUDM/AgentBench`](https://github.com/THUDM/AgentBench) | complex | open-source | Python | 3,867 | `evals`, `sandbox`, `rag`, `workflow`, `python` |
| 4 | 158 | **inspect_ai** | [`UKGovernmentBEIS/inspect_ai`](https://github.com/UKGovernmentBEIS/inspect_ai) | complex | open-source | Python | 3,686 | `evals`, `sandbox`, `python` |
| 5 | 159 | **WebArena** | [`web-arena-x/webarena`](https://github.com/web-arena-x/webarena) | complex | open-source | Python | 1,658 | `python` |
| 6 | 160 | **ClawBench** | [`TIGER-AI-Lab/ClawBench`](https://github.com/TIGER-AI-Lab/ClawBench) | complex | open-source | Python | 1,452 | `evals`, `vision`, `sandbox`, `python` |
| 7 | 161 | **Terminal-Bench** | [`harbor-framework/terminal-bench`](https://github.com/harbor-framework/terminal-bench) | slightly complex | open-source | Python | 1,352 | `evals`, `cli`, `python` |
| 8 | 162 | **WebVoyager** | [`MinorJerry/WebVoyager`](https://github.com/MinorJerry/WebVoyager) | slightly complex | open-source | unspecified | 1,132 | `evals`, `vision` |
| 9 | 163 | **swe-smith** | [`SWE-bench/SWE-smith`](https://github.com/SWE-bench/SWE-smith) | slightly complex | open-source | Python | 857 | `training`, `python` |
| 10 | 164 | **agent-qa** | [`vostride/agent-qa`](https://github.com/vostride/agent-qa) | slightly complex | restricted (FSL-1.1-ALv2) | TypeScript/JavaScript | 847 | `mcp`, `memory`, `sandbox`, `cli`, `typescript` |
| 11 | 165 | **inspect_evals** | [`UKGovernmentBEIS/inspect_evals`](https://github.com/UKGovernmentBEIS/inspect_evals) | slightly complex | open-source | unspecified | 797 | `evals`, `sandbox` |
| 12 | 166 | **SWE-Gym** | [`SWE-Gym/SWE-Gym`](https://github.com/SWE-Gym/SWE-Gym) | slightly complex | open-source | Python | 782 | `evals`, `training`, `python` |
| 13 | 167 | **ARC-AGI-2** | [`arcprize/ARC-AGI-2`](https://github.com/arcprize/ARC-AGI-2) | super simple | open-source | unspecified | 757 | — |
| 14 | 168 | **arc-agi-benchmarking** | [`arcprize/arc-agi-benchmarking`](https://github.com/arcprize/arc-agi-benchmarking) | mostly simple | open-source | Python | 365 | `evals`, `provider-agnostic`, `python` |
| 15 | 169 | **VitaBench** | [`meituan-longcat/vitabench`](https://github.com/meituan-longcat/vitabench) | complex | open-source | unspecified | 192 | — |
| 16 | 170 | **AgencyBench** | [`GAIR-NLP/AgencyBench`](https://github.com/GAIR-NLP/AgencyBench) | complex | open-source | Python | 106 | `evals`, `sandbox`, `python` |
| 17 | 171 | **letta-evals** | [`letta-ai/letta-evals`](https://github.com/letta-ai/letta-evals) | mostly simple | open-source | Python | 86 | `memory`, `python` |
| 18 | 172 | **SUPER** | [`allenai/super-benchmark`](https://github.com/allenai/super-benchmark) | slightly complex | open-source | Python | 58 | `sandbox`, `python` |
| 19 | 173 | **TRAIL** | [`patronus-ai/trail-benchmark`](https://github.com/patronus-ai/trail-benchmark) | mostly simple | open-source | unspecified | 25 | — |

## Project Details

### 1. Agent Lightning (`microsoft/agent-lightning`)
- **Repo URL:** https://github.com/microsoft/agent-lightning
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (agent training, Microsoft stack — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 19,347
- **Tags:** `evals`, `training`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [APO room-booking example](https://github.com/microsoft/agent-lightning/blob/main/examples/apo/README.md)
- **Description:** Microsoft's training-oriented harness: optimization loops for agent behavior—when you need to improve policies over rollouts, not only score a fixed prompt.

### 2. SWE-bench (`SWE-bench/SWE-bench`)
- **Repo URL:** https://github.com/SWE-bench/SWE-bench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (real GitHub issues, standard)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 6,377
- **Tags:** `evals`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [SWE-bench Verified leaderboard](https://www.swebench.com/verified.html)
- **Description:** LMs resolve real GitHub issues; Docker harness, instance IDs; standard for code-agent evals.

### 3. AgentBench (`THUDM/AgentBench`)
- **Repo URL:** https://github.com/THUDM/AgentBench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (multi-env, Docker Compose — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 3,867
- **Tags:** `evals`, `sandbox`, `rag`, `workflow`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [AgentBench ICLR'24 paper](https://arxiv.org/abs/2308.03688)
- **Description:** ICLR'24 benchmark: agents across AlfWorld, DB, knowledge graphs, OS, webshop; Docker Compose, function-calling interface.

### 4. inspect_ai (`UKGovernmentBEIS/inspect_ai`)
- **Repo URL:** https://github.com/UKGovernmentBEIS/inspect_ai
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (eval framework, AISI stack — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 3,686
- **Tags:** `evals`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Inspect tutorial example](https://inspect.aisi.org.uk/tutorial.html)
- **Description:** Inspect AI core: composable eval tasks, sandboxes, scorers, and multi-model runs; the framework behind inspect_evals, not just the task bundle.

### 5. WebArena (`web-arena-x/webarena`)
- **Repo URL:** https://github.com/web-arena-x/webarena
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (812 tasks, web env — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,658
- **Tags:** `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [WebArena leaderboard](https://docs.google.com/spreadsheets/d/1M801lEpBbKSNwP-vDBkC_pF7LdyGU1f_ufZb_NWNBZQ/edit)
- **Description:** Realistic web env (e.g. e‑commerce, CMS, dev tools); 812 tasks; measures end-to-end web agent success.

### 6. ClawBench (`TIGER-AI-Lab/ClawBench`)
- **Repo URL:** https://github.com/TIGER-AI-Lab/ClawBench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (live websites, Docker, multi-harness benchmark; product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,452
- **Tags:** `evals`, `vision`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [ClawBench live leaderboard](https://claw-bench.com/leaderboard)
- **Description:** Open web-agent evaluation **harness**: runs selectable agents in isolated Docker containers across 153 live-site tasks (plus 130 in V2), intercepts irreversible requests, and records video, screenshots, HTTP traffic, actions, and agent messages for replayable scoring.

### 7. Terminal-Bench (`harbor-framework/terminal-bench`)
- **Repo URL:** https://github.com/harbor-framework/terminal-bench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (containerized terminal tasks)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 1,352
- **Tags:** `evals`, `cli`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [Terminal-Bench leaderboard](https://www.tbench.ai/leaderboard)
- **Description:** The terminal-task benchmark coding agents now cite next to SWE-bench: hard, containerized terminal tasks scored end to end. Terminal-Bench 2.0 runs on the harbor evaluation framework; the 1.0 tasks live on in the org's terminal-bench-1 repo.

### 8. WebVoyager (`MinorJerry/WebVoyager`)
- **Repo URL:** https://github.com/MinorJerry/WebVoyager
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (LMMs, screenshots, 15 sites)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 1,132
- **Tags:** `evals`, `vision`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [643 web tasks dataset](https://github.com/MinorJerry/WebVoyager/blob/main/data/WebVoyager_data.jsonl)
- **Description:** End-to-end web agent with LMMs: screenshots + actions on real sites; benchmark on 15 sites, GPT-4V for automatic eval.

### 9. swe-smith (`SWE-bench/SWE-smith`)
- **Repo URL:** https://github.com/SWE-bench/SWE-smith
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (50k+ instances, data gen)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 857
- **Tags:** `training`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [SWE-smith trajectories](https://huggingface.co/datasets/SWE-bench/SWE-smith-trajectories)
- **Description:** Data generation for SWE agents; 50k+ instances across 128 repos; used for SWE-agent-LM training.

### 10. agent-qa (`vostride/agent-qa`)
- **Repo URL:** https://github.com/vostride/agent-qa
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (web/mobile QA, memory, MCP)
- **License Status:** `restricted (FSL-1.1-ALv2)`
- **Language:** TypeScript/JavaScript
- **Stars:** 847
- **Tags:** `mcp`, `memory`, `sandbox`, `cli`, `typescript`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [Natural-language QA harness](https://github.com/vostride/agent-qa#readme)
- **Description:** Self-improving QA **harness** for web and mobile apps: natural-language tests, memory-backed self-healing, dashboard/CLI, MCP and skills support, plus sandboxed hooks for production regression checks.

### 11. inspect_evals (`UKGovernmentBEIS/inspect_evals`)
- **Repo URL:** https://github.com/UKGovernmentBEIS/inspect_evals
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (Inspect AI, UK gov)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 797
- **Tags:** `evals`, `sandbox`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [inspect SWE-bench eval](https://github.com/UKGovernmentBEIS/inspect_evals/blob/main/src/inspect_evals/swe_bench/README.md)
- **Description:** UK AISI/Arcadia/Vector: GAIA and other evals in Inspect AI; level 1–3, sandboxed, tool-calling solvers.

### 12. SWE-Gym (`SWE-Gym/SWE-Gym`)
- **Repo URL:** https://github.com/SWE-Gym/SWE-Gym
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (training + eval, ICML)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 782
- **Tags:** `evals`, `training`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [SWE-Gym ICML 2025 paper](https://arxiv.org/abs/2412.21139)
- **Description:** Training and evaluation for SWE agents and verifiers (ICML 2025).

### 13. ARC-AGI-2 (`arcprize/ARC-AGI-2`)
- **Repo URL:** https://github.com/arcprize/ARC-AGI-2
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `super simple` (rank 1/4) — super simple (task set)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 757
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [ARC Prize leaderboard](https://arcprize.org/leaderboard)
- **Description:** ARC Prize task set: grid-based abstraction/reasoning; public and private splits for generalization.

### 14. arc-agi-benchmarking (`arcprize/arc-agi-benchmarking`)
- **Repo URL:** https://github.com/arcprize/arc-agi-benchmarking
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (runner, multi-provider)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 365
- **Tags:** `evals`, `provider-agnostic`, `python`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [o3 prompt example](https://github.com/arcprize/arc-agi-benchmarking/blob/main/docs/examples/prompt_example_o3.md)
- **Description:** Runner for ARC-AGI: multi-provider (OpenAI, Anthropic, Gemini, etc.), rate limits, retries, and scoring.

### 15. VitaBench (`meituan-longcat/vitabench`)
- **Repo URL:** https://github.com/meituan-longcat/vitabench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (66 tools, cross-scenario — product suite)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 192
- **Tags:** none
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [VitaBench paper](https://arxiv.org/abs/2509.26490)
- **Description:** ICLR'26: 66 tools, real-world apps (delivery, travel, retail); 100 cross-scenario + 300 single-scenario tasks; adopted by Qwen/Seed.

### 16. AgencyBench (`GAIR-NLP/AgencyBench`)
- **Repo URL:** https://github.com/GAIR-NLP/AgencyBench
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (32 scenarios, Docker, judges — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 106
- **Tags:** `evals`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [AgencyBench leaderboard](https://github.com/GAIR-NLP/AgencyBench#leaderboard)
- **Description:** Long-horizon agent benchmark: 32 scenarios, 138 tasks, ~1M tokens and ~90 tool calls; Docker sandbox and rubric-based + LLM judges.

### 17. letta-evals (`letta-ai/letta-evals`)
- **Repo URL:** https://github.com/letta-ai/letta-evals
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (Letta-specific harness)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 86
- **Tags:** `memory`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [LoCoMo memory benchmark](https://github.com/letta-ai/letta-leaderboard/blob/main/leaderboard/locomo/locomo_benchmark.py)
- **Description:** Eval harness for stateful Letta agents; configurable suites and grading (LLM or rule-based) so you can measure what you ship.

### 18. SUPER (`allenai/super-benchmark`)
- **Repo URL:** https://github.com/allenai/super-benchmark
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (ML/NLP repos, Docker)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 58
- **Tags:** `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `none`
- **Example Reference:** [SUPER EMNLP paper](https://arxiv.org/abs/2409.07440)
- **Description:** Agents that set up and run ML/NLP from GitHub repos; 45 expert problems, 152 masked tasks, 602 AutoGen tasks; Docker-based.

### 19. TRAIL (`patronus-ai/trail-benchmark`)
- **Repo URL:** https://github.com/patronus-ai/trail-benchmark
- **Category:** `evaluation` (Evaluation and benchmarking harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (traces, Hugging Face)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 25
- **Tags:** none
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [TRAIL dataset card](https://huggingface.co/datasets/PatronusAI/TRAIL)
- **Description:** Trace reasoning and agentic issue localization; 148 long-context traces, 841 errors, 20+ error types; Hugging Face dataset.
