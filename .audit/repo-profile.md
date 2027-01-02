# Repository Profile: `matt-degraffenreid/agent-skills` (v1.1.0)

## 1. Purpose & Architecture
- **What it is:** Portable AI coding-agent skill catalog, deterministic static verification gates, and multi-harness plugin bundles (**not** an agent execution runtime).
- **Exact Inventory:** **47** canonical skills (`<skill>/SKILL.md`, 2.8k LOC) + **43** `references/` & **4** `lenses/` (8.1k LOC); **27** bundled pure-stdlib Python CLI gates (83.7k LOC); **5** repo scripts (`scripts/`: `sync_ide_skills.py`, `generate_plugins.py`, `sync_skills.py`, `build_gemini_extension.py`, `validate_skills.py`); **24** `unittest` files (`tests/`, 33.8k LOC).
- **4 Collections** (SSOT: `.claude-plugin/marketplace.json` + `scripts/listings.json`): `engineering-skills` (27), `agent-architecture-skills` (7), `autonomous-sdlc-skills` (10), `product-and-craft-skills` (3) + generated self-contained `plugins/` bundles & IDE symlink mirrors (`.claude/`, `.cursor/`, `.windsurf/`, `.pi/`, `.agents/`).

## 2. Primary Language, Runtime & Distribution
- **Stack:** Markdown (`SKILL.md` progressive disclosure) + **Python 3.11+ pure stdlib ONLY** (zero 3rd-party packages across all 56 `.py` files; no `pyproject.toml`, `requirements.txt`, `package.json`, JS/TS, or shell scripts).
- **Distribution:** Agent Plugins v1.0.0 (`plugins/`), Claude Code / Codex / Cursor / Copilot CLI / Grok Build marketplaces, Gemini CLI extension (`gemini-extension.json` + `.tar.gz`), `skills.sh`, and `scripts/sync_skills.py`.
- **CI:** Single GitHub Actions job (`.github/workflows/ci.yml`, Python 3.13) running `validate_skills.py --strict --run-scripts` (manifests, links, zero-leak hygiene, `py_compile`, `--help`, doc-style dogfood, `unittest discover`).

## 3. Existing Agent, Harness & Orchestration Patterns (Already Built)
- **Harness & Agency:** `coding-agent-harness-engineering` (2x2 Feedforward/Feedback × CPU/LLM, `HRN01-06`, `audit_harness.py`), `agent-authoring` (Tool/Skill/Sub-Agent routing), `llm-dsl-and-structured-boundaries` (strict JSON schemas/SPDD, `DSL01-06`).
- **Orchestration & Durability:** `orchestrator-working-memory-budget` (disjoint POSIX `write_scopes`, turn/token caps, DAG fan-out, compact handoffs, `ORC01-06`), `durable-agent-execution` (Steps/WAL/replay/Sagas, `DUR01-06`), `factory-orchestrator` (tick lock, warm-rework, P0 QA preemption), `spin-watchdog` (transcript spin breaker, 45/75/100 cliff budgets, 2-strike reset), `factory-postmortem-audit`.
- **SDD & Autonomous SDLC:** `spec-driven-design`, `sdd-execution-kickoff` (`KOF01-13`), `spec-and-slice`, `pm-bot`, `codebase-recon`, `architect-bot`, `po-sm-sharding` (`tickets.toml` DAG), `dev-station`, `qa-station`, `ux-and-docs`.
- **Memory, Security, Verification & Observability:** `mosan-core` (prose spec for SQLite SiLA/OSGM memory & Gate 2 critic—no code here), `agentic-security-boundaries` (Lethal Trifecta, VibeSec AST sinks, STRIDE, `SEC01-06`), `adversarial-{spec-to-tdd,diff-review,artifact-review}`, `release-evidence-gate`, `contract-driven-verification` (`CDC01-06`), `deterministic-simulation-testing` (`DST01-06`), `tests-as-data-and-verification-shapes` (`TAD01-06`), `domain-oriented-observability` (`OBS01-06`), plus 13 Fowler architecture/refactoring/migration/CD/DDD/perf/docs/UX skills.

## 4. License & Legal Constraints
- **License:** **Apache-2.0** (`LICENSE`, all plugin manifests). Zero-leak policy (`validate_skills.py` blocks corp/personal/secret strings).
- **ADOPT Rule:** Only Apache-2.0-compatible licenses (MIT, BSD-2/3, Apache-2.0, ISC; MPL-2.0 only as external tool). **REJECT** GPL/AGPL/SSPL/BSL/proprietary/unlicensed repos for `ADOPT` (clean-room concept `ABSORB` into prose/stdlib gates allowed without code copying).

## 5. Gaps, Pain Points & Evaluation Lens
- **No Execution Runtime / Sandbox:** 20/47 skills (incl. all 10 `autonomous-sdlc-skills` and `mosan-core`) are prose-only; the 27 scripts are read-only static AST/manifest gates. No live orchestrator runner, container/OS sandbox, or egress firewall exists here.
- **No Host Hooks or Unified Tool/MCP Bridge:** Bundles ship skills only—no executable `hooks.json` pre/post-tool guards, pre-commit wiring, or unified CLI/MCP server exposing the 27 gates.
- **No Live Agent/Skill Evals:** Zero LLM trajectory benchmarks, skill-trigger/activation evals, or prompt regression harnesses (and 4 older scripts—`check_atomic_commit`, `check_sdd_spec`, `sdd_kickoff_tool`, `check_doc_style`—lack dedicated `tests/test_*.py`).
- **No Concrete Memory/Context Engine:** No runnable compaction, episodic memory store, or dynamic context-budget manager (only static rules & `mosan-core` spec).
- **Python-Centric Static Gates:** Most of the 27 AST validators target Python only (limited TS/Go/Rust/multi-language coverage).
- **Decision Lens:** Preserve **zero-dep stdlib Python + portable Markdown** core. **ADOPT** only permissive, standalone CLI/MCP/sandbox/eval/hook tools that plug cleanly around the repo without adding core runtime deps. **ABSORB** concrete mechanisms (hook protocols, compaction/context-budget tricks, skill-eval harnesses, sandbox policies, multi-lang static checks, durable-execution/worktree patterns) that close the gaps above. **REJECT** redundant prompt packs, generic agent frameworks, bloated UI/low-code suites, or vendor-locked runtimes duplicating our 47 skills.
