# Codebase Recon Checklists & `CONTEXT.md` Sections

Use this checklist to verify every Stage 1.5 `CONTEXT.md` artifact before Stage 2 Architecture begins:

## 1. Contract & Boundary Section
- [ ] `project_name`, `vcs_backend`, `toolchain`, `base_port`, `base_redis_port` parsed from `.factory/contract.toml`.
- [ ] `allowed_paths` and `protected_paths` listed verbatim.
- [ ] `<10s` fast inner-loop test command verified against live `tests/`.

## 2. Live Symbol, Constant Registry & Caller Fan-Out Section
- [ ] Target entrypoints, `Protocol`/`ABC` ports, typed enums, and module-level constant registries inspected in live source.
- [ ] All sibling callers of any shared helper/resolver enumerated so parameter additions propagate uniformly.
- [ ] External HTTP/RPC/subprocess callers checked for finite `timeout=` and explicit status checks.
- [ ] `from_env()` / config defaults cross-checked against schema/deploy parity files.

## 3. Monolith (`>500` LOC) & Lifecycle Section
- [ ] All candidate files `>500` LOC listed with exact line counts and surgical-edit or pre-factor guidance.
- [ ] Async event-loop boundaries and resource teardown paths (`SIGTERM`, SQLite WAL, sockets) noted.

## 4. Downstream State-Owner & Worktree Trap Section
- [ ] Mutable state owner named for every persisted artifact (ledger, cache, spec dir, wire channel).
- [ ] `.gitignore` entries that disappear inside `.worktrees/<task_id>` explicitly called out.
- [ ] Project-root sentinel rules documented so worktrees and output folders resolve identically.
- [ ] Import-order idiom (`from __future__ import annotations` first) and hermetic test constraints verified.
