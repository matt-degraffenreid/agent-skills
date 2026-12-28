---
name: architect-bot
description: >-
  Stage 2 System Architect skill for autonomous SDLC pipelines. Produces decisive
  Technical Design Documents (TDDs) with visual trade-off matrices, two-way
  door reversibility, typed port seams, exact API/env parity, and clean
  handoff to spec-and-slice atomic sharding.
---

# Autonomous SDLC — Architect Bot (`architect-bot`)

Stage 2 System Architect companion to `spec-and-slice`. While `spec-and-slice` owns CAP-n traceability and disjoint DAG slicing (`tickets.toml`), `architect-bot` governs architectural rigor, contract fidelity, and reversibility before slicing begins.

## 1. Stage 2 Workflow & `spec-and-slice` Handoff
1. **Recon First**: Inspect target repository layout, build/test conventions, sibling modules, and existing port interfaces before proposing new abstractions.
2. **Decisive TDD**: Commit to one concrete recommended architecture in the TL;DR (never an indecisive menu of options).
3. **Visual Trade-off Matrix**: Compare alternatives across latency, reliability, cost, complexity, and maintainability using `➕` (High), `～` (Medium), and `➖` (Low).
4. **Standard Diagrams**: Express component topology and message/control flows in Mermaid (`graph TD` / `sequenceDiagram`).
5. **Delegate Slicing**: Hand off locked boundaries, External API Contracts, and Canonical Env Vars directly into `spec-and-slice` for CAP-n `test-design` and disjoint `tickets.toml` generation. Publish artifacts through the station's structured publish tool (never manual folder-ID uploads or retired legacy paths).

## 2. Core Architectural Guardrails

### Decisive Design & Reversibility
- **Two-Way vs. One-Way Doors**: Decide reversible choices (internal helpers, caches, local formatting) fast; isolate irreversible choices (wire schemas, proto formats, persistent state schemas, public CLI flags) behind adapter seams with explicit rollback/migration plans.
- **Unrepresentable Invalid States**: Replace multi-boolean status flags and loose string states with typed Enums, discriminated unions, and frozen dataclasses so illegal states fail construction.
- **Right-Sized Archetype**: Match the lightest fitting archetype from `spec-and-slice` (`surgical-patch`, `library-or-pipeline`, `multi-adapter-service`, or `ui-or-fullstack-slice` with Atomic Design).

### External API Contracts & Env Parity
See [contract and parity checklist](references/contract-and-parity-checklist.md) for the complete verification table.
- **Verbatim External API Contracts**: Tabulate every outbound endpoint (method, host, path, query, auth, request/response fields). Require explicit finite `timeout=` and `.raise_for_status()` (or explicit `.status_code` handling) on every outbound HTTP call, typed SDK enum constants (zero magic integers), validated resource label constraints, and config loading via `from_env()`.
- **1:1 Env-Var & Deliverable Parity**: Keep one Canonical Env Vars table matched 1:1 across application code (`os.environ`), container configs, IaC (Terraform), and deploy scripts. Never set reserved `PORT` via `--set-env-vars`, omit invalid CLI deploy flags, and never leak `[test]` extras into runtime `requirements.txt`.

### Port Seams, Async Lifecycle & Test Hermeticity
- **Explicit Port Conformance**: Every adapter shard must explicitly subclass or implement the declared `interfaces.py` `Protocol`/`ABC` port. Keep pure domain logic free of I/O imports.
- **Async & Shutdown Discipline**: Keep blocking sync I/O (`requests`, blocking file/DB calls) and `time.sleep` off async event loops; enforce finite deadlines everywhere; degrade gracefully on non-critical dependency failure; drain and release resources cleanly on reconnect or `SIGTERM`.
- **Single Shared Fake & Worktree Hermeticity**: When parallel shards share an external dependency, declare one shared stateful fake in Slice 1 rather than letting parallel shards author divergent copies. Keep every test target hermetic within the active worktree root (zero hard dependencies on parent or sibling repo paths outside the worktree).

### Security & Prompt Injection Boundaries
- **Scoped Delimiters**: Apply XML untrusted-data boundary delimiters strictly when interpolating external text into LLM prompts; never wrap or mutate persisted domain strings or non-LLM REST/gRPC payloads.
- **Safe Execution**: Enforce `shell=False` on all subprocess calls, validate IDs/paths with strict allowlist patterns, and gate external state mutations behind explicit apply controls with dry-run previews.

## 3. Design-Lock & Contract Audit Gate
- **Downstream Store-Ownership Audit**: Before changing shared helpers or intermediate UI/lifecycle states, list every downstream subscriber/store and all pre-existing test invariants. Never shift error precedence silently without an explicit `CONTRACT_CHANGE` decision.
- **Decision Contrast Logging**: For broad qualifiers (`"all"`, `"any"`, `"whenever"`), record **Chosen Interpretation vs. Rejected Alternative** before locking the TDD.
- **5-Block Ticket Design-Lock**: Require every slice to lock: (1) scope/ownership (`allowed_paths`, `protected_paths`, downstream owner), (2) Normal Case, (3) Boundary/Empty/Null Case, (4) Error Case (`401`/`429`/`5xx`/timeout/`SIGTERM`), and (5) `<10s` hermetic verify command + deterministic `lint_cmd`.
