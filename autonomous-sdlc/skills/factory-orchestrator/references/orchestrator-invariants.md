# Orchestrator Invariants & Cross-File Parity Checklist

Reference companion for `factory-orchestrator`.

## 1. Transition & Slot Protection Invariants
- Active worktree statuses (`DEV_IN_PROGRESS`, `QA_IN_PROGRESS`) own allocated slots; never evict or share their slots until merged or recovered.
- `validate_approved_invariants` must reject approval when:
  - worktree has dirty/untracked files,
  - `qa_entry_head_sha` is missing,
  - `HEAD` commit moved during read-only QA review, or
  - `validated_tree_sha` does not match `HEAD` tree SHA.
- `override_blocked_task` extends `max_qa_rounds_override` cleanly and routes the card back to Dev without bypassing subsequent `QA_READY` or approval gates.

## 2. Mandatory Cross-File Parity Sweeps
Whenever changing an orchestrator option, sentinel, hook, or policy:
1. **Config & Options:** Update `config/schema.py`, `config/loader.py`, `domain/options.py`, and `config.toml` together.
2. **Ports & Fakes:** Update any port protocol in `ports/*.py` alongside every concrete adapter and `tests/fakes/*.py`.
3. **Root Sentinel:** Keep project-root sentinel resolution (`output_folder` / explicit root) consistent across `domain/paths.py`, `application/intake.py`, `application/postmortem.py`, `application/dashboard_service.py`, and `adapters/inbound/hook_cli.py`.
4. **Hooks & Policy Gates:** Keep `plugin/hooks.json` `PreToolUse`/`PostToolUse` matchers (including `mcp_.*`) in sync with `policy_gates.py` and `hook_cli.py`; verify with `tests/contract/`.
5. **Quota Routing:** Audit both bucket health checks (explicit `None` telemetry rejection) and candidate model chains together so retired pools never remain in fallback order.
6. **Retired-Runtime Cleanup:** When removing legacy paths or policies, sweep `config.toml`, `application/intake.py`, `domain/policy_gates.py`, `domain/analyzers/dev_hygiene.py`, and `domain/prompts/practices_catalog.py` together and verify contract tests.

## 3. Postmortem & Learnings Noise-Filter Checklist
- Strip task-specific line numbers and task slugs when normalizing recurring defect signatures.
- Filter out operational recovery messages (timeout recoveries, parked runs, CLI usage/help output, raw URLs, pytest progress dots) so only actionable code/contract defect patterns reach `learnings.md`.
- Preserve existing human/agent deep-dive notes (`Section 5`) when regenerating postmortem markdown.
- Distinguish synthetic test-fixture patterns from real secrets/PII so pre-QA outbound guards never create false-positive bounce loops on redaction unit tests.
