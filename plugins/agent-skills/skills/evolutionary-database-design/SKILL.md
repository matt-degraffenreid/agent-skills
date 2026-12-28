---
name: evolutionary-database-design
description: >-
  Portable architectural guidelines and deterministic gate for Evolutionary
  Database Design, zero-downtime Expand-Contract migrations, rollback parity,
  data-rich service extraction, parameterized SQL boundaries, and explicit
  schema versioning for schemaless JSON/document stores. Use when authoring or
  reviewing SQL migrations, evolving relational or document schemas safely,
  extracting a service database from a monolith, or auditing Python data access
  layers. Do not use for database engine internals tuning, cloud IAM setup, or
  unrelated frontend styling.
---

# Evolutionary Database Design

Evolve production databases continuously without downtime, broken rollbacks, or hidden schema drift. Treat every schema and data change as a versioned, automated database refactoring, preserve a single write copy when extracting data-rich services, isolate SQL behind clean data-source boundaries, and make implicit schemas in JSON or document stores explicit and versioned.

Read [references/evolutionary-database-and-migrations-guide.md](references/evolutionary-database-and-migrations-guide.md) for the four primary architecture references, canonical `db_policy.json` schema, and Before/After SQL and Python refactors. Run [scripts/check_db_migrations.py](scripts/check_db_migrations.py) to enforce rules `DBM01`–`DBM06` deterministically.

## 1. Versioned Migrations & Expand-Contract Safety (`DBM01`, `DBM02`, `DBM03`, `DBM05`)

- **Version every change monotonically (`DBM01`):** Keep all DDL and standing-data DML in version-controlled migration files named `<version>_<description>.sql` (or `V<version>_<description>.sql`) with unique positive integers strictly greater than applied production versions (*Evolutionary Database Design*). Never edit an already-applied migration.
- **Use Expand-Contract (Parallel Change) for destructive changes (`DBM02`):** Separate breaking DDL (`DROP TABLE`, `DROP COLUMN`, `RENAME COLUMN`, `RENAME TO`, `ALTER COLUMN ... TYPE`, `MODIFY COLUMN`, `TRUNCATE TABLE`, or `ADD COLUMN ... NOT NULL` without `DEFAULT`) into additive expand steps, backfill, caller cutover, and a final governed contract migration explicitly annotated with `-- expand-contract: contract` or `-- allow-destructive: <reason>`.
- **Preserve reversible rollback paths (`DBM03`):** Pair every forward migration with a non-empty down file (`<base>.down.sql`, `<base>_down.sql`, `down/<filename>`, or `rollback/<filename>`) or a non-empty inline rollback section (`-- rollback: <sql>`, `-- +migrate Down`, `-- migrate:down`, or `-- down`) containing executable SQL.
- **Keep DDL idempotent and non-blocking (`DBM05`):** Guard table and index creation with `IF NOT EXISTS` and build indexes with `CONCURRENTLY` (`CREATE [UNIQUE] INDEX CONCURRENTLY IF NOT EXISTS`) unless an intentional maintenance lock is documented via `-- allow-locking-index: <reason>`.

## 2. Extracting Data-Rich Services & Isolating SQL Boundaries (`DBM04`)

- **Single write copy & atomic evolution:** When extracting a data-rich service from a monolith (*How to extract a data-rich service from a monolith*), keep exactly one authoritative write copy at every transition step and complete all nine steps atomically (logical split -> table split -> physical service on monolith tables -> client cutover -> mirrored service database -> data sync -> connection switch -> monolith cleanup) rather than stopping halfway coupled at the database tier.
- **Encapsulate data access and ban dynamic/runtime DDL (`DBM04`):** Separate domain logic from SQL behind a dedicated data-source layer (*Domain Logic and SQL*), use bound parameters for all dynamic query inputs (never f-strings, `.format()`, `%`, or `+` interpolation inside `.execute()`/`text()`/`raw()`), and forbid schema-mutating DDL inside runtime application code.

## 3. Govern Implicit Schemas in Schemaless Data (`DBM06`)

- **Eliminate hidden implicit schemas:** Document stores and embedded `JSON`/`JSONB`/`VARIANT`/`DOCUMENT` columns never eliminate schemas—they merely hide an implicit *Predicate Schema* inside scattered application code (*Schemaless Data Structures*).
- **Version every schemaless column and document (`DBM06`):** Pair every `JSON`/`JSONB`/`VARIANT`/`DOCUMENT` column with a companion `schema_version` column (or explicit `-- schema-adapter: <adapter>` annotation). Require explicit `schema_version` keys (or a dedicated schema validator/adapter) on document writes and version-aware dispatch or adapter parsing on document reads.

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_db_migrations.py . --strict --json
python3 -B scripts/check_db_migrations.py src/ --migrations-dir migrations/ --policy db_policy.json --strict --json
python3 -B scripts/check_db_migrations.py . --diff-only --base-ref HEAD --strict --json
```

When `--policy` or `--migrations-dir` is omitted, the tool auto-discovers `<path>/db_policy.json` and `<path>/migrations` (or `<path>/db/migrations`). Under `--diff-only`, `DBM01` stays directory-wide while `DBM02`–`DBM06` scope to changed files and changed SQL/AST spans.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Evolutionary Schema & Migration Auditor* in an autonomous multi-station agentic developer loop.
- **Scope:** Inspects migration sequences, Expand-Contract annotations, rollback parity, parameterized SQL boundaries, and schemaless document versioning to propose safe migration plans. Holds zero permissions to execute DDL, drop columns, weaken `db_policy.json`, or insert unapproved destructive overrides.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DBM01` Non-monotonic, duplicate, or unversioned migration filenames | `W2-Parity` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| `DBM02` Destructive zero-downtime-breaking DDL without governance annotation | `W1-Contract` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| `DBM03` Irreversible forward migration lacking paired down file or rollback SQL | `W2-Parity` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| `DBM04` Unparameterized dynamic SQL or runtime schema-mutating DDL in app code | `W1-Contract` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| `DBM05` Non-idempotent CREATE TABLE/INDEX or locking CREATE INDEX | `W3-MonolithLifecycle` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| `DBM06` Unversioned schemaless JSON/document columns, writes, or reads | `W1-Contract` | [scripts/check_db_migrations.py](scripts/check_db_migrations.py) | YES |
| Nine-step single-write-copy monolith data extraction & domain-vs-SQL trade-offs | `W3-MonolithLifecycle` | Prose (Sections 2–3) | — |
