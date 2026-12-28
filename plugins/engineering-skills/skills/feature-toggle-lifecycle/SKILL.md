---
name: feature-toggle-lifecycle
description: >-
  Portable architectural guidelines and deterministic gate for feature toggle
  governance, progressive release patterns (Keystone Interface, Dark Launching,
  Canary Release), Toggle Router decoupling, Strategy injection, and dual-state
  verification. Prevents flag debt, unregistered or retired flag references,
  domain-layer flag sprawl, combinatorial conditional nesting, and unsafe
  rollout defaults. Use when introducing, auditing, refactoring, or retiring
  feature flags or designing incremental rollouts. Do not use for static
  application configuration unrelated to runtime behavior switching, secret
  management, or general-purpose Python linting.
---

# Feature Toggle Lifecycle and Progressive Release

Feature toggles decouple deployment from release, but every active toggle is inventory with a carrying cost in abstraction, branching, and validation effort. Classify toggles honestly across longevity and dynamism, prefer simpler release seams when possible, isolate flag evaluation behind a Toggle Router or Strategy boundary, test both states, and expire transient flags proactively.

Read [references/feature-toggles-and-release-patterns.md](references/feature-toggles-and-release-patterns.md) for the four grounded Martin Fowler architecture references, canonical `toggles.json` schema, and Before/After Toggle Router refactors. Run [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) to enforce rules `FTG01`–`FTG06` deterministically.

## 1. Taxonomy, Carrying Cost & Progressive Release (`FTG01`, `FTG06`)

- **Classify across longevity and dynamism (`FTG06`):** Assign every toggle to one of four categories (*Feature Toggles*): **Release** (transient, static/low dynamism), **Experiment** (short-lived cohorting for A/B tests), **Ops** (fast-reconfiguring operational controls and long-lived Kill Switches), or **Permissioning** (long-lived per-request entitlements and internal "Champagne Brunch" access). Never classify permanent or `> 180`-day controls as `release` or `experiment`.
- **Enforce expiry and ownership as inventory controls (`FTG01`):** Require a unique `key`, accountable `owner`, valid `status` (`active`, `permanent`, `retired`), and strict `YYYY-MM-DD` `expires_on` on every non-retired `release` or `experiment` toggle. Treat expired toggles as CI "time bombs" and keep active WIP small.
- **Default to safe rollback (`FTG06`):** Follow the convention Off = existing/legacy behavior and On = new behavior. Require strict boolean `default_value` on every toggle; active `release` or `experiment` toggles defaulting to `true` require explicit `"rollback_safe": true`.
- **Prefer simpler release patterns when flags are unnecessary:** Use a **Keystone Interface** (integrate tested back-end slices on trunk and reveal the thin UI/API entrypoint last), **Dark Launching** (invoke new back-end paths invisibly under live load behind a kill switch), or **Canary Release** (incremental user-subset rollout with instant reroute rollback; never conflate minutes-to-hours canary regression checks with multi-day A/B experiments).

## 2. Decouple Toggle Points, Flatten Logic & Verify Both States (`FTG02`–`FTG05`)

- **Keep `toggles.json` as the single source of truth (`FTG02`):** Register every active flag key before referencing it in source code, and delete dead toggle points immediately once a flag is marked `retired`.
- **Keep domain logic flag-agnostic (`FTG03`):** Never scatter raw `os.environ`/`os.getenv` flag reads, vendor flag SDK imports, or module-global `FLAGS[...]` lookups inside domain modules. Centralize routing inside a dedicated **Toggle Router** / `FeatureDecisions` layer, apply **Inversion of Decision**, or inject a Strategy callable from a factory. Place per-request toggles at edge services whenever possible.
- **Eliminate combinatorial nesting (`FTG04`):** Avoid nested feature-flag conditionals (`depth >= 2` in `if` or `else:` blocks; mutually exclusive `elif` chains are exempt) and never combine `>= 3` distinct flags inside one `if` condition.
- **Verify ON and OFF states (`FTG05`):** Every active `release` or `experiment` toggle must prove both fallback (Off) and new (On) paths via verified in-repo `dual_state_tests` references or direct `(key, True)` + `(key, False)` test pairings.

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_feature_toggles.py . --today 2026-07-01 --strict --json
python3 -B scripts/check_feature_toggles.py . --manifest toggles.json --tests tests/ --diff-only --base-ref HEAD --strict --json
```

When `--manifest` is omitted, the tool auto-discovers `<path>/toggles.json` (running AST checks `FTG03`–`FTG04` cleanly when absent). Under `--diff-only`, AST rules (`FTG02`–`FTG04`) scope to changed files and changed line spans (tracked plus untracked) while manifest governance (`FTG01`, `FTG05`, `FTG06`) remains active.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Feature Toggle & Rollout Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Inspects `toggles.json`, Toggle Router and domain module seams, conditional nesting, and dual-state test coverage to propose minimal decoupling and retirement diffs. Holds zero write permissions to extend expiry dates, flip defaults or `rollback_safe`, or delete active flag checks.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `FTG01` Expired, missing-owner, duplicate, or invalid-status toggle entry | `W2-Parity` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| `FTG02` Unregistered or retired feature flag key referenced in code | `W1-Contract` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| `FTG03` Scattered raw env/SDK/global flag reads inside domain modules | `W3-MonolithLifecycle` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| `FTG04` Combinatorial nested flag conditionals or `>= 3`-flag `if` condition | `W3-MonolithLifecycle` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| `FTG05` Active release/experiment toggle missing dual-state (ON+OFF) tests | `W5-AgentHarness` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| `FTG06` Invalid category, inverted dates, long-lived transient flag, or unsafe default | `W2-Parity` | [scripts/check_feature_toggles.py](scripts/check_feature_toggles.py) | YES |
| Choosing Keystone Interface, Dark Launching, or Canary Release vs. A/B tests | `W3-MonolithLifecycle` | Prose (Section 1) | — |
| Static vs. dynamic configuration & operator metadata endpoint exposure | `W2-Parity` | Prose (Sections 1–2) | — |
