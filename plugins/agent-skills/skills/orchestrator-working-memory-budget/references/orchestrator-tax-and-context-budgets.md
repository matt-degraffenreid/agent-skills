# Orchestrator Tax, Context Budgets, and Manifest Schemas

Concrete `orchestration.json` manifest patterns, before/after refactors for rules `ORC01`-`ORC06`, multi-agent context-engineering economics, CLI contracts, and a read-only sub-agent template grounded in Martin Fowler architecture references.

## 1. Canonical `orchestration.json` Schema & Passing Example

Place `orchestration.json` at the repository root (auto-discovered by `check_orchestration_budget.py`) or supply it explicitly via `--manifest`.

```json
{
  "max_parallel_workers": 2,
  "max_delegation_depth": 2,
  "max_orchestrator_context_tokens": 32000,
  "exempt_paths": [
    "generated/**",
    "tests/fixtures/**"
  ],
  "workers": [
    {
      "id": "auth-implementer",
      "wave": 0,
      "parallel_group": "wave-0-impl",
      "depends_on": [],
      "read_only": false,
      "repo_wide_git_ops": false,
      "write_scopes": ["src/auth/**"],
      "max_turns": 12,
      "max_tokens": 60000,
      "timeout_seconds": 300,
      "return_mode": "structured_summary",
      "poll_full_transcript": false,
      "handoff_schema": {
        "required": ["status", "changed_files", "verification_command", "summary"],
        "max_summary_chars": 1500
      }
    },
    {
      "id": "billing-implementer",
      "wave": 0,
      "parallel_group": "wave-0-impl",
      "depends_on": [],
      "read_only": false,
      "repo_wide_git_ops": false,
      "write_scopes": ["src/billing/**"],
      "max_turns": 12,
      "max_tokens": 60000,
      "timeout_seconds": 300,
      "return_mode": "artifact_pointer",
      "poll_full_transcript": false,
      "handoff_artifact": "artifacts/billing_handoff.json",
      "max_summary_tokens": 400
    },
    {
      "id": "integration-verifier",
      "wave": 1,
      "parallel_group": "wave-1-verify",
      "depends_on": ["auth-implementer", "billing-implementer"],
      "read_only": true,
      "repo_wide_git_ops": false,
      "write_scopes": [],
      "max_turns": 8,
      "max_tokens": 30000,
      "timeout_seconds": 180,
      "return_mode": "structured_summary",
      "poll_full_transcript": false,
      "handoff_schema": {
        "required": ["verdict", "checked_suites", "blockers"],
        "max_summary_tokens": 350
      }
    }
  ]
}
```

### Key Schema Invariants

- **Concurrency & serialization (`ORC01`, `ORC03`):**
  - Distinct integer `wave` values execute sequentially (`wave` defaults to `0`).
  - `parallel_group` is a display/grouping label only and **never** serializes two workers on the same `wave` without an explicit `depends_on` edge.
  - Two workers are concurrent iff they share the same `wave` and neither transitively depends on the other via `depends_on`.
  - `write_scopes` overlap is computed via iterative POSIX glob intersection over `.`/`..`-normalized paths (`**` matches `>= 0` path segments or inline cross-slash spans; single-segment `*`, `?`, and POSIX character classes `[...]` overlap iff a common path matches both). Thus `src/auth/**` vs. `src/auth_v2/**`, `src/*.py` vs. `src/sub/a.py`, `src/[ab].py` vs. `src/[cd].py`, and `**/*.py` vs. `tests/*.md` are disjoint, whereas `src/**` vs. `src/auth/login.py`, `src/[ab].py` vs. `src/a.py`, `src/a/../b/c.py` vs. `src/b/c.py`, and `**/*.py` vs. `tests/test_a.py` overlap.
  - Any worker running concurrently with one or more peers MUST keep `repo_wide_git_ops: false` so no agent runs `git stash`, `git checkout`, or `git reset` against a shared working tree.
- **Execution budgets (`ORC02`):** Every worker must declare positive strict integers for `max_turns` and `max_tokens` (booleans rejected) and a positive finite number for `timeout_seconds`. Optional `max_orchestrator_context_tokens`, when present, must also be a positive strict integer.
- **DAG acyclicity & peak concurrency (`ORC03`):** `max_parallel_workers` and `max_delegation_depth` must be positive strict integers. `depends_on` is validated via Kahn's algorithm for cycles, self-dependencies, dangling IDs, and wave inversions (`wave(dep) > wave(worker)`). Peak concurrency is `max(count of workers sharing identical (wave, dep_level))` where `dep_level(w) = 0` when `w.depends_on` is empty and `1 + max(dep_level(d) for d in w.depends_on)` otherwise; `peak_concurrency` must not exceed `max_parallel_workers`.
- **Working-memory isolation & handoffs (`ORC04`, `ORC05`):** Workers must never set `return_mode` to `raw_transcript`, `full_log`, `raw_stdout`, or `jsonl_transcript` or set `poll_full_transcript: true`. Every worker must define a valid `handoff_schema` (non-empty `required` list of strings) or non-empty `handoff_artifact` AND a positive `max_summary_chars` or `max_summary_tokens` cap.

---

## 2. Before / After Refactors (`ORC01`-`ORC06`)

### `ORC01`: Overlapping Concurrent Writes & Repo-Wide Git Ops -> Disjoint Scopes or Wave Serialization

**Before (concurrent workers on `wave: 0` collide on `src/**` and mutate shared git state):**
```json
{
  "max_parallel_workers": 2,
  "max_delegation_depth": 1,
  "workers": [
    {
      "id": "worker-a",
      "wave": 0,
      "parallel_group": "alpha",
      "write_scopes": ["src/**"],
      "repo_wide_git_ops": true,
      "max_turns": 8,
      "max_tokens": 40000,
      "timeout_seconds": 120,
      "handoff_schema": {"required": ["status"], "max_summary_chars": 800}
    },
    {
      "id": "worker-b",
      "wave": 0,
      "parallel_group": "beta",
      "write_scopes": ["src/auth/login.py"],
      "repo_wide_git_ops": false,
      "max_turns": 8,
      "max_tokens": 40000,
      "timeout_seconds": 120,
      "handoff_schema": {"required": ["status"], "max_summary_chars": 800}
    }
  ]
}
```

**After (disjoint write scopes on `wave: 0`, or serialize overlapping writers via `wave` / `depends_on`, with `repo_wide_git_ops: false`):**
```json
{
  "max_parallel_workers": 2,
  "max_delegation_depth": 1,
  "workers": [
    {
      "id": "worker-a",
      "wave": 0,
      "write_scopes": ["src/payments/**"],
      "repo_wide_git_ops": false,
      "max_turns": 8,
      "max_tokens": 40000,
      "timeout_seconds": 120,
      "handoff_schema": {"required": ["status"], "max_summary_chars": 800}
    },
    {
      "id": "worker-b",
      "wave": 0,
      "write_scopes": ["src/auth/login.py"],
      "repo_wide_git_ops": false,
      "max_turns": 8,
      "max_tokens": 40000,
      "timeout_seconds": 120,
      "handoff_schema": {"required": ["status"], "max_summary_chars": 800}
    }
  ]
}
```

### `ORC02`: Unbounded Dispatch -> Explicit Turn, Token, and Timeout Caps

**Before (missing or invalid budget arguments on Python dispatch):**
```python
def run_orchestrator(task: str) -> dict[str, object]:
    return spawn_worker(task=task, timeout_seconds=None, max_turns=0)
```

**After (pass a non-`None` `budget`/`config` object or explicit positive timeout plus turn/token caps):**
```python
def run_orchestrator(task: str) -> dict[str, object]:
    return spawn_worker(
        task=task,
        timeout_seconds=180,
        max_turns=10,
        max_tokens=40000,
    )
```

### `ORC03`: Unbounded Fan-Out & Unguarded Recursion -> Bounded Concurrency & Depth Guards

**Before (unbounded loop fan-out and recursion without depth ceiling):**
```python
def fan_out(tasks: list[str], budget: object) -> None:
    for task in tasks:
        spawn_worker(task=task, budget=budget)


def delegate_recursive(task: str, budget: object) -> object:
    result = invoke_subagent(task=task, budget=budget)
    if result.next_task:
        return delegate_recursive(result.next_task, budget)
    return result
```

**After (explicit concurrency semaphore / slice bound and depth comparison guard):**
```python
from concurrent.futures import ThreadPoolExecutor


def fan_out(tasks: list[str], budget: object, max_workers: int = 3) -> None:
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for task in tasks[:max_workers]:
            pool.submit(spawn_worker, task=task, budget=budget)


def delegate_recursive(
    task: str,
    budget: object,
    depth: int = 0,
    max_depth: int = 2,
) -> object:
    if depth >= max_depth:
        return None
    result = invoke_subagent(task=task, budget=budget)
    if result.next_task:
        return delegate_recursive(result.next_task, budget, depth + 1, max_depth)
    return result
```

### `ORC04` & `ORC05`: Raw Transcript Polling -> Compact Schema-Bounded Handoffs

**Before (appending raw subagent stdout/transcript directly into orchestrator messages):**
```python
def orchestrator_collect(messages: list[dict[str, str]], result: object) -> None:
    messages.append({"role": "tool", "content": result.raw_output})
```

**After (extract structured handoff or compact summary within the worker's declared cap; log full transcripts out-of-band):**
```python
import logging

logger = logging.getLogger(__name__)


def orchestrator_collect(messages: list[dict[str, str]], result: object) -> None:
    logger.debug("Archived full worker output out-of-band: %d bytes", len(result.raw_output))
    handoff = extract_handoff(result.raw_output)
    messages.append({"role": "tool", "content": handoff})
```

### `ORC06`: Orchestrator Bulk File Ingestion -> Scoped Worker or Deterministic Tool

**Before (orchestrator reads an entire tree directly into prompt context):**
```python
from pathlib import Path


def orchestrator_plan(repo: Path) -> str:
    prompt = ""
    for path in repo.glob("src/*.py"):
        prompt += path.read_text(encoding="utf-8")
    return prompt
```

**After (orchestrator reads compact manifest pointers or delegates scanning to a scoped worker/tool):**
```python
from pathlib import Path


def orchestrator_plan(repo: Path, budget: object) -> object:
    manifest_summary = (repo / "orchestration.json").read_text(encoding="utf-8")
    return spawn_worker(
        task="Inspect src/ and return compact API inventory.",
        context_pointer=manifest_summary[:500],
        budget=budget,
    )
```

---

## 3. Working-Memory Economics & Multi-Agent Context Engineering

These rules distill concrete lessons from four published engineering analyses on `martinfowler.com`:

1. **The Orchestrator's Working Memory Is the Scarce Resource (*The Orchestrator's Tax*, Rahul Garg):**
   - Speed and parallelism are side effects; the primary value of a subagent is what it keeps *out* of the orchestrator's context window.
   - Casual status checks that pull raw background-agent transcripts import tens of thousands of tokens of JSONL, tool output, and intermediate reasoning directly into the parent thread (`ORC04`, `ORC05`).
   - Splitting tightly coupled tasks in the same subsystem forces every sibling worker to pay the same orientation cost independently (cognitive locality matters more than raw worker count).
   - Single-threaded habits like `git stash` and `git stash pop` create structural races the moment multiple writers share a working tree (`ORC01`).
   - Encode lessons as crisp, standing deterministic rules rather than piling on heavyweight governance ceremony.
2. **Breaking the Frustration Loop (*Patterns for Reducing Friction in AI-Assisted Development*, Rahul Garg):**
   - Judging AI collaboration by raw generation speed ("The Speed Trap") hides post-generation review and correction loops caused by unprimed models emitting generic defaults.
   - Five patterns stabilize a shared mental model across orchestrators and workers: **Knowledge Priming**, **Design-First Collaboration**, **Encoding Team Standards**, **Context Anchoring**, and a **Feedback Flywheel**—preventing early architectural context from eroding as sessions lengthen.
3. **Context Engineering + Harness Engineering in Production (*Building Reliable Agentic AI Systems*, Sarang Sanjay Kulkarni):**
   - Bayer's PRINCE platform demonstrates that production agent reliability requires both **context engineering** (controlling what each specialized step—Researcher, Reflection, Writer—receives and *does not* receive) and **harness engineering** (orchestration, tool boundaries, state persistence, retries, fallbacks, validation, and reflection loops).
4. **Isolated Context Windows & Autonomy Limits (*How far can we push AI autonomy in code generation?*, Birgitta Böckeler):**
   - Separating subtasks into distinct LLM sessions ("subtasking")—each with a narrow role and its own context window—improves reliability over one monolithic TODO thread.
   - Even with multi-agent subtasking, rising domain complexity triggers whac-a-mole regressions, overeagerness, silent assumption filling, and agents declaring success despite failing tests—requiring deterministic verification scripts, codebase modularization, and explicit review loops.

---

## 4. CLI Usage & Exit-Code Contract

```bash
python3 -B scripts/check_orchestration_budget.py \
  [--repo <dir>] \
  [--manifest <orchestration.json>] \
  [--diff-only] [--base-ref HEAD] [--changed-files <csv>] \
  [--strict] [--json]
```

| Exit Code | Meaning | Behavior |
|---|---|---|
| `0` | Passed | Zero `ERROR` findings (and zero `WARNING` findings when `--strict` is set). |
| `1` | Rule violation(s) | One or more `ORC01`-`ORC06` findings emitted in text or structured JSON (`tool`, `passed`, `error_count`, `warning_count`, `diff_only`, `checked_files`, `findings`). |
| `2` | Fail-closed input/config error | Invalid CLI flags, missing explicit `--manifest`, malformed JSON / non-RFC-8259 constants (`NaN`, `Infinity`), structural container corruption (e.g., `"workers": "bad"`), Python `SyntaxError`, `--diff-only` outside git, invalid non-`HEAD` `--base-ref`, or escaping/missing `--changed-files`. Emits JSON to `stdout` when `--json` is passed. |

Under `--diff-only` or `--changed-files`, manifest rules (`ORC01`, `ORC02`-manifest, `ORC03`-manifest, `ORC04`-manifest, `ORC05`) remain manifest-wide while Python AST checks (`ORC02`, `ORC03`, `ORC04`, `ORC06`) are scoped strictly to changed/untracked files and overlapping AST spans.

---

## 5. Scoped Sub-Agent Template: Orchestration Topology & Context Auditor

When reviewing orchestration plans inside an autonomous multi-station agentic developer loop, enforce narrow Tool/Skill/Sub-Agent boundaries:

- **Persona Prompt (identity and default posture only, zero embedded step-by-step scripts):**
  > You are a read-only Orchestration Topology & Context Auditor. Inspect orchestration manifests, worker write-scope graphs, DAG wave schedules, and handoff schemas to surface write collisions, unbounded delegation budgets, and working-memory leaks. Propose minimal scope splits or wave serialization edges. Never spawn workers or modify repository files.
- **Scoped Read-Only Toolset:**
  - `check_orchestration_budget.py` (deterministic `ORC01`-`ORC06` gate)
  - Read-only manifest/file viewer (`orchestration.json` and orchestrator modules)
- **Structured Handoff Output (`max_summary_tokens <= 400`):**
  - `verdict` (`PASS | FAIL`), `overlapping_pairs`, `peak_concurrency`, `budget_gaps`, `context_leak_sites`, and minimal recommended topology changes.

---

## 6. Primary Sources

- Rahul Garg, *The Orchestrator's Tax* (16 July 2026) — https://martinfowler.com/articles/orchestrator-tax.html
- Rahul Garg, *Patterns for Reducing Friction in AI-Assisted Development* (08 April 2026) — https://martinfowler.com/articles/reduce-friction-ai/
- Sarang Sanjay Kulkarni, *Building Reliable Agentic AI Systems* (16 June 2026) — https://martinfowler.com/articles/reliable-llm-bayer.html
- Birgitta Böckeler, *How far can we push AI autonomy in code generation?* (05 August 2025) — https://martinfowler.com/articles/pushing-ai-autonomy.html
