---
name: bounded-context-and-domain-modeling
description: >-
  Portable architectural guidelines and deterministic gate for Domain-Driven
  Design strategic and tactical boundaries: Bounded Contexts, Context Maps,
  Anti-Corruption Layer facades, Aggregate Roots, immutable Value Objects,
  Encapsulated Collections, behavior-rich Entities over Anemic Domain Models,
  Contextual Validation, and Ubiquitous Language glossaries. Use when designing
  or refactoring domain models, partitioning contexts, enforcing aggregate
  invariants, or checking glossary terminology drift. Do not use for physical
  database schema migrations, wire-level event schemas, or generic Python
  formatting.
---

# Bounded Contexts and Domain Modeling

Domain-Driven Design scales complex software by partitioning large domains into explicit **Bounded Contexts** with clear inter-context seams, keeping domain invariants inside behavior-rich **Entities**, **Aggregate Roots**, and immutable **Value Objects**, and enforcing a rigorous **Ubiquitous Language** across humans and coding agents.

Read [references/ddd-bounded-contexts-and-modeling-guide.md](references/ddd-bounded-contexts-and-modeling-guide.md) for the nine live-grounded domain-modeling references, canonical `context_map.json` and `glossary.json` schemas, and Before/After refactors. Run [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) to enforce rules `DDD01`–`DDD06` deterministically.

## 1. Strategic Boundaries & Ubiquitous Language (`DDD01`, `DDD06`)

- **Isolate Bounded Contexts behind public facades (`DDD01`):** Reject brittle enterprise-wide canonical models for polysemic concepts (such as *"Customer"*, *"Product"*, or *"meter"*). Map contexts in `context_map.json` and route all cross-context calls strictly through declared `public_facades` (Open Host Service / Anti-Corruption Layer) or an explicit `shared_kernel`. Never import internal modules of another context.
- **Maintain per-context, version-controlled glossaries (`DDD06`):** Keep `glossary.json` under version control with human-reviewed definitions (`terms`) and explicit `banned_synonyms` mapped to canonical replacements (*Ubiquitous Language*, *Generated Glossary*). Prefer separate per-context glossaries over one monolithic enterprise glossary whenever definitions diverge, and enforce canonical naming in domain classes, methods, and typed fields via deterministic harness sensors.

## 2. Tactical Invariants & Rich Domain Behavior (`DDD02`–`DDD05`)

- **Keep Value Objects strictly immutable (`DDD02`):** Prevent Aliasing Bugs on identity-free compounds (`Money`, `Email`, `Address`, `DateRange`, `Quantity`, `Coordinates`, `*VO`, `*ValueObject`) by using `@dataclass(frozen=True)`, `NamedTuple`, or raising `__setattr__`, returning new instances on change, and prohibiting mutable containers (`list`, `dict`, `set`) in fields or class attributes.
- **Encapsulate internal collections (`DDD03`):** Never expose raw internal `list`, `dict`, or `set` attributes from `@property` or getter methods. Expose domain mutators (`add_*`, `remove_*`) and return read-only views (`tuple`, `frozenset`, `MappingProxyType`) or defensive copies (`.copy()`, `list(...)`, `[:]`).
- **Avoid Anemic Domain Models (`DDD04`):** Place business rules, calculations, and state transitions inside domain entities rather than leaving entities as field-only bags mutated directly by procedural `*Service`/`*Manager`/`*Processor` classes. Keep the Application / Service Layer thin to coordinate workflows while delegating domain rules to entities (DTOs, frozen Value Objects, events, commands, and documented `# ddd: allow-anemic -- <reason>` projections are exempt).
- **Enforce Aggregate Root consistency boundaries (`DDD05`):** Treat each Aggregate as a single transactional unit. Route all external state changes through Aggregate Root command methods—never mutate nested collections (`order.line_items.append(...)`) or import internal child entities/modules outside the Aggregate Root file.
- **Bind validation to explicit actions (*Contextual Validation*):** Replace context-free `is_valid()` checks with action-specific predicates (`is_valid_for_check_in()`, `can_fulfill()`) and evaluate independently whether incomplete drafts may still be saved.

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_domain_boundaries.py . --strict --json
python3 -B scripts/check_domain_boundaries.py . --context-map context_map.json --glossary glossary.json --diff-only --base-ref HEAD --strict --json
```

When `--context-map` or `--glossary` is omitted, the CLI auto-discovers `<path>/context_map.json` and `<path>/glossary.json` (running AST checks `DDD02`–`DDD05` cleanly when absent). Under `--diff-only`, Python AST checks (`DDD01`–`DDD06`) scope to changed files and changed line spans (tracked plus untracked) while `glossary.json` completeness checks (`DDD06`) stay active.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Domain Model & Bounded-Context Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Inspects `context_map.json`, `glossary.json`, bounded-context seams, aggregates, and value objects to recommend Anti-Corruption Layer facades, read-only collection views, and behavior-rich entity refactors. Holds zero write permissions to weaken `context_map.json`, remove banned glossary synonyms, or bypass context boundaries.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DDD01` Cross-Bounded-Context internal import bypassing `public_facades` | `W1-Contract` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| `DDD02` Mutable Value Object (unfrozen dataclass, setters, mutable containers) | `W1-Contract` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| `DDD03` Leaked mutable collection (`Encapsulated Collection` breach) | `W3-MonolithLifecycle` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| `DDD04` Anemic Domain Model (data-only entity or mutating procedural service) | `W3-MonolithLifecycle` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| `DDD05` Cross-Aggregate-Root nested collection mutation or internal entity leak | `W1-Contract` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| `DDD06` Ubiquitous Language glossary drift or incomplete glossary definitions | `W2-Parity` | [scripts/check_domain_boundaries.py](scripts/check_domain_boundaries.py) | YES |
| Action-bound Contextual Validation vs. context-free `is_valid()` checks | `W1-Contract` | Prose (Section 2) | — |
| Context Map relationship selection & per-context vs. unified glossaries | `W2-Parity` | Prose (Section 1) | — |
