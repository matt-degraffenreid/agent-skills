---
name: spec-and-slice
description: >-
  Model-agnostic, tool-agnostic specification, architecture, test-design, and
  atomic ticket-slicing rubric: ambiguity triage, capability traceability
  (CAP-n), scale-adaptive archetypes, wire/env parity, and disjoint DAG slices.
---

# Spec, Architecture & Atomic Slicing (`spec-and-slice`)

Turn ambiguous product requests into verifiable specifications, minimal architectures, risk-tiered test plans, and conflict-free execution slices.

## 1. Mode Selection

| Artifact Stage | Focus | Primary Outputs |
| :--- | :--- | :--- |
| **Intake** | Isolate underspecified scope & environment gaps without inventing defaults | 3-5 numbered clarifying questions (`<=120` words) + draft spec kernel |
| **PRD Synthesis** | Freeze functional/NFR scope + numbered capabilities (`CAP-1`, `CAP-2`, ...) | 9-section PRD with explicit CAP-n IDs & acceptance criteria |
| **Architecture & Slicing** | Inspect live code, pick minimal archetype, lock boundaries, emit disjoint DAG | `architecture.md`, `test-design.md`, and atomic `tickets.toml` |

## 2. Spec & PRD Discipline
1. **Unambiguous Decisions First:** Separate confirmed facts, open questions, and explicit assumptions. Never fabricate SLAs, target environments (`prod` vs `dev`), or undocumented defaults.
2. **Traceable Capabilities (`CAP-n`):** Every user-facing requirement, API contract, security invariant, and operational probe gets a sequential `CAP-n` identifier that flows identically into tests and slices.
3. **Failure Mode & State-Transition Pre-Mortem:** Capture empty/null/malformed inputs, auth failures, partial retries, timeout bounds, teardown/SIGTERM behavior, and backward-compatibility constraints up front. For `medium` or `high` risk stateful components (reducers, orchestrators, streams, auth caches), include an explicit **State-Transition & Boundary Matrix** `(state, event/fault, next_state, invariant)` covering concurrent in-flight updates, late-arriving events, stream EOF/drain, timestamp ordering, and log/PII redaction formats (including single-quoted dicts).

## 3. Architecture & Reconnaissance Invariants
1. **Live-Code First & Exhaustive Caller Sweep:** Inspect sibling modules, existing helper signatures, shared IaC variables, CLI scripts, dependency manifests, and deploy conventions before defining interfaces. Follow native repository idioms, preserve backward compatibility on shared variables/contracts, and enumerate every caller across `src/`, `bin/`, loaders, and test fixtures whenever adding parameters, flipping defaults, or retiring legacy fallbacks.
2. **Scale-Adaptive Archetypes:** Choose the lightest fitting archetype documented in [references/slicing-and-architecture.md](references/slicing-and-architecture.md) (`surgical-patch`, `library-or-pipeline`, `multi-adapter-service`, or `ui-or-fullstack-slice`).
3. **Domain Purity & Typed Port Conformance:** Keep pure domain logic free of network, storage, subprocess, or framework imports. Cross boundaries only through typed models and explicit `Protocol`/`ABC` port interfaces (no untyped `dict` bags); every concrete adapter must explicitly conform to its declared port.
4. **Exact Wire, Proto Cardinality & Env Parity:** Specify exact HTTP/RPC methods, URL paths, query parameters, auth mechanisms (`OAuth`/`ADC`/headers), finite request timeouts, `raise_for_status()` error handling, typed SDK enum constants (no magic integers), exact proto/JSON field names **and cardinalities** (`repeated`/nested messages vs scalar maps — never flatten repeated fields into scalar-only containers), and a single Canonical Env Vars table shared 1:1 across code, containers, IaC, and docs.
5. **Security & Prompt Boundaries:** Put untrusted-data boundary delimiters strictly around LLM prompt interpolations — never wrap REST, gRPC, or database domain strings. Specify non-root containers, least-privilege IAM, and secret-free logging (and synthetic non-PII test markers in unit tests).

## 4. Test Design & Atomic Slicing (`tickets.toml`)
1. **Risk-Tiered Non-Circular Test Design:** Map every `CAP-n` and every new branch/sentinel path to unit, integration/loopback, contract, or security/edge checks and tag each slice `risk = "low" | "medium" | "high"`. Never rely on pre-existing passing tests alone to validate a new branch; size `high`-risk greenfield or stateful slices narrowly enough to fit within a single bounded implementation session.
2. **Disjoint DAG Ownership:** Split work into 1–7 atomic `[[entry]]` slices with `id`, `type = "story"`, `title`, `description`, `covers = ["CAP-..."]`, `risk`, `after = [...]`, non-empty disjoint `allowed_paths`, `protected_paths`, stack-native `test_cmd`, optional `lint_cmd`, and `api_contracts`.
3. **Zero Parallel Conflicts & Shared Slice-1 Scaffolding:** Never allow two concurrent (`after`-independent) code slices to touch the same file. Use the Entry 1 -> middle disjoint slices -> final fan-in E2E pattern whenever `>= 2` slices share data models, test fakes, cross-adapter helpers (such as auth or retry-after parsers), or manifests.
4. **Independent Self-Critique:** Before finalizing any PRD, architecture, or slice plan, challenge edge cases, proto cardinalities, caller/CLI parity, brownfield variable compatibility, path overlaps, and env drift against the raw request.
