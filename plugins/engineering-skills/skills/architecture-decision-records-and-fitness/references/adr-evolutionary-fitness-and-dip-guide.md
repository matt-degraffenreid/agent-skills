# Architecture Decision Records, Evolutionary Fitness & DIP Reference

Detailed architectural playbook, canonical ADR template, `tech_radar.json` and `adr_policy.json` schemas, concrete Before/After examples for rules `ADR01`–`ADR06`, deterministic CLI contract, and read-only sub-agent specification for the `architecture-decision-records-and-fitness` skill.

## 1. Primary Source Grounding

Every principle and deterministic check in this skill is grounded in six live-verified primary Martin Fowler architecture references:

- **Architecture Decision Record** — Martin Fowler (24 March 2026): `https://martinfowler.com/bliki/ArchitectureDecisionRecord.html`
- **Foreword to Building Evolutionary Architectures** — Martin Fowler (05 October 2017): `https://martinfowler.com/articles/evo-arch-forward.html`
- **Default Trial Retire** — Evan Bottcher (10 November 2021): `https://martinfowler.com/bliki/DefaultTrialRetire.html`
- **Technical Debt Quadrant** — Martin Fowler (14 October 2009; reposted 19 November 2014): `https://martinfowler.com/bliki/TechnicalDebtQuadrant.html`
- **Dependency Composition** — Daniel Somerfield (23 May 2023; revised 03 July 2023): `https://martinfowler.com/articles/dependency-composition.html`
- **DIP in the Wild** — Brett L. Schuchert (21 May 2013): `https://martinfowler.com/articles/dipInTheWild.html`

## 2. Core Architectural Playbook

### 2.1 Immutable Architecture Decision Records (*Architecture Decision Record*)
Building on Michael Nygard's 2011 lightweight ADR format and Philippe Kruchten's decision logs, Martin Fowler frames an Architecture Decision Record as a concise—typically single-page—document capturing one consequential decision, its forces/context, considered alternatives with pros and cons, confidence level, reevaluation triggers, and ramifications:

- **Store alongside source code in lightweight Markdown (`ADR01`):** Place ADRs in a dedicated directory such as `docs/adr/` (or `doc/adr/`), one file per decision, named with a positive monotonic 4-digit sequence prefix and concise kebab-case title (for example, `0001-use-protocol-ports.md`). Use an *inverted pyramid* structure—surface status and core decision early, push supporting detail later, and link to external material rather than bloating the record.
- **Explicit lifecycle statuses and strict immutability (`ADR01`, `ADR02`, `ADR03`):** Move records through `Proposed` (under discussion / Advice Process alignment) to `Accepted` (active), and finally `Superseded` (replaced by a newer record) or `Deprecated`. Once an ADR is `Accepted`, **never reopen, silently rewrite its `## Decision`, or delete it**; instead create a new numbered ADR and maintain a bidirectional link (`Superseded by ADR-NNNN` on the old ADR, `Supersedes: ADR-MMMM` on the replacement).
- **Advice Process alignment:** Writing an ADR surfaces conflicting views early and clarifies group thinking; summarize gathered advice inside the record while keeping lengthy discussions linked externally.

### 2.2 Evolutionary Architecture & Fitness Functions (*Foreword to Building Evolutionary Architectures*)
In his foreword to *Building Evolutionary Architectures* by Neal Ford, Rebecca Parsons, and Pat Kua, Fowler contrasts rigid pre-planned waterfall architecture against evolutionary architecture—a continuous discipline tightly coupled with programming and Continuous Delivery:

- **Small changes backed by feedback loops (`ADR05`):** Evolutionary architecture succeeds through incremental adjustments guided by **fitness functions**—automated checks that continuously monitor architectural properties (coupling boundaries, dependency rules, latency budgets, schema compatibility) as the codebase evolves.
- **No unbacked fitness claims (`ADR05`):** Whenever an `Accepted` ADR asserts that an architectural invariant is protected by a fitness function, that claim must point to a real, non-empty executable script or test inside the repository—never a broken link, empty stub, external escape, or `TBD` placeholder.
- **Long-lived data and Conway's Law:** Architectural fitness must protect long-lived data structures and align module boundaries with team communication structures rather than leaving architectural integrity to chance.

### 2.3 Capping Technology Sprawl (*Default Trial Retire*)
Evan Bottcher recommends capping each team's active choices for any technology class to **three**:

1. **Default:** The current sensible standard choice.
2. **Trial:** One active experiment being evaluated in bounded scope.
3. **Retire:** One legacy technology being actively migrated off.

Before adopting a fourth option in a class—analogous to capping Innovation Tokens—teams must either finish retiring the legacy technology or shut down the unsuccessful trial. Organizations scale this discipline through an internal Technology Radar (modeled on the Thoughtworks Technology Radar) stating clearly which tools to adopt, trial, or keep clear of. Rule `ADR04` enforces the `retire` boundary automatically across `requirements*.txt`, `pyproject.toml` (`[project].dependencies`, `[project.optional-dependencies]`, `[build-system].requires`, and PEP 735 `[dependency-groups]`), and non-test Python imports using PEP 503 package normalization.

### 2.4 Deliberate Trade-Offs vs. Reckless Mess (*Technical Debt Quadrant*)
Fowler separates technical debt along two axes—**Prudent vs. Reckless** and **Deliberate vs. Inadvertent**—creating four quadrants:

- **Reckless-Deliberate:** Skipping design because a team assumes clean design slows them down, misjudging the Design Payoff Line.
- **Reckless-Inadvertent:** Accumulating messy structure through ignorance of sound design practices.
- **Prudent-Deliberate:** Consciously shipping a tactical compromise to hit a time-sensitive milestone while explicitly accounting for interest payments versus principal payoff. Record prudent-deliberate debt in an ADR with explicit consequences and reevaluation triggers.
- **Prudent-Inadvertent:** Inevitable learning that emerges only after building and operating a clean system ("now we know how we should have designed it"). Expecting this quadrant is all the more reason not to pile reckless debt or retired dependencies on top of it.

### 2.5 Inverting Dependencies & Composing Modules (*DIP in the Wild*, *Dependency Composition*)
Brett L. Schuchert (*DIP in the Wild*) traces the Dependency Inversion Principle (originally articulated by Robert C. Martin as a first-class synthesis of the Open-Closed Principle and Liskov Substitution Principle): high-level policy should depend on domain-relevant abstractions rather than volatile low-level details such as SQL queries, storage engines, or transport frameworks. He distinguishes three complementary ideas:

- **Dependency Inversion Principle (DIP):** Direction of source-code dependencies—pointing inward toward domain-level abstractions (`ADR06`).
- **Dependency Injection (DI):** Mechanism by which a collaborator is supplied to a caller (constructor, method argument, or partial application).
- **Inversion of Control (IoC):** Framework or runtime calling application hooks rather than application code driving control flow.

Daniel Somerfield (*Dependency Composition*) emphasizes that *dependency injection is a means, not an end*: the goal is discrete modules with minimal **incidental coupling**, business logic isolated from HTTP/GraphQL transport, and fast transport-free unit tests. Favor narrow domain ports (Python `Protocol` interfaces or function signatures) over heavy DI containers, assemble concrete adapters exclusively in explicit **composition roots** (`wiring/`, `bootstrap/`, `composition/`, `factory.py`, `main.py`, `di.py`), and apply YAGNI pragmatically—avoid speculative "Platonic Idealism" abstractions where concrete stability is guaranteed.

## 3. Canonical ADR Template & Policy Schemas

### 3.1 Canonical ADR Markdown Template (`docs/adr/NNNN-short-title.md`)

```markdown
# 0002. Isolate Persistence Behind Domain Repository Ports

Status: Accepted
Supersedes: [ADR-0001](0001-direct-sql-in-domain.md)
fitness_check: `scripts/check_dip_boundary.py`

## Context
Direct database imports inside `src/domain/` coupled business rules to SQL
driver upgrades and forced integration-database setup for unit tests.
Alternatives considered: (1) shared ORM base models (high coupling),
(2) narrow `typing.Protocol` ports wired in `src/wiring/` (chosen).

## Decision
High-level modules under `src/domain/` and `src/use_cases/` depend strictly on
abstract `Protocol` interfaces under `src/ports/`. Concrete database adapters
live under `src/adapters/` and are bound exclusively in `src/wiring/`.

## Consequences
- Positive: Domain unit tests run purely in memory without database setup.
- Trade-off: Adds thin port definitions; reevaluate if adapter count stays at 1
  for over two quarters. Confidence: High.

## Fitness Function
Enforced continuously via [DIP boundary gate](../../scripts/check_dip_boundary.py).
```

The CLI also parses MADR bold/italic/bullet metadata (`**Status:** Accepted`, `- **Status:** Superseded by ADR-0003`, `__Status:__ Proposed`, `**Supersedes:** ADR-0001`, `**Fitness Check:** scripts/check.py`), `## Status` sections, YAML frontmatter, and 2-column Markdown metadata tables (`| **Status** | Accepted |`).

### 3.2 Canonical Tech Radar Schema (`tech_radar.json`)

The CLI auto-discovers `<path>/tech_radar.json` (or accepts `--radar PATH`) and supports both ring-keyed lists and structured `technologies` entries (including both in the same file):

```json
{
  "default": ["httpx", "pydantic"],
  "trial": ["duckdb"],
  "retire": ["legacy-orm"],
  "technologies": [
    {
      "name": "PyYAML",
      "ring": "retire",
      "packages": ["PyYAML"],
      "imports": ["yaml"]
    },
    {
      "name": "HTTPX",
      "ring": "default",
      "packages": ["httpx"],
      "imports": ["httpx"]
    }
  ]
}
```

**Field Constraints (Fail-Closed Exit `2` on Violation):**
- Top-level JSON must be an object containing at least one of `default`, `trial`, `retire`, or `technologies`.
- Ring keys (`default`, `trial`, `retire`) must be arrays of non-empty strings or `{name, packages?, imports?}` objects.
- `technologies` entries must be objects with non-empty string `name`, `ring` strictly in `{"default", "trial", "retire"}`, and optional string arrays `packages` and `imports`.
- Non-UTF-8 files or non-RFC-8259 constants (`NaN`, `Infinity`) fail closed with exit `2`.

### 3.3 Canonical DIP Policy Schema (`adr_policy.json` / `fitness_policy.json`)

The CLI auto-discovers `<path>/adr_policy.json` (fallback `<path>/fitness_policy.json`, or `--policy PATH`). When omitted, default DIP rules apply (`high_level_paths`: `domain/`, `core/`, `use_cases/`, `application/`; `forbidden_concrete_imports`: `adapters`, `infra`, `infrastructure`, `persistence`, `db`; `allowed_ports`: `ports`, `interfaces`, `protocols`).

```json
{
  "composition_roots": ["src/wiring/", "src/bootstrap/"],
  "dip_rules": [
    {
      "high_level_paths": ["src/domain/", "src/use_cases/"],
      "forbidden_concrete_imports": ["adapters", "infra.sql", "psycopg2"],
      "allowed_ports": ["ports", "protocols", "interfaces"]
    }
  ]
}
```

## 4. Concrete Before/After Examples (`ADR01`–`ADR06`)

### 4.1 Valid Numbering, Status & Required Sections (`ADR01`)

**Before (Fails `ADR01` — Non-Positive `0000`, Invalid Status `Draft`, Empty `## Decision`):**
```markdown
<!-- docs/adr/0000-bad-adr.md -->
# 0000. Cache Strategy
Status: Draft

## Context
Latency spikes on catalog reads.

## Decision

## Consequences
Extra memory footprint.
```

**After (Passes `ADR01` — Positive Monotonic `0001-`, Valid Status, Populated Core Sections):**
```markdown
<!-- docs/adr/0001-adopt-read-through-cache.md -->
# 0001. Adopt Read-Through Cache
Status: Proposed

## Context
Catalog read p99 latency exceeds 120ms under peak traffic.

## Decision
Introduce a bounded read-through cache behind a `CatalogCachePort` interface.

## Consequences
Adds explicit TTL invalidation rules on catalog writes.
```

### 4.2 Bidirectional Supersedes Chain (`ADR02`)

**Before (Fails `ADR02` — One-Way Link Without Reciprocal `Supersedes:`):**
```markdown
<!-- docs/adr/0001-use-polling.md -->
Status: Superseded by ADR-0002

<!-- docs/adr/0002-use-webhooks.md -->
Status: Accepted
<!-- Missing: Supersedes: ADR-0001 -->
```

**After (Passes `ADR02` — Reciprocal Bidirectional Linkage):**
```markdown
<!-- docs/adr/0001-use-polling.md -->
Status: Superseded by [ADR-0002](0002-use-webhooks.md)

<!-- docs/adr/0002-use-webhooks.md -->
Status: Accepted
Supersedes: [ADR-0001](0001-use-polling.md)
```

### 4.3 Immutable Accepted ADR in Git Diff (`ADR03`)

**Before (Fails `ADR03` Under `--diff-only` — Silently Editing `## Decision` of `Accepted` ADR):**
```diff
 <!-- docs/adr/0001-storage-engine.md -->
 Status: Accepted
 ## Decision
-Use PostgreSQL for ledger persistence.
+Use MySQL for ledger persistence.
```

**After (Passes `ADR03` — Pure Status Flip + New Superseding ADR):**
```diff
 <!-- docs/adr/0001-storage-engine.md -->
-Status: Accepted
+Status: Superseded by [ADR-0002](0002-migrate-to-cockroachdb.md)
 ## Decision
 Use PostgreSQL for ledger persistence.
```
Plus a newly added `docs/adr/0002-migrate-to-cockroachdb.md` carrying `Status: Accepted` and `Supersedes: ADR-0001`.

### 4.4 Tech Radar `retire` Enforcement (`ADR04`)

**Before (Fails `ADR04` — Retired `legacy-orm` Reintroduced via PEP 503 Variant or Import):**
```text
# requirements.txt
Legacy_ORM==2.4.1
```
```python
# src/orders/repo.py
import legacy_orm
```

**After (Passes `ADR04` — Approved `default` Package Only):**
```text
# requirements.txt
pydantic==2.9.2
```
```python
# src/orders/repo.py
from pydantic import BaseModel
```

### 4.5 Backed Architectural Fitness Function (`ADR05`)

**Before (Fails `ADR05` — Placeholder `TBD` or Missing/Empty Script):**
```markdown
Status: Accepted
fitness_check: TBD
```

**After (Passes `ADR05` — Existing Non-Empty Script Confined Inside Repo Root):**
```markdown
Status: Accepted
fitness_check: `scripts/verify_dip_boundaries.py`
```
Where `scripts/verify_dip_boundaries.py` exists as a regular file inside the repository root and contains non-whitespace bytes.

### 4.6 Dependency Inversion Principle & Composition Root (`ADR06`)

**Before (Fails `ADR06` — High-Level Domain Importing Concrete Adapter Directly):**
```python
# src/domain/checkout.py
from adapters.postgres_orders import PostgresOrderRepository

def finalize_order(order_id: str) -> None:
    repo = PostgresOrderRepository()
    repo.mark_paid(order_id)
```

**After (Passes `ADR06` — Domain Depends on Protocol Port; Composition Root Wires Adapter):**
```python
# src/ports/orders.py
from typing import Protocol

class OrderRepository(Protocol):
    def mark_paid(self, order_id: str) -> None: ...
```
```python
# src/domain/checkout.py
from ports.orders import OrderRepository

def finalize_order(repo: OrderRepository, order_id: str) -> None:
    repo.mark_paid(order_id)
```
```python
# src/wiring/container.py  (composition root — exempt from ADR06)
from adapters.postgres_orders import PostgresOrderRepository
from domain.checkout import finalize_order

def build_finalize_order():
    repo = PostgresOrderRepository()
    return lambda order_id: finalize_order(repo, order_id)
```

## 5. Deterministic CLI Contract (`check_adr_fitness.py`)

### Common Invocations
```bash
# Full repository audit (auto-discovers docs/adr, tech_radar.json, adr_policy.json)
python3 -B scripts/check_adr_fitness.py . --strict --json

# Explicit ADR directory, tech radar, and DIP policy
python3 -B scripts/check_adr_fitness.py . --adr-dir docs/adr --radar tech_radar.json --policy adr_policy.json --strict --json

# Git diff-scoped CI gate (activates ADR03 immutability; scopes ADR04/ADR06 to changed spans)
python3 -B scripts/check_adr_fitness.py . --diff-only --base-ref HEAD --strict --json

# Explicit changed file list without requiring git (cleanly skips git-history ADR03)
python3 -B scripts/check_adr_fitness.py . --changed-files src/domain/checkout.py,pyproject.toml --json
```

### `--diff-only` Scoping & Exit Codes
- **`ADR01`, `ADR02`, `ADR05`:** Remain ADR-directory-wide to preserve cross-file numbering and bidirectional superseding integrity.
- **`ADR03`:** Strictly gated on `--diff-only` without `--changed-files`; compares modified, renamed (`git diff -M`), and deleted ADRs against `git show <base_ref>:<path>`.
- **`ADR04` & `ADR06`:** Scoped strictly to tracked+untracked changed files and overlapping line spans.
- **Exit `0`:** Audit passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- **Exit `1`:** One or more `ERROR` findings (including `ADR05` warnings promoted under `--strict`).
- **Exit `2`:** Fail-closed operational/input error (`CLI_USAGE_ERROR`, `PATH_NOT_FOUND`, `INVALID_PATH`, `SYMLINK_ESCAPE`, `READ_ERROR`, `INVALID_JSON`, `INVALID_MANIFEST`, `INVALID_TOML`, `SYNTAX_ERROR`, `NOT_A_GIT_REPO`, `INVALID_BASE_REF`, `INVALID_CHANGED_FILES`).

## 6. Scoped Sub-Agent Persona Specification

- **Persona Name:** ADR & Evolutionary Fitness Auditor (read-only specialist in an autonomous multi-station agentic developer loop).
- **Inputs:** ADR Markdown directory, `tech_radar.json`, `adr_policy.json`, dependency manifests (`requirements*.txt`, `pyproject.toml`), Python AST diffs, and `check_adr_fitness.py --json` reports.
- **Permitted Actions:** Inspect ADR structure and lifecycle transitions, verify reciprocal supersedes graphs, evaluate Technical Debt Quadrant trade-offs, verify Tech Radar ring adherence and fitness-function backing, and recommend Protocol-port DIP refactors with clean composition roots.
- **Forbidden Actions:** Silently modifying or deleting `Accepted` ADRs, bypassing or downgrading `retire` entries in `tech_radar.json`, fabricating placeholder `fitness_check` stubs, or weakening `adr_policy.json` DIP rules.
