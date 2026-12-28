# Evolutionary Database Design, Migrations & Data Boundaries Reference

Detailed architectural playbook, canonical `db_policy.json` schema, concrete Before/After SQL and Python examples for rules `DBM01`–`DBM06`, CLI contract, and read-only sub-agent specification for the `evolutionary-database-design` skill.

## 1. Primary Source Grounding

Every principle and deterministic check in this skill is grounded in four verified primary Martin Fowler architecture references:

- **Evolutionary Database Design** — Pramod Sadalage, Martin Fowler (May 2016 complete rewrite; originally published January 2003): `https://martinfowler.com/articles/evodb.html`
- **How to extract a data-rich service from a monolith** — Praful Todkar (30 August 2018): `https://martinfowler.com/articles/extract-data-rich-service.html`
- **Schemaless Data Structures** — Martin Fowler (7 January 2013): `https://martinfowler.com/articles/schemaless/`
- **Domain Logic and SQL** — Martin Fowler (February 2003): `https://martinfowler.com/articles/dblogic.html`

## 2. Core Architectural Playbook

### 2.1 Evolutionary Database Design & Database Refactorings (*Evolutionary Database Design*)
Sadalage and Fowler demonstrate that database schemas can evolve continuously alongside application code—in both greenfield and legacy production systems—when teams replace ad-hoc schema edits with disciplined automation:

- **Version-control all database artifacts with application code:** Store DDL, standing-data DML, views, stored procedures, and migration scripts in the same repository so every deployment traces cleanly to an exact schema and data state.
- **Represent every database change as a versioned migration (`DBM01`, `DBM04`):** Never apply ad-hoc DDL/DML through GUI editors or runtime application request paths. Assign each migration a unique monotonic integer sequence number (e.g., `0007_add_insurance_value.sql`) tracked in a changelog table so automation applies changes in deterministic order across development, test, and production instances.
- **Three-dimensional database refactorings:** Unlike code refactorings, each database refactoring coordinates three changes together: (1) changing the schema, (2) migrating existing data, and (3) updating database access code. Keeping refactorings small reduces blast radius.
- **Destructive changes & the Transition Phase (Parallel Change / Expand-Contract, `DBM02`):** Additive changes (such as introducing a nullable column) are backward-compatible. Destructive changes—dropping tables/columns, renaming columns/tables, altering column types, or enforcing `NOT NULL` without a `DEFAULT`—break running application versions and canary releases. Use a **Transition Phase** (also known as **Parallel Change** or **Expand-Contract**) that supports both old and new structures simultaneously (via defaults, backfills, views, or triggers) until every caller migrates, then remove the deprecated structure in an explicitly governed **Contract** migration.
- **Shared databases & multiple live versions:** When multiple application versions (rolling/canary releases) or multiple applications share one database, the database must stay backward-compatible across all live callers and enforce Consumer-Driven Contract tests before destructive removals.
- **Clear separation of database access code (`DBM04`):** Isolate SQL behind a dedicated data source layer rather than scattering SQL across business logic, enabling DBAs and engineers to reason about query plans, indexes, and refactoring impact.

### 2.2 Extracting a Data-Rich Service from a Monolith (*How to extract a data-rich service from a monolith*)
Praful Todkar defines two non-negotiable guiding principles for splitting monolithic persistence safely:

1. **Maintain a single write copy throughout the transition:** Allowing two datastores to accept concurrent writes for the same entity creates write conflicts whose resolution (such as last-write-wins or manual compensation) is error-prone.
2. **Respect the "atomic step of architecture evolution" principle** (coined by Zhamak Dehghani): Complete the entire extraction sequence rather than stopping halfway with a detached service still coupled to the monolith's database.

Follow the nine-step extraction sequence:
1. Identify logic and data belonging to the target service.
2. Create logical separation for the new service's logic inside the monolith.
3. Create separate table(s) inside the monolith database with identical column structures, migrating data and isolating reads/writes to the dedicated repository.
4. Build the new physical service pointing to those isolated tables in the monolith database behind business-truthful abstractions (handling remote-call timeouts explicitly).
5. Point clients from the monolith to the new service.
6. Create the standalone database for the new service mirroring the extracted table structure (defer internal schema redesign until after isolation completes).
7. Sync data from the monolith's isolated tables to the new service database (read-replica-style replication).
8. Once all clients have migrated, switch the new service's connection to its own database—validated by characterization tests in a Continuous Delivery pipeline.
9. Delete the retired logic and schema from the monolith after taking a backup.

### 2.3 Implicit vs. Explicit Schemas for Schemaless Data (*Schemaless Data Structures*)
Fowler distinguishes **Storage Schemas** (enforced by the database on write) from **Predicate Schemas** (validated when reading or interpreting stored data) and highlights why "schemaless" stores or embedded JSON columns in relational tables still demand explicit governance (`DBM06`):

- **Implicit schemas are hidden, not absent:** Any code reading `customer["zip"]` or `payload_json` assumes field names and types. When a document stores `zipcode` instead of `zip`, access code fails silently or corrupts data.
- **Relational schemaless extensions bend SQL:** Sparse custom columns, embedded JSON in text/JSONB columns, and Entity-Attribute-Value (EAV) tables resist SQL indexing and force schema interpretation into application code.
- **Where schemaless structures fit best:** Legitimate use cases include user-defined *custom fields* (opaque to base business logic) and *non-uniform types* (such as heterogeneous events).
- **Schema migration for schemaless data:** Tag documents and JSON columns with an explicit `schema_version` (or route every read/write through a version-aware schema adapter). Read adapters can tolerate legacy and current shapes while writing the new shape, then retire legacy read branches once migration finishes.

### 2.4 Domain Logic vs. SQL Boundaries (*Domain Logic and SQL*)
Fowler compares Transaction Script, Domain Model, and Logic in SQL across performance and modifiability (understandability, avoiding duplication, encapsulation, portability, and testability):

- **Encapsulation and layering:** Separate domain logic from data source logic behind clean procedure/repository interfaces so schema changes do not ripple through business rules.
- **Testability and version control:** Keep SQL, views, and migration artifacts under version control and test them against automated test databases, while keeping rich domain logic in memory for fast unit tests.
- **Profile before pushing logic into complex SQL:** Default to maintainable, parameterized data-source boundaries and optimize measured hotspots selectively; when data spans multiple or non-SQL sources, encapsulate data access and keep business logic in memory.

## 3. Canonical Policy Schema (`db_policy.json`)

The CLI auto-discovers `<path>/db_policy.json` when `--policy` is omitted (skipping policy overrides cleanly when absent) and accepts any path via `--policy`.

```json
{
  "require_concurrent_index": true,
  "require_down_migration": true,
  "latest_applied_version": 4,
  "applied_versions": [1, 2, 3, 4],
  "schemaless_columns": ["payload_json", "custom_attributes"],
  "schemaless_collections": ["user_profiles", "event_docs"]
}
```

### Field Constraints
- `require_concurrent_index` (optional strict `bool`, default `true`): Requires `CONCURRENTLY` on forward `CREATE [UNIQUE] INDEX` statements unless annotated with `-- allow-locking-index: <reason >= 5 chars>` (`DBM05`).
- `require_down_migration` (optional strict `bool`, default `true`): Requires a non-empty paired down script or non-empty inline rollback section on every forward migration (`DBM03`).
- `latest_applied_version` (optional strict `int >= 0`): High-water migration version already applied to production (`DBM01`).
- `applied_versions` (optional `list[int]`): Explicit set of applied migration version numbers; any unapplied forward migration must be strictly greater than `max(applied_versions)` (and `> latest_applied_version` when both are set) (`DBM01`).
- `schemaless_columns` (optional `list[str]`): Additional column/variable names treated as schemaless JSON/document targets alongside `*_json` and `document` (`DBM06`).
- `schemaless_collections` (optional `list[str]`): Additional document collection receivers checked alongside `*collection*` and `*docs*` (`DBM06`).

Invalid root types, wrong boolean/integer types (including `bool` where `int` is required), non-UTF-8 files, or non-RFC-8259 JSON constants (`NaN`, `Infinity`) fail closed with exit code `2` (`INVALID_MANIFEST` / `INVALID_JSON` / `READ_ERROR`).

## 4. Concrete Before/After Examples (`DBM01`–`DBM06`)

### 4.1 Monotonic Versioned Migration Sequence (`DBM01`)

**Before (Fails `DBM01` — Unversioned, Duplicate Numeric Version, or Out-of-Order Insert):**
```text
migrations/
  add_orders.sql              # unversioned
  0002_add_sku.sql            # version 2
  2_add_tax.sql               # duplicate numeric version 2!
  0003_late_backfill.sql      # unapplied version 3 <= max(applied_versions=[1,2,4])
```

**After (Passes `DBM01` — Strict Unique Monotonic Sequence):**
```text
migrations/
  0001_create_orders.sql
  0002_add_sku.sql
  0004_add_tax.sql
  0005_backfill_orders.sql    # > max(applied_versions)
```

### 4.2 Zero-Downtime Expand-Contract DDL (`DBM02`)

**Before (Fails `DBM02` — Unannotated Destructive DDL & Multi-Column `NOT NULL` Trap):**
```sql
-- migrations/0005_break_writers.sql
ALTER TABLE orders
  ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD',
  ADD COLUMN tenant_id TEXT NOT NULL;

ALTER TABLE orders DROP COLUMN legacy_code;
```

**After (Passes `DBM02` — Expand Phase with Safe Defaults, Governed Contract Phase):**
```sql
-- migrations/0005_expand_orders.sql
ALTER TABLE orders
  ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD',
  ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default';
-- rollback: ALTER TABLE orders DROP COLUMN tenant_id, DROP COLUMN currency;
```
```sql
-- migrations/0006_contract_legacy_code.sql
-- expand-contract: contract
ALTER TABLE orders DROP COLUMN legacy_code;
-- rollback: ALTER TABLE orders ADD COLUMN legacy_code TEXT;
```

### 4.3 Paired Rollback Hygiene (`DBM03`)

**Before (Fails `DBM03` — Forward Migration Without Down File or Executable Rollback SQL):**
```sql
-- migrations/0005_add_tag.sql
ALTER TABLE orders ADD COLUMN tag TEXT;
-- down
-- TODO: revert manually
```

**After (Passes `DBM03` — Paired Non-Empty Down File or Inline Rollback SQL):**
```sql
-- migrations/0005_add_tag.up.sql
ALTER TABLE orders ADD COLUMN tag TEXT;
```
```sql
-- migrations/0005_add_tag.down.sql
ALTER TABLE orders DROP COLUMN tag;
```
Inline alternatives (`-- rollback: ALTER TABLE orders DROP COLUMN tag;`, `-- +migrate Down`, `-- migrate:down`, or `-- down` followed by executable SQL) also pass cleanly. Forward DDL checks ignore down sections and `*.down.sql` / `*_down.sql` / `down/` / `rollback/` files.

### 4.4 Parameterized Queries & No Runtime DDL (`DBM04`)

**Before (Fails `DBM04` — Unparameterized Dynamic SQL & Runtime `ALTER TABLE`):**
```python
# src/orders_repo.py
def fetch_order(cur, order_id: str):
    sql = f"SELECT id, total FROM orders WHERE id = '{order_id}'"
    cur.execute(sql)
    cur.execute("ALTER TABLE orders ADD COLUMN cached_flag BOOLEAN")
    return cur.fetchone()
```

**After (Passes `DBM04` — Bound Parameters & Versioned Migration for DDL):**
```python
# src/orders_repo.py
def fetch_order(cur, order_id: str):
    cur.execute("SELECT id, total FROM orders WHERE id = %s", (order_id,))
    return cur.fetchone()
```

### 4.5 Idempotent & Non-Locking DDL (`DBM05`)

**Before (Fails `DBM05` — Non-Idempotent Table & Locking Index):**
```sql
CREATE TABLE invoices (id BIGINT PRIMARY KEY);
CREATE INDEX idx_invoices_customer ON invoices (customer_id);
```

**After (Passes `DBM05` — Idempotent Table & Concurrent Index):**
```sql
CREATE TABLE IF NOT EXISTS invoices (id BIGINT PRIMARY KEY);
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_invoices_customer ON invoices (customer_id);
-- rollback: DROP INDEX CONCURRENTLY IF EXISTS idx_invoices_customer;
```
Intentional offline/maintenance locks may add `-- allow-locking-index: <reason >= 5 chars>` alongside `IF NOT EXISTS`.

### 4.6 Versioned Schemaless JSON/Document Persistence (`DBM06`)

**Before (Fails `DBM06` — Unversioned JSONB Column, Raw Dict Write, Unchecked Read):**
```sql
CREATE TABLE IF NOT EXISTS profiles (
  id BIGINT PRIMARY KEY,
  payload_json JSONB NOT NULL
);
```
```python
# src/profiles_repo.py
import json

def save_profile(profiles_collection, name: str) -> None:
    profiles_collection.insert_one({"name": name})

def load_profile(row: dict[str, str]) -> str:
    data = json.loads(row["payload_json"])
    return data["name"]
```

**After (Passes `DBM06` — Explicit `schema_version` & Schema Adapter Boundary):**
```sql
CREATE TABLE IF NOT EXISTS profiles (
  id BIGINT PRIMARY KEY,
  schema_version INT NOT NULL DEFAULT 1,
  payload_json JSONB NOT NULL
);
```
```python
# src/profiles_repo.py
import json

def save_profile(profiles_collection, name: str) -> None:
    profiles_collection.insert_one({"schema_version": 2, "display_name": name})

def load_profile(row: dict[str, str]) -> str:
    data = json.loads(row["payload_json"])
    if data.get("schema_version", 1) >= 2:
        return data["display_name"]
    return data["name"]
```

## 5. Deterministic CLI Contract (`check_db_migrations.py`)

### Common Invocations
```bash
# Full repository audit (auto-discovers migrations/ or db/migrations/ and db_policy.json)
python3 -B scripts/check_db_migrations.py . --strict --json

# Explicit migrations directory and policy file
python3 -B scripts/check_db_migrations.py src/ --migrations-dir db/migrations --policy db_policy.json --strict --json

# Diff-scoped CI check against HEAD (DBM01 remains directory-wide; DBM02-DBM06 scope to changed spans)
python3 -B scripts/check_db_migrations.py . --diff-only --base-ref HEAD --strict --json

# Explicit changed file list without git
python3 -B scripts/check_db_migrations.py . --changed-files migrations/0005_expand.sql,src/repo.py --json
```

### Exit Codes
- `0`: Audit passed (`error_count == 0`; with `--strict`, `warning_count == 0`).
- `1`: One or more `ERROR` findings (including `DBM03`/`DBM05` warnings promoted under `--strict`).
- `2`: Fail-closed usage, missing/invalid path, symlink escape, unreadable/invalid UTF-8 or JSON, malformed `db_policy.json`, Python syntax error, or non-git `--diff-only` error.

## 6. Scoped Sub-Agent Persona Specification

- **Persona Name:** Evolutionary Schema & Migration Auditor (read-only specialist in an autonomous multi-station agentic developer loop).
- **Inputs:** Migration directories, `db_policy.json`, SQL/Python diffs, and `check_db_migrations.py --json` reports.
- **Permitted Actions:** Analyze Expand-Contract sequencing, verify single-write-copy service extraction plans, inspect rollback parity and index lock risk, and verify `schema_version` / adapter governance for JSON and document stores.
- **Forbidden Actions:** Executing DDL against any database, dropping tables or columns, mutating applied migrations, weakening `db_policy.json` controls, or inserting unverified `-- allow-destructive` annotations.
