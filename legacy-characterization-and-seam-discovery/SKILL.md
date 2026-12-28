---
name: legacy-characterization-and-seam-discovery
description: >-
  Portable architectural guidelines and deterministic gate for brownfield
  archaeology, characterization testing, golden-master verification, and seam
  discovery before legacy refactoring. Avoids the "Tourist Trap" of blind
  rewrites by enforcing Research-Review-Wrap workflows, enabling-point seams,
  side-effect inventories, and hermetic characterization tests. Use when
  understanding opaque legacy modules, pinning existing behavior prior to
  modernization, extracting enabling points, or gating high-churn edits on
  monoliths. Do not use for greenfield scaffolding, routine formatting diffs,
  or contract-phase deletion after callers have already migrated.
---

# Legacy Characterization and Seam Discovery

Restore and modernize opaque legacy software like an archaeologist, not a tourist. Before refactoring fragile modules, gather primary evidence, pin live behavior with hermetic characterization tests and SHA-256 golden masters, expose minimal enabling-point seams, and displace capabilities in small verifiable slices.

Read [references/archaeology-characterization-and-seams.md](references/archaeology-characterization-and-seams.md) for the seven primary architecture references, manifest and golden-master JSON schemas, and Before/After Python seam refactors. Run [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) to enforce rules `LEG01`–`LEG06` deterministically.

## 1. Research -> Review -> Wrap Before Rebuild (`LEG01`, `LEG04`)

- **Reject the "Tourist" posture:** Treat optimistic AI-generated "clean rewrites" of legacy builds or modules as structural lies until verified against actual build artifacts, dependencies, and runtime behavior (*The Archaeologist's Copilot*).
- **Sequence modernization in four disciplined steps:**
  1. **Research (Multi-Lens Archaeology):** Triangulate source/AST structure, data lineage, UI/API touchpoints, and dead-code boundaries (*From Black Box to Blueprint*, *Legacy Modernization meets GenAI*).
  2. **Review (SME & Boundary Sign-Off):** Validate extracted behavior and defer insufficiently isolated slices before touching production code (*Research, Review, Rebuild*).
  3. **Wrap (Time Capsule & Characterization):** Pin existing behavior—including quirks—using in-repo `characterization_tests` and optional SHA-256 `golden_master` records (`LEG01`, `LEG03`).
  4. **Displace Incrementally:** Warm up with a simple, loosely coupled capability, minimize dependencies back to the monolith, and avoid simultaneous high-churn rewrites that exceed `max_rewrite_ratio` while `seams` are empty or characterization assertions are skipped/deleted (`LEG04`).

## 2. Enabling-Point Seams & Side-Effect Inventories (`LEG02`, `LEG05`)

- **Introduce seams before rewriting logic:** A legacy seam is a place where behavior can be altered without editing in that place, paired with an enabling point where callers or tests choose the implementation (*Legacy Seam*).
- **Break hardwired dependencies at public boundaries:** Never invoke `os.environ[...]`, `os.getenv`, DB connectors, HTTP clients, or subprocesses directly inside public legacy callables without exposing a seam-named enabling-point parameter (`http_client`, `db_conn`, `env`, `runner`, etc.) or `self.<collaborator>` injection (`LEG02`).
- **Inventory every external touchpoint:** Document every `file_write`, `http_request`, `subprocess`, `db_write`, and `global_state` side effect in `documented_side_effects` so coarse data/API/batch seams and hidden dependencies stay visible (*Uncovering the Seams in Mainframes*, `LEG05`).

## 3. Hermetic Characterization & Golden-Master Verification (`LEG03`, `LEG06`)

- **Pin golden baselines with cryptographic hashes:** Record valid ISO `verified_at` dates, non-empty `cases[]` with 64-hex SHA-256 `input_hash`/`output_hash` values, `drift_detected: false`, and live `baseline_file_sha256` checks (requiring explicit `reverified: true` after intentional baseline refresh) (`LEG03`).
- **Keep characterization tests strictly hermetic:** Isolate every filesystem write target under a local `TemporaryDirectory`/`tmp_path` variable (verified per write-target expression) and restore any environment, CWD, or module-global mutations via `patch.dict`, `monkeypatch`, `try...finally`, or `addCleanup` (`LEG06`).

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_legacy_seams.py --repo . --manifest legacy_manifest.json --strict --json
python3 -B scripts/check_legacy_seams.py --repo . --diff-only --base-ref HEAD --strict --json
```

When `--manifest` is omitted, the tool auto-discovers `<repo>/legacy_manifest.json` (running AST checks `LEG02` and `LEG06` when absent). Under `--diff-only`, manifest integrity (`LEG01`, `LEG03`) and rewrite-ratio checks (`LEG04`) remain active while AST rules (`LEG02`, `LEG05`, `LEG06`) scope to changed lines and untracked files.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Legacy Archaeologist & Seam Mapper* in an autonomous multi-station agentic developer loop.
- **Scope:** Inspects legacy modules, AST side-effect graphs, golden-master hashes, and diff churn to draft Research -> Review blueprints and minimal enabling-point seam proposals. Holds zero write permissions to rewrite legacy modules, skip characterization tests, or weaken manifest thresholds.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `LEG01` Missing/escaping legacy path or uncharacterized legacy/monolith edit | `W5-AgentHarness` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| `LEG02` Hardwired env/DB/HTTP/subprocess in public legacy callable lacking seam | `W3-MonolithLifecycle` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| `LEG03` Missing/escaping, malformed, drifted, or stale SHA-256 golden master | `W1-Contract` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| `LEG04` Tourist-Trap high-churn rewrite with empty seams or weakened baselines | `W5-AgentHarness` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| `LEG05` Undocumented side-effect touchpoints omitted from manifest inventory | `W2-Parity` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| `LEG06` Non-hermetic test mutating env, CWD, module globals, or unisolated files | `W3-MonolithLifecycle` | [scripts/check_legacy_seams.py](scripts/check_legacy_seams.py) | YES |
| Capability-slice ordering, SME blueprint sign-off & sticky-capability splitting | `W2-Parity` / `W3` | Prose (Sections 1–3) | — |
