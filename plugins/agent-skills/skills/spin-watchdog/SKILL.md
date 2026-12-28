---
name: spin-watchdog
description: >-
  Runtime watchdog and execution-budget discipline for autonomous coding runs:
  transcript spin-loop detection with tool-error grace windows, risk-tiered
  tool-call cliff budgets (45/75/100), bounded SQLite hook lookups, 2-strike
  same-class clean resets, and Attack-the-Premise self-correction cards. Use
  when modifying or debugging transcript error inspection, cliff guards, hook
  telemetry, or recovery loops. Don't use for unrelated UI styling or deploys.
---

# Transcript Spin & Tool-Call Cliff Watchdog (`spin-watchdog`)

## Purpose
Guard autonomous coding runs against runaway repetition, premature kills on transient tool errors, false-positive step-budget aborts on complex tasks, unbounded hook-lookup stalls, and compound-error patching across rework rounds.

## Core Invariants

### 1. Transcript Spin-Loop & Grace-Window Detection
- **JSONL Inspection:** Scan the session transcript (`transcript.jsonl`) on each reconciliation tick.
- **Transient Error Grace Window (`tool_error_grace_seconds = 90`):** Mid-turn tool execution errors appear as `status == "ERROR"` with `type == "GENERIC"`. If `(now - created_at) < tool_error_grace_seconds`, treat the step as a live retry window rather than a fatal abort. Only abort when the error persists past the grace window or is non-`GENERIC`.
- **Consecutive Repeat Circuit Breaker (`max_consecutive_repeats = 3`):**
  - Trip on `>= 3` consecutive `status == "ERROR"` steps with identical error content.
  - Trip on `>= 3` consecutive steps with identical canonicalized `tool_calls` JSON signatures (`sort_keys=True`).
- **Dual-Site & Config Parity:** Keep `runtime_adapter.py` and `json_ledger.py` in 1:1 parity on defaults (`90s` grace, `3` repeats), and keep `config.toml` aligned with `config/schema.py` defaults whenever changing runtime watchdog thresholds.

### 2. Risk-Tiered Tool-Call Cliff Budgets
- **Why fixed-42 failed:** A hard fixed cap of 42 tool calls caused false-positive terminations on legitimate multi-file shards (for example, tasks running 57-127 calls that subsequently passed review on first try).
- **Risk-Tiered Resolution (`dev_tool_call_cliff_mode = "risk_tiered"`):**
  - `low`: `45` calls (single-file / trivial changes)
  - `medium`: `75` calls (`>= 2` allowed paths or `1` dependency)
  - `high`: `100` calls (external API contracts, `>= 2` dependencies, `>= 4` allowed paths, or infrastructure paths)
  - Explicit `dev_max_tool_calls > 0` overrides the tiered mode with a fixed cap (`tier = "fixed"`).
- **Hook, SQLite & Stop Coordination:**
  - Bound every `sqlite3.connect(...)` call in hook/ledger lookups with a finite `timeout=` and fail back cleanly to JSON state on contention.
  - When the pre-tool hook trips the cliff guard, persist `cliff_guard_triggered = true` in hook telemetry and deny further tool calls.
  - The stop hook MUST check `cliff_guard_triggered` and return `{"decision": "stop"}` so the aborted session terminates cleanly instead of looping on continuation reminders.
  - Hook CLI error boundaries must exit `0` with **0 bytes** on stdout (never emit `{}` on passthrough).

### 3. 2-Strike Same-Class Clean Reset & Attack-the-Premise
- **Fine-Grained Failure Classification:** Refine coarse failure buckets down to a specific rule tag (`rule:<tag>`), exception type (`exc:<name>`), or `symbol:<file_stem>.<symbol>` signature, and require overlapping production file stems so unrelated defects never collide into a false 2-strike reset.
- **Safe Reset Cap (`<= 500` changed lines):** Compute `git diff --numstat` total added + deleted lines before resetting. Run `git reset --hard <base_ref> && git clean -fd` only when `changed_lines <= 500`; above `500` lines, preserve verified work and target only the repeated failure.
- **Mandatory Attack-the-Premise Card:** After a 2-strike same-class bounce, require a 2-field self-correction card before handoff:
  - `Failed Assumption:` One concrete sentence (`>= 10` chars, `<= 2` sentences) naming the shared wrong premise.
  - `Read-Only Probe:` One concrete read-only command or runtime observation (`>= 8` chars) falsifying that premise.

## Verification & Reference
- Always inject deterministic UTC timestamps (`now=`) in transcript grace-window tests; never use wall-clock sleeps.
- See [cliff and reset contracts](references/cliff-and-reset-contracts.md) for exact field names, state transitions, and recovery invariants.
