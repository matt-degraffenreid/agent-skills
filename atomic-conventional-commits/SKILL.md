---
name: atomic-conventional-commits
description: >-
  Portable guidelines and read-only mechanical gate for decomposing changes into
  single-purpose atomic commits and formatting messages under Conventional
  Commits v1.0.0 (types, scopes, SemVer, breaking changes, footers, reverts, and
  public-repo sanitization). Use when planning commit boundaries, splitting mixed
  working-tree diffs, refining commit history before review, drafting or linting
  commit messages, or auditing commit atomicity. Do not use for branch/release
  orchestration, pushing changes, or reviewing code correctness itself.
---

# Atomic & Conventional Commits

Pair **Atomic Commits** discipline with **Conventional Commits v1.0.0** and a deterministic `<1s` pre-commit check so history stays reviewable, bisectable, cleanly revertable, and free of mixed-artifact or public-leak defects.

Read [references/examples.md](references/examples.md) for Before/After splitting patterns, and run [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) before finalizing commits.

## 1. Atomic Commit Invariants (The "Rule of One")

1. **Single Logical Purpose:** Encapsulate the smallest complete change for one concern—keep tightly coupled files (component template/styles/logic/tests, or DB migration + entity model) together so every commit builds and passes tests.
2. **One-Sentence / No-"And" Test:** If summarizing the commit requires `"and"` or unrelated clauses (`AT04`), split it into separate commits.
3. **Separate Formatting & Refactors from Behavior:** Isolate whitespace/formatting passes (`style:`) and behavior-preserving refactors (`refactor:`) from `fix:`/`feat:` commits (`AT05`). Formatting diffs touch many lines and mask behavioral bugs.
4. **Isolate Generated Bundles & Lockfiles (`AT01`):** Never mix hand-authored source edits with compiled UI bundles (`src/<pkg>/ui/` outside `frontend/src/`), `dist/`/`build/` outputs, codegen files (`*.generated.*`, `*_pb2.py`, `*.pb.go`), or lockfiles (`package-lock.json`, `uv.lock`, `pnpm-lock.yaml`). Commit source first, then generated rebuilds as a dedicated `chore:`/`build:` commit.
5. **Isolate Independent Services (`AT02`):** Keep changes to separate deployable apps or services (`apps/<name>`, `core-services/<name>`, `platforms/<name>`) in separate commits unless updating shared root build/CI configuration.
6. **Clean Rollback:** Reverting any single commit must undo exactly one concern without collateral edits or broken intermediate builds.

## 2. Conventional Commits v1.0.0 & Public-Repo Hygiene

```text
<type>[optional (<scope>)][optional !]: <description>

[optional body]

[optional footer(s)]
```

| Type | Intent | SemVer |
|---|---|---|
| `feat` | **Required** for a new feature (never pure docs/tests/CI/refactors) | `MINOR` |
| `fix` | **Required** for patching a bug | `PATCH` |
| `refactor` / `perf` | Behavior-preserving restructuring or performance optimization | None (unless `!`) |
| `style` / `docs` / `test` | Formatting-only, documentation-only, or test-only changes | None |
| `build` / `ci` / `chore` | Build/deps, compiled bundles, CI config, or housekeeping | None (unless `!`) |
| `revert` | Reverts an earlier commit (`revert: <header>` + `Refs: <sha>`) | Reverses target |

- **Header Precision (`CC01`, `CC02`, `CC04`, `AT07`):** `<description>` MUST follow `: ` (colon + single space), stay `<= 72` characters, use imperative present tense (`add`, `fix`, `update` — not `adds`/`fixes`), and omit trailing periods. Match `<type>` to the actual diff (`docs:` for Markdown-only, `test:` for test-only, `ci:` for CI-only). Name a durable subsystem in `(<scope>)` — never ephemeral ticket/story IDs or raw filenames.
- **Bodies, Footers & Breaking Changes (`CC03`):** Separate body and footers with blank lines. Replace whitespace with `-` in footer tokens (`Reviewed-by:`, `Refs:`), except `BREAKING CHANGE:`. Signal `MAJOR` breaking changes via `!` before `:` and/or uppercase `BREAKING CHANGE: <desc>` (synonym `BREAKING-CHANGE:`).
- **Public-Repo Sanitization (`AT03`):** On public/external repositories, strip internal tracker IDs, internal review/CL IDs, internal shortlinks, corporate hostnames, and corporate emails from commit messages.
- **No Ransom-Note Subjects (`AT06`):** Squash `wip`, `checkpoint`, `oops`, `misc`, or `fixup!` checkpoints before sharing.

## 3. Decomposition & Verification Workflow

1. **Pre-Slice & Stage by Intent:** Inspect working-tree diffs, stage per-hunk or per-concern, and verify intermediate syntax/tests stay green at each revision.
2. **Run Read-Only Mechanical Gate (`W5-AgentHarness`):** Verify staged changes + message (or commit range) before final handoff:
   ```bash
   python3 -B scripts/check_atomic_commit.py --staged --message "<subject>" --strict [--public-repo]
   python3 -B scripts/check_atomic_commit.py --range <base>..HEAD --strict [--public-repo]
   ```

## 4. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `CC01` Header grammar & standard types | `W1-Contract` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `CC02` Type-vs-diff alignment (`docs`/`test`/`ci`) | `W1-Contract` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `CC03` Uppercase breaking footer & hyphenated tokens | `W1-Contract` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `CC04` Subject `<=72` chars, imperative, no `.` | `W1-Contract` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT01` Separate source vs. generated/bundle/lockfiles | `W2-Parity` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT02` Separate independent app/service roots | `W2-Parity` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT03` Public-repo message leak guard | `W2-Parity` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT04` Mega-commit ceiling & no-`"and"` compound check | `W3-MonolithLifecycle` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT05` Formatting-vs-logic whitespace ratio guard | `W3-MonolithLifecycle` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT06` Ban WIP/checkpoint/ransom-note subjects | `W4-SpecPolyglot` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| `AT07` Ban ephemeral story/sprint & filename scopes | `W4-SpecPolyglot` | [scripts/check_atomic_commit.py](scripts/check_atomic_commit.py) | YES |
| Semantic cohesion & breaking API impact | `W1-Contract` / `W3` | Prose (Section 1–2) | — |
