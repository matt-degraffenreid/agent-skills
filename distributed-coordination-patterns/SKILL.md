---
name: distributed-coordination-patterns
description: >-
  Portable architectural guidelines and deterministic gate for distributed
  coordination, consensus safety, and transactionless design. Enforces Majority
  Quorum math, Generation Clock fencing tokens, bounded Leases and HeartBeat
  margins, Lamport/Hybrid Clocks and Version Vectors, Singular Update Queue
  serialization, and High-Water Mark committed-read bounds. Use when designing
  or auditing cluster configs, leader election, distributed locks, replicated
  logs, conflict resolution, or partitioned transactionless workflows. Do not
  use for single-node SQL tuning, HTTP client retries, or database migrations.
---

# Distributed Coordination Patterns

Networks drop packets, processes pause under garbage collection, and wall clocks drift backward under NTP. Build safety into distributed state through explicit quorum math, monotonic fencing tokens, time-bound leases, logical clocks, serialized update queues, and High-Water Mark read boundaries rather than trusting synchronized clocks or implicit distributed locks.

Read [references/distributed-coordination-and-consensus-guide.md](references/distributed-coordination-and-consensus-guide.md) for primary pattern summaries, canonical `cluster_config.json` schemas, Before/After Python refactors, and Transactionless guidance. Run [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) to enforce rules `DCP01`–`DCP06` deterministically.

## 1. Quorum Safety, Split-Brain Prevention & Transactionless Design (`DCP01`)

- **Size consensus clusters to `2f + 1` odd nodes (`DCP01`):** Require strict Majority Quorum (`W > N // 2`) so two disconnected partitions cannot both accept writes, and overlapping quorums (`R + W > N`) so every read intersects the latest committed write (*Majority Quorum*). Avoid even-node consensus clusters without an explicit external `tie_breaker`.
- **Prefer transactionless choreography across heavily partitioned stores:** When data spans many physical partitions or non-transactional resources, avoid brittle distributed transactions (*Transactionless*). Order commits with the most critical durable step first, check every commit outcome explicitly, and drive idempotent compensation or reconciliation on partial failure.

## 2. Generation Clocks, Bounded Leases & HeartBeat Margins (`DCP02`, `DCP03`)

- **Fence every leader and lock-protected storage write (`DCP02`):** Increment a persisted monotonic Generation Clock (Term/Epoch/Generation) on every leadership change (*Generation Clock*). Enable `fencing_token_enabled: true` on leases and require storage write methods (`write_*`, `put_*`, `commit_*`, `save_*`, `persist_*`) to accept a fencing token and reject stale tokens in a guard or forward them to a fenced downstream store—never assign the token without checking it.
- **Bound leases and size heartbeats with jitter headroom (`DCP03`):** Acquire and renew locks/leadership only with finite positive TTL keywords (`lease_ttl_ms`, `ttl_seconds`, `timeout`) so crashed holders release resources (*Lease*). Keep `heartbeat_interval_ms < lease_ttl_ms / 2` (ideally `<= lease_ttl_ms / 3`) to survive network jitter without spurious expiry or dual-leader split-brain (*HeartBeat*).

## 3. Logical Clocks, Singular Update Queues & High-Water Mark Reads (`DCP04`–`DCP06`)

- **Never order concurrent writes with bare wall clocks (`DCP04`):** Replace raw `time.time()` / `datetime.now()` last-write-wins comparisons in conflict resolution and replication handlers with a **Lamport Clock**, **Hybrid Clock (HLC)**, **Version Vector**, or monotonic compare-and-swap version token.
- **Serialize shared coordinator mutations (`DCP05`):** Funnel concurrent state changes in coordinator, leader, broker, consensus, and state-machine classes through a **Singular Update Queue** (single worker draining a queue asynchronously) or guard every mutating handler method consistently with an explicit lock.
- **Clamp reads at the High-Water Mark (`DCP06`):** Enforce `high_water_mark_enforced: true`, forbid `allow_uncommitted_reads: true`, and bound every replicated-log reader (`read_log*`, `read_entries*`, `get_entry*`, `serve_read*`) at `high_water_mark` / `commit_index` (*High-Water Mark*). When enabling **Follower Reads**, declare both finite positive `max_staleness_ms` and an explicit `staleness_contract`.

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_distributed_coordination.py . --strict --json
python3 -B scripts/check_distributed_coordination.py . --config cluster_config.json --strict --json
python3 -B scripts/check_distributed_coordination.py . --diff-only --base-ref HEAD --strict --json
```

When `--config` (`--cluster-config`) is omitted, the tool auto-discovers `<path>/cluster_config.json` (running AST checks `DCP02`–`DCP06` cleanly when absent). Under `--diff-only`, manifest checks on `cluster_config.json` (`DCP01`, `DCP02`, `DCP03`, `DCP06`) stay active while AST rules scope to changed lines and untracked files.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Distributed Coordination & Consensus Auditor* in an autonomous multi-station agentic developer loop.
- **Scope:** Audits quorum configurations, fencing-token guards, lease/heartbeat intervals, logical-clock ordering, update-queue serialization, and High-Water Mark read bounds. Holds zero write permissions to mutate cluster configs, weaken quorum/TTL bounds, or bypass fencing validation.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DCP01` Unsafe quorum math (`R+W<=N`, `W<=N//2`) or even consensus without tie-breaker | `W1-Contract` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| `DCP02` Lease missing fencing token or storage write lacking validated/forwarded token | `W1-Contract` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| `DCP03` Missing/non-positive lease TTL or `heartbeat_interval_ms >= lease_ttl_ms / 2` | `W3-MonolithLifecycle` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| `DCP04` Bare wall-clock (`time.time`/`datetime.now`) conflict/replica ordering | `W3-MonolithLifecycle` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| `DCP05` Unsynchronized concurrent coordinator state mutation lacking lock or queue | `W3-MonolithLifecycle` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| `DCP06` Uncommitted log read past High-Water Mark or unbounded follower reads | `W2-Parity` | [scripts/check_distributed_coordination.py](scripts/check_distributed_coordination.py) | YES |
| Transactionless commit ordering, compensation steps & partition recovery runbooks | `W2-Parity` / `W3` | Prose (Sections 1–3) | — |
