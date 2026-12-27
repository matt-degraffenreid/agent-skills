# Mechanical Sympathy, LMAX Architecture & Performance Thresholds Reference

Detailed architectural principles, LMAX single-writer and Disruptor design mechanics, distribution-aware benchmarking, Threshold Test ratcheting, canonical `benchmark.json` and `baseline.json`/`perf_budget.json` schemas, Before/After refactors for `PRF01`–`PRF06`, CLI contract, and read-only sub-agent specification for the `mechanical-sympathy-and-performance-invariants` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in four verified primary references:

- **Principles of Mechanical Sympathy** — Caer Sanders (07 April 2026): `https://martinfowler.com/articles/mechanical-sympathy-principles.html`
- **The LMAX Architecture** — Martin Fowler (12 July 2011): `https://martinfowler.com/articles/lmax.html`
- **Threshold Test** — Martin Fowler (12 September 2013): `https://martinfowler.com/bliki/ThresholdTest.html`
- **Don't Compare Averages** — Martin Fowler (24 September 2020): `https://martinfowler.com/articles/dont-compare-averages.html`

## 2. Core Principles of Mechanical Sympathy

Sir Jackie Stewart coined the phrase *"Mechanical Sympathy"* in motor racing, and Martin Thompson brought it to software engineering in 2011: software performs best when designed in harmony with how modern CPUs, caches, memory hierarchies, and I/O devices actually work (*Principles of Mechanical Sympathy*).

### 2.1 Predictable Sequential Memory & I/O Access
Modern CPUs layer core-local registers/buffers, per-core L1 and L2 caches, shared L3 cache, and slow main RAM. Hardware prefetchers bet on temporal locality, spatial locality, and predictable linear traversal. Linear sequential scans beat random point-by-point lookups across memory pages, disks, and remote services alike:
- In data-intensive code and ETL pipelines, prefer sequential scans, bulk fetches, and `executemany` over per-key N+1 loops (`PRF01`).
- Inside hot loops, avoid quadratic string/bytes re-allocation (`+=`), O(N) head insertions (`list.insert(0, ...)`), and repeated regex compilation (`re.compile(...)`) (`PRF05`).

### 2.2 Cache Lines and False Sharing
Caches load and store contiguous chunks called **cache lines** (typically 64 bytes). When two CPU cores write to two independent variables residing on the same cache line, they force L3 cache-line bouncing (**false sharing**), causing latency to degrade nearly linearly with thread count. Read-only sharing scales cleanly across core-local caches; write contention destroys locality. In low-latency concurrent primitives, pad independently written counters onto distinct cache lines or eliminate multi-writer mutation altogether.

### 2.3 The Single-Writer Principle
Mutexes introduce lock contention, kernel context switches (which evict warm CPU caches), head-of-line blocking, and race conditions. Under the **Single-Writer Principle**, dedicate a single thread or actor to own all writes to a given data structure or resource, while other threads submit work asynchronously over bounded queues or ring buffers (`PRF02`, `PRF06`).

### 2.4 Natural Batching
Martin Thompson's **Natural Batching** (previously termed "Smart Batching") eliminates the idle wait penalty of fixed-interval timeout batching: a single writer begins forming a batch as soon as work arrives in its queue and flushes the batch immediately when either the queue drains empty or the maximum batch size is reached. For a 100 µs batch processing time, natural batching achieves 100 µs best-case and 200 µs worst-case latency versus 200 µs best-case and 400 µs worst-case for a 100 µs timeout-based batcher.

### 2.5 Observability Before Optimization
Measure before optimizing (*Principles of Mechanical Sympathy*): define concrete SLIs, SLOs, and SLAs first so optimization targets real bottlenecks and stops once thresholds are met.

## 3. The LMAX Architecture & Disruptor Mechanics

Martin Fowler's study of **The LMAX Architecture** demonstrates how mechanical sympathy removes concurrency complexity while achieving 6 million complex orders per second on a single thread on commodity hardware:

1. **Single-Threaded In-Memory Business Logic Processor:** Processes events sequentially without locks or ORM/database round-trips in the hot path. Durability and rapid failover come from **Event Sourcing** (durable sequential journaling onto disk — *"disk is the new tape"*), periodic snapshots, and active-standby replicas switching over in microseconds.
2. **Isolating Slow External I/O:** External network or database calls block a single-threaded processor. Tease slow I/O out of the core processor by emitting an outbound request event and continuing to process other events until a response event arrives on the input stream.
3. **Bounded Lock-Free Ring Buffers (Disruptors):** Conventional queues fail the Single-Writer Principle because both producers and consumers mutate queue state under locks, causing cache misses and context switches. A **Disruptor** replaces multi-queue networks with a fixed, power-of-two **bounded ring buffer** (`PRF02`) where each producer and consumer owns its own cache-line-padded 64-bit monotonic sequence counter and lagging consumers catch up in natural batches.
4. **Data Structure & GC Sympathy:** Choose cache-friendly structures (such as primitive-key array-backed maps) and avoid mid-lived garbage that fragments older GC generations (`PRF05`).
5. **Performance Tests First & Harness Calibration:** Even experienced engineers mispredict performance without measurement. Write performance tests first and calibrate the harness against null components to prove the test runner itself is not the bottleneck.

## 4. Distribution-Aware Benchmarking & Threshold Tests

### 4.1 Don't Compare Averages (`PRF03`)
Martin Fowler's *Don't Compare Averages* shows why comparing groups by arithmetic mean alone misleads engineering and business decisions:
- **Outlier distortion:** A single extreme value can dominate the mean while almost every other observation degrades (Fowler's Bob example: one +80% account yields a 7.9% mean even though all other accounts shrank; likewise, adding one billionaire to a room of a hundred people makes the mean net worth $1B).
- **Hidden shape and multimodality:** Two distributions with the identical mean (5.0%) can behave completely differently — one tightly consistent (~5%) and another bimodal (~10% vs ~2%).
- **Remediation:** Always inspect distributions (strip charts, histograms, density plots, box plots, or violin plots), collect an adequate `sample_count` (default `>= 30`), and gate regressions on monotonic tail percentiles (`p50 <= p95 <= p99`) rather than `mean`/`avg` alone.

### 4.2 Threshold Tests & Ratcheting (`PRF04`)
A **Threshold Test** runs inside the Deployment Pipeline and fails the build when a measured metric crosses its threshold (*Threshold Test*):
- **Immediate commit attribution:** Catching an N+1 query or latency spike on the introducing commit prevents regressions from accumulating and masking future slowdowns.
- **Ratcheting:** Whenever a commit improves latency or throughput, tighten the threshold in `baseline.json`/`perf_budget.json` so performance improves monotonically over time.
- **Conscious relaxation:** If a threshold proves genuinely too aggressive, adjust it deliberately through version-controlled review rather than silently deleting the benchmark entry or weakening the gate.

## 5. Canonical Benchmark & Budget Schemas

`check_performance_invariants.py` auto-discovers `<path>/benchmark.json` and `<path>/baseline.json` (falling back to `<path>/perf_budget.json`), and also accepts a single `.json` benchmark file directly as `<path>`.

### 5.1 Candidate `benchmark.json`
```json
{
  "benchmarks": [
    {
      "name": "order_match",
      "sample_count": 500,
      "p50_ms": 1.2,
      "p95_ms": 2.4,
      "p99_ms": 3.8,
      "throughput_rps": 12000.0,
      "mean_ms": 1.45
    }
  ]
}
```

### 5.2 Budget `baseline.json` / `perf_budget.json`
```json
{
  "min_sample_count": 30,
  "max_regression_pct": 10.0,
  "budgets": {
    "order_match": {
      "baseline_p95_ms": 2.3,
      "baseline_p99_ms": 3.6,
      "max_p95_ms": 3.0,
      "max_p99_ms": 4.5,
      "baseline_throughput_rps": 11500.0,
      "min_throughput_rps": 10000.0,
      "max_regression_pct": 10.0
    }
  }
}
```

### Schema & Precedence Rules
- **Strict RFC-8259 JSON:** `NaN`, `Infinity`, and `-Infinity` fail closed with exit `2` (`INVALID_JSON`).
- **Budget Precedence:** External `--baseline` / `baseline.json` / `perf_budget.json` overrides inline `benchmark.json` `"budgets"` per benchmark name so candidate outputs cannot weaken externally governed budgets.
- **Tolerance & Sample-Floor Precedence:**
  - `--max-regression-pct`: Explicit CLI `--max-regression-pct` (highest precedence — overrides both top-level `baseline.json` `max_regression_pct` and per-benchmark `budgets.<name>.max_regression_pct`) > per-benchmark `budgets.<name>.max_regression_pct` > top-level `baseline.json` `max_regression_pct` > built-in default `10.0`.
  - `--min-samples`: Explicit CLI `--min-samples` > top-level `baseline.json` `min_sample_count` > built-in default `30`.
- **Boundary Tolerance (`1e-9`):** Comparisons use a `1e-9` tolerance (`p95 > limit + 1e-9`, `throughput < floor - 1e-9`) to prevent IEEE-754 rounding flakes at exact boundaries.
- **Required Distribution Fields (`PRF03`):** Every benchmark entry must provide a non-boolean integer `sample_count >= min_samples` (default `30`), non-negative finite `p95_ms`/`p95` and `p99_ms`/`p99`, and monotonic ordering `p50 <= p95 <= p99`. Supplemental `mean_ms` is permitted alongside `p95` and `p99`.

## 6. Concrete Before/After Refactors (`PRF01`–`PRF06`)

### 6.1 Eliminating N+1 Loop I/O (`PRF01`)
**Before (Fails `PRF01` — Per-Item HTTP & SQLAlchemy/ORM Queries Inside Loop & Comprehension):**
```python
import requests

def fetch_profiles(user_ids: list[str], cursor, session) -> list[dict]:
    profiles = [requests.get(f"https://api.example.com/u/{uid}").json() for uid in user_ids]
    for uid in user_ids:
        cursor.execute("SELECT * FROM accounts WHERE id = ?", (uid,))
        _user = session.get(Account, uid)
    return profiles
```
**After (Passes `PRF01` — Batched Fetch & Bulk Execution):**
```python
import requests

def fetch_profiles(user_ids: list[str], cursor, session) -> list[dict]:
    resp = requests.post("https://api.example.com/u/batch", json={"ids": user_ids})
    cursor.executemany("UPDATE accounts SET synced = 1 WHERE id = ?", [(u,) for u in user_ids])
    _accounts = list(session.scalars(select(Account).where(Account.id.in_(user_ids))))
    return resp.json()
```
`PRF01` flags per-item DB/ORM queries (`execute`, `scalar`, `scalars`, `query`, and `get` on DB/ORM sessions such as `session`, `db`, `db_session`, `async_session`) inside loops and comprehensions while keeping non-DB `dict.get`/`cache.get`, outer `with open(path) as f: for line in f:`, and explicit `# prf: allow-loop-io -- <reason>` annotations exempt.

### 6.2 Enforcing Bounded Queue Backpressure (`PRF02`)
**Before (Fails `PRF02` — Unbounded Queues & `SimpleQueue`):**
```python
import collections
import queue

work_queue = queue.Queue()
fast_queue = queue.SimpleQueue()
event_buffer = collections.deque()
```
**After (Passes `PRF02` — Explicit Positive Capacities):**
```python
import collections
import queue

MAX_BACKLOG = 1024
work_queue = queue.Queue(maxsize=MAX_BACKLOG)
fast_queue = queue.Queue(maxsize=MAX_BACKLOG)
event_buffer = collections.deque(maxlen=MAX_BACKLOG)
```
Non-queue local `deque([start])` (e.g., graph BFS outside queue/worker/pipeline modules) passes without false positives.

### 6.3 Replacing Average-Only Checks with Tail Percentiles (`PRF03`)
**Before (Fails `PRF03` — Mean-Only Assertion Without `p95`/`p99`):**
```python
import statistics

def bench_checkout(latencies_ms: list[float]) -> None:
    assert statistics.mean(latencies_ms) < 25.0
```
**After (Passes `PRF03` — Sample Count & Monotonic Tail Percentiles):**
```python
import statistics

def bench_checkout(latencies_ms: list[float]) -> None:
    assert len(latencies_ms) >= 30
    quantiles = statistics.quantiles(latencies_ms, n=100)
    p95_ms, p99_ms = quantiles[94], quantiles[98]
    assert p95_ms <= p99_ms
    assert p95_ms < 25.0 and p99_ms < 40.0
```

### 6.4 Passing Threshold Tests Against Baselines (`PRF04`)
**Before (Fails `PRF04` — Candidate Regresses Past `baseline_p95_ms * 1.10` or Drops a Budgeted Entry):**
```json
{
  "benchmarks": [
    {"name": "order_match", "sample_count": 200, "p95_ms": 3.5, "p99_ms": 5.2, "throughput_rps": 8500.0}
  ]
}
```
**After (Passes `PRF04` — Within Ceilings and Tolerance, Then Ratchet Baseline):**
```json
{
  "benchmarks": [
    {"name": "order_match", "sample_count": 200, "p95_ms": 2.4, "p99_ms": 3.8, "throughput_rps": 11800.0}
  ]
}
```

### 6.5 Removing Hot-Loop Quadratic Allocations (`PRF05`)
**Before (Fails `PRF05` — Loop `+=` String Concat, `insert(0)`, and Loop `re.compile`):**
```python
import re

def render_lines(rows: list[str]) -> list[str]:
    out = ""
    ordered: list[str] = []
    for row in rows:
        if re.compile(r"^\d+").match(row):
            out += f"{row}\n"
            ordered.insert(0, row)
    return ordered
```
**After (Passes `PRF05` — Hoisted Pattern, List Join, and Bounded Deque):**
```python
import collections
import re

ROW_RE = re.compile(r"^\d+")

def render_lines(rows: list[str]) -> list[str]:
    parts: list[str] = []
    ordered: collections.deque[str] = collections.deque(maxlen=4096)
    for row in rows:
        if ROW_RE.match(row):
            parts.append(f"{row}\n")
            ordered.appendleft(row)
    _payload = "".join(parts)
    return list(ordered)
```

### 6.6 Single-Writer Isolation & Lock Boundaries (`PRF06`)
**Before (Fails `PRF06` — Unsynchronized Shared State Mutation Under Threads):**
```python
import threading

EVENTS: list[str] = []

def record(event: str) -> None:
    EVENTS.append(event)
```
**After (Passes `PRF06` — Single-Writer Bounded Queue Actor or Explicit Lock):**
```python
import queue
import threading

class EventWriter:
    def __init__(self) -> None:
        self._queue: queue.Queue[str] = queue.Queue(maxsize=1024)
        self._events: list[str] = []
        self._thread = threading.Thread(target=self._drain, daemon=True)

    def submit(self, event: str) -> None:
        self._queue.put(event)

    def _drain(self) -> None:  # prf: single-writer -- dedicated writer thread owns _events
        while True:
            self._events.append(self._queue.get())
```

## 7. Deterministic CLI Contract (`check_performance_invariants.py`)

```bash
# Full audit (auto-discovers benchmark.json + baseline.json/perf_budget.json)
python3 -B scripts/check_performance_invariants.py . --strict --json

# Explicit benchmark + baseline evaluation with tighter tolerance
python3 -B scripts/check_performance_invariants.py benchmark.json --baseline baseline.json --min-samples 50 --max-regression-pct 5.0 --json

# Diff-scoped AST checks (PRF01-PRF03, PRF05-PRF06) + manifest-wide thresholds (PRF03-PRF04)
python3 -B scripts/check_performance_invariants.py . --diff-only --base-ref HEAD --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more `PRF01`–`PRF06` findings emitted as exact 6-key JSON records (`severity`, `code`, `wall`, `path`, `message`, `instruction`).
- **Exit `2`:** Fail-closed CLI usage error, invalid numeric flags (`--min-samples <= 0`, `--max-regression-pct < 0` or `NaN`/`Inf`), invalid `--base-ref` (leading `-` or unknown ref), missing/escaping symlink path (`SYMLINK_ESCAPE`), malformed or non-RFC-8259 JSON, Python syntax error, or non-git `--diff-only` (`NOT_A_GIT_REPO`).

## 8. Read-Only Sub-Agent Specification

- **Persona:** *Mechanical Sympathy & Performance Threshold Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Inspect Python hot paths, queue capacities, concurrency boundaries, `benchmark.json`, and `baseline.json`/`perf_budget.json`; invoke `check_performance_invariants.py` read-only and recommend batching, Single-Writer isolation, bounded queues, or percentile threshold fixes.
- **Hard Boundary:** Zero write permissions to relax performance budgets, delete budgeted benchmarks, lower `min_sample_count`, or silence percentile threshold gates.
