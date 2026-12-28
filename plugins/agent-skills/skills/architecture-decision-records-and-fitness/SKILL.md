---
name: architecture-decision-records-and-fitness
description: >-
  Portable architectural guidelines and deterministic gate for immutable
  Architecture Decision Records (ADRs), evolutionary architecture fitness
  functions, Default/Trial/Retire technology radar governance, Technical Debt
  Quadrant trade-offs, and Dependency Inversion Principle (DIP) boundaries. Use
  when authoring or reviewing ADRs, superseding accepted decisions, enforcing
  tech-radar retirements, backing fitness claims, or isolating high-level
  domain modules from concrete adapters. Do not use for database DDL migrations,
  frontend CSS design tokens, or runtime container deployment pipelines.
---

# Architecture Decision Records & Evolutionary Fitness

Guide architectural evolution with concise, immutable Architecture Decision Records, automated fitness functions, explicit technology-choice caps, and clean dependency inversion. Keep every significant decision traceable in version control, block silent rewrites of accepted decisions, enforce `Default / Trial / Retire` radar boundaries, verify that fitness claims are backed by real checks, and point high-level domain dependencies inward toward abstract ports.

Read [references/adr-evolutionary-fitness-and-dip-guide.md](references/adr-evolutionary-fitness-and-dip-guide.md) for the six primary Martin Fowler references, canonical ADR template, `tech_radar.json` and `adr_policy.json` schemas, and Before/After refactors. Run [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) to enforce rules `ADR01`–`ADR06` deterministically.

## 1. Immutable ADRs & Decision Lineage (`ADR01`, `ADR02`, `ADR03`)

- **Structure concise, numbered Markdown records (`ADR01`):** Store one decision per file in `docs/adr/` using a positive 4-digit monotonic prefix (`NNNN-kebab-title.md`, rejecting `0000` and duplicates), inverted-pyramid writing, a valid Status (`Proposed`, `Accepted`, `Deprecated`, or `Superseded by ADR-NNNN`), and non-empty `## Context`, `## Decision`, and `## Consequences` sections (*Architecture Decision Record*).
- **Maintain bidirectional superseding chains (`ADR02`):** Whenever a decision is replaced, mark the older record `Superseded by ADR-NNNN` and declare a reciprocal `Supersedes: ADR-MMMM` link on the replacement record; reject missing, one-way, or self-referencing links.
- **Never silently rewrite or delete Accepted ADRs (`ADR03`):** Once an ADR reaches `Accepted`, its `## Decision` body is immutable history. Under `--diff-only`, only a pure Status transition (`Accepted` -> `Superseded by ADR-NNNN` or `Deprecated`) with an untouched `## Decision` body passes; silent edits or deletions fail closed.

## 2. Evolutionary Fitness, Tech Radar & Technical Debt (`ADR04`, `ADR05`)

- **Cap active technology choices with `Default / Trial / Retire` (`ADR04`):** Limit each technology class to one sensible default, one bounded trial, and one retiring legacy option (*Default Trial Retire*). Block any `retire` package or module from re-entering `requirements*.txt`, `pyproject.toml`, or non-test Python imports (PEP 503 normalized).
- **Back every fitness claim with executable verification (`ADR05`):** Evolutionary architecture relies on automated feedback loops (*Foreword to Building Evolutionary Architectures*). Any `Accepted` ADR claiming a `fitness_check:` or `## Fitness Function` must reference an existing, non-empty regular file strictly inside the repository—never a placeholder (`TBD`/`TODO`/`none`), empty stub, directory, or escaping path.
- **Classify deliberate vs. reckless trade-offs:** Use the *Technical Debt Quadrant* (`Prudent` vs. `Reckless` x `Deliberate` vs. `Inadvertent`) inside `## Context` and `## Consequences` to record prudent-deliberate compromises, confidence levels, and reevaluation triggers while preventing reckless mess.

## 3. Dependency Inversion & Composition Roots (`ADR06`)

- **Invert dependencies toward domain abstractions (`ADR06`):** High-level modules (`domain/`, `core/`, `use_cases/`, `application/`, or `high_level_paths` in `adr_policy.json`) must depend on abstract `Protocol`/port interfaces (`ports/`, `interfaces/`, `protocols/`), never directly on concrete adapters, persistence drivers, or transport libraries (*DIP in the Wild*).
- **Wire concrete collaborators at explicit composition roots:** Favor function-first partial application and discrete, transport-free modules with minimal incidental coupling (*Dependency Composition*), confining concrete adapter assembly to dedicated composition roots (`wiring/`, `bootstrap/`, `composition/`, `factory.py`, `main.py`, `di.py`). Apply YAGNI pragmatically rather than introducing speculative abstractions.

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_adr_fitness.py . --strict --json
python3 -B scripts/check_adr_fitness.py . --adr-dir docs/adr --radar tech_radar.json --policy adr_policy.json --strict --json
python3 -B scripts/check_adr_fitness.py . --diff-only --base-ref HEAD --strict --json
```

When flags are omitted, the CLI auto-discovers `docs/adr` (or `docs/adrs`/`adr`/`adrs`), `tech_radar.json`, and `adr_policy.json` (fallback `fitness_policy.json`). Under `--diff-only`, `ADR01`/`ADR02`/`ADR05` stay ADR-directory-wide, `ADR03` checks git immutability against `--base-ref` (skipped cleanly under `--changed-files`), and `ADR04`/`ADR06` scope to changed files and spans.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *ADR & Evolutionary Fitness Auditor* in an autonomous multi-station agentic developer loop.
- **Scope:** Audits ADR numbering, immutability, reciprocal supersedes links, Tech Radar compliance, fitness-function backing, and DIP boundaries to recommend clean superseding ADRs and port-based refactors. Holds zero permissions to rewrite Accepted ADRs, downgrade retired technologies, or weaken `adr_policy.json`.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `ADR01` Malformed ADR filename, `0000`/duplicate ID, invalid status, or empty core sections | `W1-Contract` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| `ADR02` Broken, self-referencing, or one-way `Superseded by` / `Supersedes` link | `W2-Parity` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| `ADR03` Immutable `Accepted` ADR deleted or `## Decision` modified in git diff | `W2-Parity` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| `ADR04` Retired `tech_radar.json` technology reintroduced in deps or Python imports | `W2-Parity` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| `ADR05` Unbacked `Accepted` ADR `fitness_check` / `## Fitness Function` path or placeholder | `W5-AgentHarness` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| `ADR06` High-level domain module directly importing concrete implementation (DIP breach) | `W3-MonolithLifecycle` | [scripts/check_adr_fitness.py](scripts/check_adr_fitness.py) | YES |
| Technical Debt Quadrant framing, Advice Process, and YAGNI abstraction trade-offs | `W3-MonolithLifecycle` | Prose (Sections 2–3) | — |
