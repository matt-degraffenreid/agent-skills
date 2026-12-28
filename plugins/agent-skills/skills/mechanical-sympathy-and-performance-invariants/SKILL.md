---
name: mechanical-sympathy-and-performance-invariants
description: >-
  Portable architectural guidelines and deterministic gate for Mechanical
  Sympathy, LMAX Single-Writer and bounded-queue backpressure, hot-loop
  allocation hygiene, distribution-aware benchmarking, and Threshold Tests.
  Prevents N+1 loop I/O, unbounded in-memory queues, average-only benchmark
  comparisons, tail-latency regressions, O(N^2) loop allocations, and
  unsynchronized multi-writer contention. Use when designing or auditing
  performance-sensitive paths, concurrency boundaries, queues, or benchmark
  regression gates. Do not use for premature micro-optimization without SLIs,
  general style linting, or UI layout audits.
---

# Mechanical Sympathy and Performance Invariants

Software runs fastest when it works with modern hardware rather than against it: prefer predictable sequential access, isolate writes to a single thread, bound every queue for backpressure, and guard regressions with distribution-aware Threshold Tests instead of misleading averages.

Read [references/mechanical-sympathy-lmax-and-thresholds-guide.md](references/mechanical-sympathy-lmax-and-thresholds-guide.md) for the four grounded Martin Fowler architecture references, canonical `benchmark.json` and `baseline.json`/`perf_budget.json` schemas, and Before/After refactors. Run [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) to enforce rules `PRF01`–`PRF06` deterministically.

## 1. Hardware-Sympathetic Design & LMAX Principles (`PRF01`, `PRF02`, `PRF05`, `PRF06`)

- **Favor predictable sequential access and batching (`PRF01`):** CPUs, caches, disks, and remote APIs reward linear sequential scans and bulk calls. Never run per-item HTTP (`requests.*`, `httpx.*`, `urlopen`), single-row DB/ORM queries (`cursor.execute`, `session`/`db`/`db_session`/`async_session` calling `.execute`/`.scalar`/`.scalars`/`.get`/`.query`), or per-item `open(...)`/`read_text()` inside loops or comprehensions; use bulk endpoints, `executemany`, `IN (...)` batch queries, or a single outer sequential read.
- **Bound every queue for explicit backpressure (`PRF02`):** Like LMAX's fixed power-of-two Disruptor ring buffers, every in-memory queue (`queue.Queue`, `asyncio.Queue`, `multiprocessing.Queue`) must specify a positive `maxsize`, and producer/consumer `collections.deque` buffers must set a positive `maxlen`. Replace unbounded `queue.SimpleQueue()` with `queue.Queue(maxsize=N)`.
- **Eliminate hot-loop quadratic allocations (`PRF05`):** Inside loops, never build strings/bytes with `+=` or `buf = buf + ...` (collect in a list and `join` once), avoid `list.insert(0, ...)` (use bounded `deque.appendleft` or reverse once), and hoist loop-invariant `re.compile(...)` outside loops to reduce allocation and GC churn.
- **Apply the Single-Writer Principle (`PRF06`):** Lock contention and false sharing across 64-byte cache lines evict warm CPU caches and stall throughput. In concurrent modules, never mutate module globals or shared `self.<state>` unsynchronized: route writes through a single-writer actor/bounded queue (with Natural Batching — drain greedily until batch limit or empty queue) or guard mutations with explicit locks.
- **Measure before optimizing:** Define SLIs, SLOs, and SLAs first, keep slow external I/O off single-threaded core processors, and calibrate performance test harnesses against null components before tuning.

## 2. Distribution-Aware Benchmarks & Threshold Tests (`PRF03`, `PRF04`)

- **Never compare averages alone (`PRF03`):** Mean latency hides outliers and bimodal distributions (*Don't Compare Averages*). Require `sample_count >= 30` (configurable via `--min-samples`), non-negative finite metrics, and monotonic tail percentiles (`p50 <= p95 <= p99`) in both JSON benchmark artifacts and Python benchmark assertions.
- **Gate commits with ratcheting Threshold Tests (`PRF04`):** Compare candidate `benchmark.json` `p95_ms`, `p99_ms`, and `throughput_rps` against externally governed `baseline.json`/`perf_budget.json` ceilings and relative tolerances (`1e-9` boundary tolerance). External `--baseline` budgets override inline `benchmark.json` `"budgets"` per benchmark name; missing budgeted benchmarks fail closed. Tolerance precedence is explicit CLI `--max-regression-pct` (overrides both top-level and per-benchmark `budgets.<name>.max_regression_pct`) > per-benchmark `budgets.<name>.max_regression_pct` > top-level `baseline.json` `max_regression_pct` > built-in `10.0` (mirroring CLI `--min-samples` > `baseline.json` `min_sample_count` > `30`). Tighten thresholds (ratcheting) when performance improves, and only relax budgets consciously in review.

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_performance_invariants.py . --strict --json
python3 -B scripts/check_performance_invariants.py benchmark.json --baseline baseline.json --min-samples 30 --max-regression-pct 10.0 --json
python3 -B scripts/check_performance_invariants.py . --diff-only --base-ref HEAD --strict --json
```

When flags are omitted, the CLI auto-discovers `<path>/benchmark.json` and `<path>/baseline.json` (fallback `perf_budget.json`) and also accepts a single `.json` benchmark file directly. Under `--diff-only`, Python AST checks (`PRF01`–`PRF03`, `PRF05`–`PRF06`) scope to changed files and changed line spans (tracked plus untracked) while JSON benchmark and threshold gates (`PRF03`–`PRF04`) stay manifest-wide.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Mechanical Sympathy & Performance Threshold Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Audits N+1 loop I/O, bounded queues, hot-loop allocations, Single-Writer concurrency seams, and tail-percentile threshold compliance to propose minimal performance refactors. Holds zero write permissions to relax performance budgets, lower `min_sample_count`, or delete percentile gates.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `PRF01` N+1 remote, DB, or file I/O inside loops or comprehensions | `W3-MonolithLifecycle` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| `PRF02` Unbounded in-memory `Queue`, `SimpleQueue`, or queue/buffer `deque` | `W3-MonolithLifecycle` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| `PRF03` Average-only benchmark/budget, low `sample_count`, or invalid/inverted percentiles | `W5-AgentHarness` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| `PRF04` Threshold Test regression or missing budgeted benchmark vs. baseline/ceilings | `W5-AgentHarness` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| `PRF05` Hot-loop O(N^2) string/bytes concat, `list.insert(0)`, or loop `re.compile` | `W3-MonolithLifecycle` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| `PRF06` Multi-writer unsynchronized shared mutable state contention in concurrent paths | `W3-MonolithLifecycle` | [scripts/check_performance_invariants.py](scripts/check_performance_invariants.py) | YES |
| Cache-line padding, Natural Batching, and observability-first SLI/SLO scoping | `W3-MonolithLifecycle` | Prose (Section 1) | — |
| Harness calibration with null components, distribution plots, and threshold ratcheting | `W5-AgentHarness` | Prose (Sections 1–2) | — |
