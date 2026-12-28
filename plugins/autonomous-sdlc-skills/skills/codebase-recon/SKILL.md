---
name: codebase-recon
description: "Stage 1.5 Codebase Researcher: Deterministic, read-only reconnaissance verifying live symbols, caller fan-out, >500 LOC monoliths, downstream state owners, and worktree gitignore traps before architecture synthesis."
---

# Stage 1.5 Codebase Researcher (`codebase-recon`)

## Purpose
Ground architecture design and ticket slicing in verified live repository reality rather than stale docs or hallucinated codebases. Every recon pass produces a compact, evidence-backed `CONTEXT.md` capturing contracts, live symbol and constant surfaces, caller fan-out, monolith hazards, state ownership, and worktree traps.

## Non-Negotiable Recon Invariants

### 1. Live Symbol, Dependency & Constant-Registry Verification
- Never design from filenames, `.proto` stubs, or docstrings alone. Inspect live module exports, `Protocol`/`ABC` port signatures, typed enums, return-reason string conventions, module-level constant tuples/registries, and `from_env()` config loaders.
- Verify exact callers/callees via code-graph neighbor queries or AST symbol search before proposing signature or parameter changes so every sibling caller receives updated arguments in lockstep.
- Record concrete verify commands (`inner_loop`, `test`, `lint`, `build`) and security boundaries (`allowed_paths`, `protected_paths`) directly from `.factory/contract.toml`.

### 2. Monolith (`>500` LOC) Detection & Prefactor Flagging
- Measure line counts across candidate source modules during recon; explicitly flag every file exceeding `500` LOC in `CONTEXT.md` under a **Monolith Risk Map**.
- For any `>500` LOC module in scope, instruct downstream architects to either pre-factor a focused helper seam first or restrict edits to surgical touched-line hunks with diff-scoped linting (`--diff-only`).
- Flag sync I/O inside async paths, bare `except:` handlers, and unbounded network/subprocess calls missing `timeout=`.

### 3. Downstream State-Owner & Sibling Parity Audit
- Identify the single authoritative owner for every mutable store (ledger JSON/SQLite, hook policy cache, options, spec directory, Redis/PubSub wire keys) so upstream stations never prescribe intermediate state transitions owned downstream.
- Enumerate sibling directories (`platforms/`, `core-services/`, `tools/`, `packages/`) and cross-artifact parity files (env vars, schemas, deploy scripts, `IfChange`/`ThenChange` locks) that must stay synchronized.

### 4. Gitignored Worktree & Sentinel Trap Audit
- Dev and QA stations execute inside isolated git worktrees (`.worktrees/<task_id>`). Audit `.gitignore` and project-root sentinel detection so tests and tools never assume gitignored parent outputs (`.factory/`, output folders, caches, build artifacts) exist in a clean worktree.
- Verify hermetic test hygiene constraints: loopback-only binds (`127.0.0.1:0`), `clear=True` on environment patches, zero `time.sleep` polling loops, valid `from __future__` import ordering, and explicit `UV_CACHE_DIR=/tmp/uv-cache` when invoking `uv`.

## Recon Workflow
1. **Contract & Idiom Scan:** Parse `.factory/contract.toml`, root build/governance markers (`pyproject.toml`, `package.json`, `BUILD.bazel`, `AGENTS.md`), and `.gitignore`.
2. **Module & Monolith Inventory:** Enumerate `src/`, `tests/`, `skills/`, and sibling service trees; tag every module `>500` LOC.
3. **Live Symbol, Caller Fan-Out & State-Owner Trace:** Inspect live entrypoints, constant registries, port interfaces, all sibling call sites, wire signals, and mutable state owners for the target scope.
4. **Emit `CONTEXT.md`:** Write the structured context summary using [references/recon-checklists.md](references/recon-checklists.md) and hand off to Stage 2 Architecture.
