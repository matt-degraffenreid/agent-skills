# Bounded Contexts & Domain Modeling Reference

Strategic and tactical Domain-Driven Design guidance, canonical `context_map.json` and `glossary.json` schemas, Before/After refactors for `DDD01`–`DDD06`, deterministic CLI contract, and read-only sub-agent specification for the `bounded-context-and-domain-modeling` skill.

## 1. Primary Source Grounding

Every concept, boundary pattern, and rule in this skill is grounded strictly in nine live-verified Martin Fowler primary references:

- **Domain Driven Design** — Martin Fowler (22 April 2020): `https://martinfowler.com/bliki/DomainDrivenDesign.html`
- **Bounded Context** — Martin Fowler (15 January 2014): `https://martinfowler.com/bliki/BoundedContext.html`
- **DDD_Aggregate** — Martin Fowler (23 April 2013): `https://martinfowler.com/bliki/DDD_Aggregate.html`
- **Anemic Domain Model** — Martin Fowler (25 November 2003): `https://martinfowler.com/bliki/AnemicDomainModel.html`
- **Value Object** — Martin Fowler (14 November 2016): `https://martinfowler.com/bliki/ValueObject.html`
- **Encapsulated Collection** — Martin Fowler (3 August 2004): `https://martinfowler.com/bliki/EncapsulatedCollection.html`
- **Contextual Validation** — Martin Fowler (7 December 2005; reposted 3 November 2011): `https://martinfowler.com/bliki/ContextualValidation.html`
- **Ubiquitous Language** — Martin Fowler (31 October 2006): `https://martinfowler.com/bliki/UbiquitousLanguage.html`
- **Generated Glossary** — Martin Fowler (12 November 2026): `https://martinfowler.com/bliki/GeneratedGlossary.html`

## 2. Strategic Design: Bounded Contexts & Context Maps

Domain-Driven Design centers software development on an expressive domain model (*Domain Driven Design*). Within a single model, terms must be internally unified and unambiguous. As systems grow across teams, Eric Evans notes that *"total unification of the domain model for a large system will not be feasible or cost-effective"* (*Bounded Context*).

- **Polysemes across organizational boundaries:** Central nouns such as *"meter"* in an electricity utility (grid-to-location connection, grid-to-customer link, or replaceable physical hardware), *"Customer"*, and *"Product"* carry subtly different meanings in different departments. Rather than forcing one brittle canonical model, partition the system into explicit **Bounded Contexts** (a structured form of Multiple Canonical Models), each maintaining an internally consistent **Ubiquitous Language**.
- **Boundaries follow human culture and representation:** Context boundaries usually reflect where organizational vocabulary shifts, or where distinct representations diverge (for example, in-memory domain objects vs. relational persistence models, or internal enterprise terminology vs. customer-facing interfaces).
- **Explicit inter-context mapping (`DDD01`):** Depict relationships between contexts in a version-controlled Context Map (`context_map.json`). Restrict cross-context imports exclusively to declared `public_facades` (Open Host Service / Anti-Corruption Layer modules) or explicitly governed `shared_kernel` packages. Never reach directly into another context's internal modules.

## 3. Tactical Modeling Patterns

Eric Evans's classification organizes domain objects into **Entities** (reference objects tracked by identity), **Value Objects** (defined by attribute values), and **Service Objects**, grouped into transactional **Aggregates** (*Domain Driven Design*).

### 3.1 Immutable Value Objects (`DDD02`)
Value Objects represent compound domain concepts without conceptual identity—such as `Money` (amount + currency), `Coordinates` (x, y), `DateRange` (start, end), `Email`, or `Quantity` (*Value Object*):
- **Value equality and immutability:** Because two equal Value Objects are interchangeable, mutating one shared reference triggers **Aliasing Bugs** (Fowler illustrates mutating a shared Java `Date` reference `partyDate.setDate(5)` inadvertently altering `retirementDate`). Prevent aliasing bugs by enforcing immutability (`@dataclass(frozen=True)`, `NamedTuple`, or raising `__setattr__`) and ensuring deep immutability across containers (`tuple`, `frozenset`, `MappingProxyType`)—never nesting mutable containers inside immutable wrappers (such as `tuple[list[int], ...]`, `frozenset[set[str]]`, or `Optional[dict[str, str]]`)—creating a new instance whenever a value changes.
- **Replace primitives with behavior-rich values:** Wrapping raw strings or numbers in Value Objects clarifies types, localizes validation, prevents nonsensical operations (such as arithmetic on identifier integers), and attracts reusable domain behavior (e.g., overlap checks on `DateRange`).

### 3.2 Encapsulated Collections (`DDD03`)
Standard getters and setters fail for multi-valued collection fields (*Encapsulated Collection*):
- Returning the internal mutable `list`, `dict`, or `set` directly—or indirectly through a local variable alias (`labels = self._labels; return labels`)—lets callers bypass invariants (`company.employees.append(...)` without the supplier intervening).
- Expose explicit domain mutation methods (`add_line_item`, `remove_line_item`) and return either a **read-only view** (`tuple(...)`, `frozenset(...)`, `MappingProxyType(...)`, or an iterator) or a **defensive copy** (`.copy()`, `list(...)`, `dict(...)`, `set(...)`, `[:]`).

### 3.3 Behavior-Rich Domain Models vs. Anemic Domain Models (`DDD04`)
An **Anemic Domain Model** mimics a real domain model structurally (domain-named classes connected by relationships) while stripping out behavior so objects degrade into bags of getters and setters manipulated by procedural `*Service` / `*Manager` classes (*Anemic Domain Model*):
- **Why anemia hurts:** It pays the full persistence/O-R mapping cost of a domain model while delivering only procedural Transaction Scripts.
- **Keep the Application / Service Layer thin:** Following Eric Evans's layering, the Application Layer coordinates use cases and delegates to domain objects without duplicating business rules; the Domain Layer controls business state, calculations, validations, and transitions. (Read-only DTOs, events, commands, value objects, and explicitly documented projections are exempt.)

### 3.4 Aggregates & Aggregate Roots (`DDD05`)
A **DDD Aggregate** is a cluster of domain objects treated as a single transactional unit (such as an `Order` together with its `LineItem` children), distinct from generic collection types (*DDD_Aggregate*):
- One object serves as the **Aggregate Root**. All external references must point exclusively to the root so the root can guarantee cluster-wide invariants.
- Repositories load and persist whole aggregates; transactions should not span multiple aggregates.
- External callers must never mutate nested collections directly (via mutating methods such as `order.line_items.append(...)`, subscript assignment/deletion, or augmented assignment such as `order.tags |= {"urgent"}`) or import internal child entities/modules from outside the root module.

### 3.5 Contextual Validation (Prose Design Principle)
Avoid context-free `is_valid()` methods that conflate every possible business rule into a single boolean (*Contextual Validation*):
- Bind validation to a **specific domain action or lifecycle transition** (e.g., `is_valid_for_check_in()`, `can_fulfill()`, `validate_for_submission()`).
- Treat database persistence itself as an explicit action: ask *"should failing this check prevent saving?"* so users can save incomplete drafts without violating submission-stage invariants.

### 3.6 Ubiquitous Language & Generated Glossaries (`DDD06`)
**Ubiquitous Language** builds a common, rigorous vocabulary shared by domain experts and software engineers, embedded directly in code and evolved continuously through conversation (*Ubiquitous Language*).

In agentic software engineering, domain-specific vocabulary and familiar words used in specialized ways frequently lie outside an LLM's training data (*Generated Glossary*):
- **Version-controlled, human-reviewed glossaries:** Generate draft glossaries from domain artifacts (docs, transcripts, source code), have domain experts correct misunderstandings, keep them in version control, and refresh them regularly.
- **Per-context glossaries over one monolithic standard:** Resist creating a single enterprise-wide glossary. Maintain separate glossaries per Bounded Context when terminology diverges, and compare source-code glossaries against domain-expert prose to surface drift.
- **Harness sensors & banned synonyms:** Include deprecated or banned synonyms with canonical replacement guidance (`banned_synonyms` in `glossary.json`) so deterministic harness sensors verify code and UI identifiers against the active Bounded Context vocabulary (`DDD06`).

## 4. Canonical Configuration Schemas

### 4.1 `context_map.json`
Auto-discovered at `<path>/context_map.json` when `--context-map` is omitted.

```json
{
  "contexts": {
    "billing": {
      "paths": ["src/billing/**"],
      "public_facades": ["src/billing/facade.py"],
      "aggregates": {
        "Invoice": {
          "root": "src/billing/invoice.py",
          "internal_entities": ["InvoiceLine"],
          "internal_modules": ["src/billing/invoice_line.py"]
        }
      }
    },
    "shipping": {
      "paths": ["src/shipping/**"],
      "public_facades": ["src/shipping/api.py"]
    }
  },
  "shared_kernel": ["src/shared/**"],
  "domain_paths": ["src/billing/domain/**", "src/shipping/domain/**"],
  "value_object_paths": ["src/shared/values.py"],
  "anemic_min_fields": 3
}
```

- `contexts` (required `dict`): Maps each Bounded Context name to `paths` (required `list[str]` of POSIX paths/globs or dotted modules), optional `public_facades` (`list[str]`), and optional `aggregates` (`dict[name, {"root": str, "internal_entities"?: list[str], "internal_modules"?: list[str]}]`).
- `shared_kernel`, `domain_paths`, `value_object_paths` (optional `list[str]`): Relative paths, globs, or dotted module names.
- `anemic_min_fields` (optional positive `int`, default `3`): Minimum field count for `DDD04` (overridden by `--anemic-min-fields`).

### 4.2 `glossary.json`
Auto-discovered at `<path>/glossary.json` when `--glossary` is omitted.

```json
{
  "context": "billing",
  "terms": {
    "Invoice": "Formal payment request issued to a customer for fulfilled orders.",
    "InvoiceLine": "Single priced item entry encapsulated inside an Invoice aggregate."
  },
  "banned_synonyms": {
    "Bill": "Invoice",
    "shopping_cart": "Order",
    "line item": "InvoiceLine"
  }
}
```

- `terms` (recommended non-empty `dict[str, str]`): Canonical terms mapped to concise definitions; missing or blank definitions trigger `DDD06`.
- `banned_synonyms` (alias `deprecated_synonyms`, optional `dict[str, str]`): Deprecated or forbidden synonyms mapped to their canonical replacement; matched whole-token / contiguous multi-token across CamelCase and snake_case identifiers.
- `context` (optional `str`): When set and matching a key in `context_map.json`, scopes `DDD06` code-identifier checks to that Bounded Context's files.

## 5. Concrete Before/After Refactors (`DDD01`–`DDD06`)

### 5.1 Cross-Bounded-Context Internal Import (`DDD01`)
**Before (Fails `DDD01` — `shipping` Reaches into `billing` Internals):**
```python
# src/shipping/dispatch.py
from billing.internal.ledger import LedgerRepository
```
**After (Passes `DDD01` — Calls Declared `billing.public_facades`):**
```python
# src/shipping/dispatch.py
from billing.facade import is_order_paid
```

### 5.2 Mutable Value Object (`DDD02`)
**Before (Fails `DDD02` — Unfrozen Dataclass & Mutable Container):**
```python
from dataclasses import dataclass, field

@dataclass
class Money:
    amount: int
    currency: str
    tags: list[str] = field(default_factory=list)
```
**After (Passes `DDD02` — Frozen Dataclass & Immutable Fields):**
```python
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str
    tags: tuple[str, ...] = ()

    def add(self, other: "Money") -> "Money":
        if self.currency != other.currency:
            raise ValueError("Currency mismatch")
        return Money(self.amount + other.amount, self.currency, self.tags)
```

### 5.3 Leaked Mutable Collection (`DDD03`)
**Before (Fails `DDD03` — Property Exposes Internal List Reference):**
```python
class Invoice:
    def __init__(self) -> None:
        self._lines: list[str] = []

    @property
    def lines(self) -> list[str]:
        return self._lines
```
**After (Passes `DDD03` — Read-Only Tuple View & Domain Mutator):**
```python
class Invoice:
    def __init__(self) -> None:
        self._lines: list[str] = []

    def add_line(self, sku: str) -> None:
        self._lines.append(sku)

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(self._lines)
```

### 5.4 Anemic Domain Model (`DDD04`)
**Before (Fails `DDD04` — Data Bag Entity & Procedural Service Mutation):**
```python
# src/billing/domain/account.py
from dataclasses import dataclass

@dataclass
class Account:
    account_id: str
    status: str
    balance_cents: int

class AccountService:
    def close(self, account: Account) -> None:
        account.status = "CLOSED"
        account.balance_cents = 0
```
**After (Passes `DDD04` — Behavior Inside Entity, Thin Coordinating Service):**
```python
# src/billing/domain/account.py
from dataclasses import dataclass

@dataclass
class Account:
    account_id: str
    status: str
    balance_cents: int

    def close(self) -> None:
        if self.balance_cents != 0:
            raise ValueError("Cannot close account with non-zero balance")
        self.status = "CLOSED"

class AccountService:
    def close_account(self, account: Account) -> None:
        account.close()
```

### 5.5 Cross-Aggregate Direct Mutation & Internal Entity Leak (`DDD05`)
**Before (Fails `DDD05` — External Caller Mutates Nested Collection & Imports Child):**
```python
# src/billing/checkout_service.py
from billing.invoice_line import InvoiceLine

def append_item(invoice, line: InvoiceLine) -> None:
    invoice.lines.append(line)
```
**After (Passes `DDD05` — Command Routed Through Aggregate Root):**
```python
# src/billing/checkout_service.py
from billing.invoice import Invoice

def append_item(invoice: Invoice, sku: str, qty: int) -> None:
    invoice.add_line(sku=sku, qty=qty)
```

### 5.6 Ubiquitous Language Glossary Drift (`DDD06`)
**Before (Fails `DDD06` — Banned Synonym `"Bill"` Used in Domain Identifier):**
```python
# src/billing/invoice.py (glossary bans "Bill" -> "Invoice")
class CustomerBill:
    bill_total: int = 0
```
**After (Passes `DDD06` — Canonical Term Used Consistently):**
```python
# src/billing/invoice.py
class CustomerInvoice:
    invoice_total: int = 0
```
Whole-token matching ensures legitimate distinct words such as `billing_cycle` do not collide with banned token `Bill`.

## 6. Deterministic CLI Contract (`check_domain_boundaries.py`)

```bash
# Full repository audit (auto-discovers context_map.json and glossary.json)
python3 -B scripts/check_domain_boundaries.py . --strict --json

# Explicit manifests and custom anemic entity field threshold
python3 -B scripts/check_domain_boundaries.py src/ --context-map context_map.json \
    --glossary glossary.json --anemic-min-fields 4 --strict --json

# Diff-scoped AST audit (tracked + untracked union) with active glossary checks
python3 -B scripts/check_domain_boundaries.py . --diff-only --base-ref HEAD --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more rule violations (`DDD01`–`DDD06`), emitted as 6-key JSON findings (`severity`, `code`, `wall`, `path`, `message`, `instruction`) sorted deterministically.
- **Exit `2`:** Fail-closed operational, flag validation (`--anemic-min-fields <= 0`, leading-`-` `--base-ref`), missing path, symlink escape (`SYMLINK_ESCAPE`), malformed/non-finite JSON, syntax error, or non-git `--diff-only` (`NOT_A_GIT_REPO`) error—emitting valid JSON on `stdout` whenever `--json` is passed.

## 7. Read-Only Sub-Agent Specification

- **Persona:** *Domain Model & Bounded-Context Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Read `context_map.json`, `glossary.json`, bounded-context modules, aggregates, and value objects; invoke `check_domain_boundaries.py` read-only and propose Anti-Corruption Layer facades, immutable Value Object conversions, Encapsulated Collection views, and behavior-rich entity refactors.
- **Hard Boundary:** Zero write permissions to relax `context_map.json`, delete banned glossary synonyms, weaken Aggregate Root boundaries, or add blanket `# ddd: allow-anemic` suppressions.
