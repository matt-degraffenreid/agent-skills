---
name: evolutionary-api-migration
description: >-
  Portable architectural guidelines and deterministic boundary gate for
  outside-in API evolution and legacy displacement without big-bang rewrites.
  Covers Hexagonal/Gateway SDK isolation, Branch by Abstraction, Parallel
  Change (Expand-Migrate-Contract), and Strangler Fig shadow-parity diversion.
  Use when isolating vendor or model SDKs behind adapters, evolving published
  Python APIs or schemas safely, migrating callers off legacy modules, or
  verifying contract-phase deletion readiness. Do not use for greenfield
  project scaffolding, database DDL tuning, or generic formatting refactors.
---

# Evolutionary API Migration

Replace legacy modules, published interfaces, and proprietary vendor SDKs incrementally while keeping trunk continuously deployable. Avoid big-bang rewrites by combining explicit seams, backward-compatible expansion, verified shadow diversion, and time-bounded retirement.

Read [references/migration-phases-and-seams.md](references/migration-phases-and-seams.md) for phase playbooks, Python seam examples, and manifest schemas. Run [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) to enforce rules `EVO01`–`EVO06` deterministically.

## 1. Hexagonal SDK & Dependency Isolation (`EVO01`)

- **Confine vendor SDKs to outbound adapters:** Never import third-party cloud, storage, or vendor SDKs inside domain or application modules. Wrap external dependencies behind narrow domain ports and place concrete integrations strictly under designated adapter paths.
- **Invert control at module boundaries:** Pass gateway abstractions or dependency-injected collaborators into domain logic (*Refactoring Module Dependencies*) so replacing a vendor requires changing one adapter rather than rewriting business code.

## 2. Branch by Abstraction (`EVO04`)

Use a single seam to replace an active supplier without long-lived feature branches:

1. **Extract a minimal abstraction seam** covering one caller slice's interactions with the legacy supplier.
2. **Migrate callers incrementally** until every caller invokes the supplier exclusively through the abstraction seam.
3. **Build the replacement behind the seam** implementing the same domain contract while trunk continues shipping.
4. **Shift traffic via toggle and parity checks** while keeping both implementations behind the seam.
5. **Retire the legacy supplier** (and optionally delete the transitional seam once no longer valuable).

- **Zero seam bypass:** Callers outside the seam and approved adapters must never import `replacement_module` directly while `abstraction_seam` is active, nor import both `legacy_module` and `replacement_module` side-by-side.

## 3. Parallel Change: Expand -> Migrate -> Contract (`EVO02`, `EVO03`)

Separate implementing a new contract from updating its consumers across three strict phases:

| Phase | Allowed Change | Required Guardrail |
|---|---|---|
| **Expand** | Add parallel methods, new fields, or optional parameters with defaults alongside legacy signatures. | Preserve every public function, class, method, `__init__`, positional slots (never demote positional params to keyword-only via `*` or `*args`), `kwonlyargs`, `*args`, and `**kwargs` (`EVO02`). |
| **Migrate** | Move callers incrementally to the expanded interface or seam while both paths stay green. | Keep `sunset_date` active and wire `rollback_switch` in production seam/adapter code (`EVO05`). |
| **Divert** | Shift live execution to the replacement behind the Strangler Fig edge seam. | Require both an existing in-repo `parity_test` file and `parity_verified: true` (`EVO06`). |
| **Contract** | Delete legacy signatures, modules, and transitional scaffolding. | Confirm zero active callers remain repo-wide outside approved adapter paths (`EVO03`) and parity proof holds (`EVO06`). |

## 4. Outside-In Strangler Fig & Transitional Decay (`EVO05`, `EVO06`)

- **Prove equivalence before diversion:** Before diverting traffic from legacy to replacement, run shadow or parallel-run parity tests comparing real inputs and outputs. Never self-attest `parity_verified: true` without an existing parity test file inside the repository.
- **Prevent zombie transitional layers:** Every active migration (`expand`, `migrate`, `divert`) must declare a concrete ISO `sunset_date` (`YYYY-MM-DD`) and a named `rollback_switch` wired in production code (not paper-only manifest metadata). Complete contraction or explicitly renew the sunset plan before the deadline lapses.
- **Verify via deterministic gate (`W5-AgentHarness`):**
  ```bash
  python3 -B scripts/check_migration_boundary.py --repo . --config migration_manifest.json --strict --json
  python3 -B scripts/check_migration_boundary.py --old-interface v1.py --new-interface v2.py --json
  ```
  Even under `--diff-only`, `EVO03`, `EVO05`, and `EVO06` remain repo- and manifest-wide so contracting a manifest never misses untouched callers or expired sunsets.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Migration Seam & Caller Auditor*.
- **Scope:** Maps all live legacy callers across the repository, audits seam compliance and signature diffs, and verifies shadow-parity evidence before approving `contract` deletion. Never holds write permissions to skip phases, delete callers silently, or weaken manifest fields.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `EVO01` Vendor/SDK Hexagonal boundary leak | `W2-Parity` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| `EVO02` Premature breaking signature change (`expand`/`migrate`/`divert`) | `W1-Contract` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| `EVO03` Active legacy callers remaining in `contract` (repo-wide) | `W2-Parity` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| `EVO04` Bypassed `abstraction_seam` or mixed legacy+replacement imports | `W2-Parity` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| `EVO05` Missing/past `sunset_date` or missing/unwired `rollback_switch` (manifest-wide) | `W2-Parity` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| `EVO06` Unverified `divert`/`contract` lacking in-repo `parity_test` + `parity_verified: true` | `W1-Contract` | [scripts/check_migration_boundary.py](scripts/check_migration_boundary.py) | YES |
| Incremental slice sizing, rollback rehearsal & seam deletion judgment | `W2-Parity` / `W3` | Prose (Sections 1–4) | — |
