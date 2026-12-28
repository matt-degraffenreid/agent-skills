---
name: factory-orchestrator
description: >-
  Control-loop, dispatch, lifecycle, quota-routing, and postmortem distillation
  skill for an autonomous SDLC orchestrator. Enforces tick serialization,
  stale-run recovery, circuit-breaker overrides, warm-rework caps, serial
  swarming with Priority-0 QA preemption, cross-file parity, and noise-free
  learnings consolidation.
---

# Autonomous SDLC Orchestrator (`factory-orchestrator`)

Use this skill when modifying or diagnosing orchestrator control loops, station dispatch, task lifecycle transitions, circuit-breaker overrides, stale-run recovery, warm-rework continuity, quota routing, hook-policy lookup, or postmortem/learnings distillation. See [orchestrator-invariants.md](references/orchestrator-invariants.md) for the full state-machine and cross-file parity checklist.

## 1. Serialized Tick Loop & Phase Ordering
- Always serialize ticks under `tick.lock` so daemon polls, auto-tick callbacks, and UI triggers cannot race into double-dispatch or slot over-subscription.
- Preserve strict phase order inside each tick:
  1. Poll open issues and isolate per-issue polling exceptions so one bad ticket never halts the tick.
  2. Reconcile progressed runs (`complete_progressed_runs`) before recovery so finished work is never misclassified as stale.
  3. Recover stale/timed-out/cliff-exceeded runs and stop both recovered and duplicate conversations.
  4. Prune merged slots, then dispatch stations in priority order: PM -> Architect -> QA (Priority-0 preemption) -> Dev -> Auto-Consolidate.

## 2. Circuit-Breaker Overrides, Cliff Budgets & Quota Routing
- Respect per-task `max_qa_rounds_override` over the global `max_task_qa_rounds` ceiling when computing effective Dev/QA budgets.
- Resolve Dev tool-call cliff budgets via `dev_tool_call_cliff_mode` (`off`, `fixed`, `risk_tiered`) using the shard's risk tier before calling `recover_stale_runs`, preventing premature termination of high-risk greenfield shards.
- When a cliff guard escalates a task, sync the blocked status cleanly and preserve worktree evidence for operator inspection or override.
- In quota routing, reject buckets whose telemetry field (`health_status`) is explicitly `None` or unhealthy, and keep candidate model chains free of retired placeholders.

## 3. Stale-Run Recovery & Warm-Rework Continuity
- Gate warm thread continuation (`_can_warm_resume`) on all six preconditions: `warm_rework_enabled` is true, conversation ID is a valid non-zero UUID, `timeout_count == 0`, prior run `status == COMPLETED` with non-error outcome, transcript has no unresolved error, and transcript line count is `<= warm_rework_max_steps`.
- On two-strike same-class rework bounces, force a fresh conversation (`keep_warm = False`) and only run `git reset --hard` when the worktree diff size is within the safe reset LOC threshold.
- If warm resume raises an error, fall back cleanly to starting a fresh conversation rather than failing the tick.

## 4. Serial Swarming, DAG Fan-In, Hooks & Transition Gates
- Enforce Priority-0 QA preemption (dispatch QA before Dev) and cap concurrent in-flight shards per issue (`max_parallel_tasks_per_issue`).
- Record `base_commit_sha` on branch creation; on `FanInConflictError`, block the task with actionable conflict paths in `last_error`.
- Never bypass `gate_qa_ready` or `validate_approved_invariants` (clean worktree, non-null `qa_entry_head_sha`, immutable HEAD during QA, matching `validated_tree_sha`).
- Keep `plugin/hooks.json` matchers, `hook_cli.py`, and `policy_gates.py` in lockstep, and keep root-sentinel resolution consistent across `domain/paths.py`, `application/` callers, and `hook_cli.py`.

## 5. Postmortem Distillation & Continuous Upkeep
- Merge active `run_history` with `run_history_archive.jsonl` (deduplicated by `run_id`) before computing accuracy or send-back telemetry.
- Reject raw URLs, watchdog/timeout strings, parking notes, and CLI usage errors (`is_disallowed_learning_text`) before normalizing or promoting rules into `learnings.md`.
- Maintain continuous upkeep during idle cycles: sweep retired runtime references across code, config, and contract tests together rather than patching one file in isolation.
