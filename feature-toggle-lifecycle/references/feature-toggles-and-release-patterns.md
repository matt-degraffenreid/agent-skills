# Feature Toggles & Progressive Release Patterns Reference

Detailed governance taxonomy, progressive release patterns, Toggle Router / Strategy decoupling refactors, canonical `toggles.json` registry schema, Before/After fixes for `FTG01`–`FTG06`, CLI contract, and read-only sub-agent specification for the `feature-toggle-lifecycle` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in four verified primary references:

- **Feature Toggles (aka Feature Flags)** — Pete Hodgson (09 October 2017; originally published February 2016): `https://martinfowler.com/articles/feature-toggles.html`
- **Dark Launching** — Martin Fowler (29 April 2020): `https://martinfowler.com/bliki/DarkLaunching.html`
- **Keystone Interface** — Martin Fowler (29 April 2020): `https://martinfowler.com/bliki/KeystoneInterface.html`
- **Canary Release** — Danilo Sato (25 June 2014): `https://martinfowler.com/bliki/CanaryRelease.html`

## 2. Toggle Taxonomy: Dynamism vs. Longevity

Lumping all feature flags into one management bucket causes operational incidents and unbounded technical debt (*Feature Toggles*). Categorize every toggle across **longevity** (transient vs. long-lived) and **dynamism** (static per deployment vs. dynamic per request / rapid reconfiguration):

| Category | Longevity | Dynamism | Primary Purpose & Governance |
|---|---|---|---|
| **Release Toggle** (`release`) | Transient (days to weeks; hard ceiling `<= 180` days) | Static / low (per deployment or coarse rollout) | Decouple code deployment from feature release on trunk; ship latent in-progress code without long-lived feature branches. Must carry an owner, `expires_on`, and removal task. |
| **Experiment Toggle** (`experiment`) | Short-lived (hours to weeks; `<= 180` days) | High (per-request consistent user cohorting) | Run multivariate or A/B hypotheses comparing aggregate cohort metrics. Keep stable only long enough for statistical significance; longer lifetimes invalidate results as other code changes land. |
| **Ops Toggle** (`ops`) | Mostly short-lived during rollout; select long-lived "Kill Switches" | Fast dynamic reconfiguration (without redeploy) | Control operational risk and degrade expensive non-vital features under heavy load (a manually managed Circuit Breaker). Never block an outage mitigation on a full release pipeline. |
| **Permissioning Toggle** (`permission`) | Long-lived (months to years) | High (per-request user/entitlement context) | Change product experience for specific user groups (paid tiers, alpha/beta access, or internal dogfooding — "Champagne Brunch"). Requires maintainable DI/Strategy seams rather than scattered conditionals. |

### Managing the Carrying Cost of Toggles
Feature flags are cheap to create and expensive to keep: each active flag introduces abstraction overhead, branching complexity, and dual-path validation work. Pete Hodgson cites Knight Capital Group's $460 million failure as a warning against unmanaged toggle inventory. Treat flags as **inventory with a carrying cost**:
- Store base configuration in version-controlled structured files (`toggles.json`) with human-readable descriptions, owners, creation dates, and expiration dates.
- Enforce expiration dates as automated CI "time bombs" (`FTG01`) and bound total active toggle WIP so teams retire old flags before adding new ones.
- Expose live runtime toggle state through an operator metadata endpoint so engineers can confirm which codepaths are active in any environment.
- Follow the toggle-state convention **Off = existing/legacy behavior**, **On = new/future behavior** (`default_value: false` for active release/experiment flags unless rollback safety is explicitly verified, `FTG06`).

## 3. Progressive Release Patterns Beyond Flags

Choose the simplest mechanism that safely decouples deployment from user exposure:

1. **Keystone Interface (*Martin Fowler*):** Build and integrate back-end logic across multiple production releases while holding back the thin visible UI or API entrypoint (the "keystone" — e.g., a checkbox, link, or menu item) until the capability is ready. Verify latent code via unit tests, subcutaneous tests, and Humble Objects. Even when a flag is still required, thinking of a keystone pushes the Toggle Point to the edge/UI layer rather than scattering checks across core services.
2. **Dark Launching (*Martin Fowler*):** Before adding the visible keystone, invoke the new or re-implemented back-end path on live user traffic without rendering its results to users. Use dark launching to measure production latency/load impact or compare old-vs-new algorithm outputs in parallel, backed by an Ops/Release toggle as an instant kill switch. Unlike Canary Release, dark launching fits work that enhances existing flows rather than capabilities requiring user choice.
3. **Canary Release (*Danilo Sato*):** Deploy a new software version to a small subset of infrastructure and route a small user cohort (random sample, internal employees, geographic region, or single brand) before full rollout. Canary release is an application of Parallel Change (expand-migrate-contract) with instant rollback by rerouting traffic back to the previous version. **Do not conflate Canary Release with A/B testing:** a canary validates operational/business regressions in minutes to hours (a "cluster immune system"), whereas an A/B experiment runs for days to establish statistical hypothesis significance.

## 4. Implementation Techniques: Decoupling Toggle Points

- **Separate Toggle Points from Toggle Routers:** A **Toggle Point** (where code chooses a path) should never hardcode magic flag keys, raw environment reads, or vendor SDKs (`FTG03`). Wrap routing in a domain-semantic **Toggle Router** / `FeatureDecisions` layer so scope changes (e.g., narrowing a broad release flag to a single sub-feature or user cohort) stay localized in one place.
- **Inversion of Decision:** Inject pre-evaluated boolean decision configs into domain services at construction time so domain logic has zero import dependency on the feature-flagging system.
- **Avoiding Conditionals (Strategy Pattern):** For long-lived or multi-point toggles, eliminate `if/else` checks inside domain modules altogether by injecting a callable or Strategy object from a `FeatureAwareFactory` (passing an identity/legacy strategy when disabled).
- **Placement:** Keep per-request toggles (`experiment`, `permission`, UI exposure) at edge services where Toggle Context is available; place core technical toggles inside the owning service only when encapsulating internal implementation swaps.
- **Prefer Static Configuration When Possible:** Source-controlled static configuration travels through the same Continuous Delivery pipeline as code, giving repeatable builds and lower validation overhead. Reserve dynamic reconfiguration for toggles that genuinely require it (such as Ops kill switches).
- **Avoid Combinatorial Test Explosions:** Validate both the expected production configuration (intended toggles On) and fallback configuration (intended toggles Off) (`FTG05`), and forbid nested flag conditionals or `>= 3` flags combined in one branch (`FTG04`).

## 5. Canonical `toggles.json` Registry Schema

The CLI auto-discovers `<path>/toggles.json` when `--manifest` is omitted and accepts any explicit path via `--manifest`.

```json
{
  "router_paths": ["src/toggles/**", "src/wiring/**"],
  "domain_paths": ["src/domain/**", "src/services/**"],
  "toggles": [
    {
      "key": "enhanced-spline-reticulation",
      "category": "release",
      "owner": "simulation-team@example.com",
      "status": "active",
      "created_on": "2026-06-15",
      "expires_on": "2026-07-31",
      "default_value": false,
      "rollback_safe": true,
      "dual_state_tests": [
        "tests/test_spline.py::test_spline_toggle_states"
      ]
    },
    {
      "key": "degrade-recommendations",
      "category": "ops",
      "owner": "site-reliability@example.com",
      "status": "permanent",
      "permanent": true,
      "default_value": false
    }
  ]
}
```

### Field Constraints
- `router_paths` / `domain_paths` (optional `list[str]`): Relative directory prefixes or POSIX globs overriding or extending default `FTG03` module classification.
- `toggles` (required `list[dict]`): Single source of truth for all toggle keys.
  - `key` (required unique non-empty `str`): Canonical flag identifier (`FTG01`, `FTG02`).
  - `category` (required enum): `"release"`, `"experiment"`, `"ops"`, or `"permission"` (`FTG06`).
  - `owner` (required non-empty `str`): Accountable team or contact (`FTG01`).
  - `status` (optional enum, default `"active"`): `"active"`, `"permanent"`, or `"retired"` (`FTG01`).
  - `created_on` (optional strict `YYYY-MM-DD`): Creation date for lifetime and date-inversion checks (`FTG01`, `FTG06`).
  - `expires_on` (required strict `YYYY-MM-DD` for non-retired `release`/`experiment`): Expiry ceiling; must be `>= --today` (`FTG01`) and within `180` days for transient categories (`FTG06`).
  - `default_value` (required strict `bool`): Safe fallback state; active `release`/`experiment` toggles setting `true` require explicit `"rollback_safe": true` (`FTG06`).
  - `permanent` (optional strict `bool`): Forbidden as `true` on `release`/`experiment` categories (`FTG06`).
  - `dual_state_tests` (optional `list[str]`): Repo-relative test references (`file.py`, `file.py::func`, or `file.py::Class::method`) verifying ON and OFF states (`FTG05`).

## 6. Concrete Before/After Refactors (`FTG01`–`FTG06`)

### 6.1 Expired or Unowned Toggle (`FTG01`)
**Before (Fails `FTG01` — Expired against `--today 2026-07-01` and Missing Owner):**
```json
{
  "toggles": [
    {
      "key": "rush-checkout",
      "category": "release",
      "expires_on": "2026-06-01",
      "default_value": false
    }
  ]
}
```
**After (Passes `FTG01`):** Assign `"owner": "checkout-team@example.com"`, retire the expired toggle after removing its codepoints (or set an approved `expires_on >= today` within 180 days).

### 6.2 Unregistered or Retired Flag Key in Code (`FTG02`)
**Before (Fails `FTG02` — Key Absent from `toggles.json` or Marked `retired`):**
```python
def select_engine(router):
    if router.is_enabled("legacy-tax-v1"):  # retired or unregistered
        return run_v1()
    return run_v2()
```
**After (Passes `FTG02`):** Register active keys in `toggles.json` before referencing them, and delete dead toggle points for `retired` keys.

### 6.3 Decoupling Domain Logic via Toggle Router & Strategy (`FTG03`)
**Before (Fails `FTG03` — Raw Env Read & Global Flag Lookup in `src/domain/invoice.py`):**
```python
import os

def build_invoice_email(invoice: dict[str, str]) -> str:
    body = f"Invoice {invoice['id']}"
    if os.getenv("FEATURE_ORDER_CANCEL") == "1":
        return body + "\nCancel link: https://example.com/cancel"
    return body
```
**After (Passes `FTG03` — Strategy Injection in `src/domain/invoice.py` + Wiring in `src/wiring/toggle_router.py`):**
```python
# src/domain/invoice.py
from collections.abc import Callable

def identity_enhancer(body: str) -> str:
    return body

def add_cancel_link(body: str) -> str:
    return body + "\nCancel link: https://example.com/cancel"

def build_invoice_email(
    invoice: dict[str, str],
    enhancer: Callable[[str], str] = identity_enhancer,
) -> str:
    return enhancer(f"Invoice {invoice['id']}")

# src/wiring/toggle_router.py
def create_invoice_enhancer(router) -> Callable[[str], str]:
    if router.is_enabled("invoice-cancel-link"):
        return add_cancel_link
    return identity_enhancer
```

### 6.4 Eliminating Combinatorial Flag Nesting (`FTG04`)
**Before (Fails `FTG04` — Nested Flag Conditionals):**
```python
def quote_shipping(router, order):
    if router.is_enabled("fast-shipping"):
        if router.is_enabled("carrier-v2"):
            return quote_fast_v2(order)
    return quote_standard(order)
```
**After (Passes `FTG04` — Single Domain-Semantic Router Decision):**
```python
def quote_shipping(strategy, order):
    return strategy(order)
```
Mutually exclusive `elif` chains (`if is_enabled("v3"): ... elif is_enabled("v2"): ...`) are exempt, while explicit `else:\n    if ...:` nesting and single `if` conditions reading `>= 3` distinct flags fail `FTG04`.

### 6.5 Dual-State Verification for Active Release/Experiment Toggles (`FTG05`)
**Before (Fails `FTG05` — Only ON Path Exercised):**
```python
def test_rush_shipping_on():
    router = ToggleRouter({"rush-shipping": True})
    assert router.is_enabled("rush-shipping") is True
```
**After (Passes `FTG05` — Both ON and OFF States Directly Paired with Key):**
```python
def test_rush_shipping_both_states():
    for enabled in (True, False):
        router = ToggleRouter({"rush-shipping": enabled})
        assert router.is_enabled("rush-shipping") is enabled
```

### 6.6 Category & Default Safety Misclassification (`FTG06`)
**Before (Fails `FTG06` — Long-Lived Release Flag & Unsafe Default):**
```json
{
  "key": "premium-search",
  "category": "release",
  "owner": "search-team@example.com",
  "status": "permanent",
  "default_value": true
}
```
**After (Passes `FTG06`):** Reclassify long-lived entitlements as `"category": "permission"` (or kill switches as `"category": "ops"`), and default active `release`/`experiment` toggles to `"default_value": false` unless `"rollback_safe": true` is explicitly declared.

## 7. Deterministic CLI Contract (`check_feature_toggles.py`)

```bash
# Full repository audit with deterministic --today reference date
python3 -B scripts/check_feature_toggles.py . --today 2026-07-01 --strict --json

# Explicit manifest and tests directory
python3 -B scripts/check_feature_toggles.py src/ --manifest toggles.json --tests tests/ --today 2026-07-01 --json

# Diff-scoped AST checks (FTG02-FTG04) + manifest-wide governance (FTG01, FTG05, FTG06)
python3 -B scripts/check_feature_toggles.py . --diff-only --base-ref HEAD --today 2026-07-01 --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more rule violations (`FTG01`–`FTG06`), emitted as 6-key findings (`severity`, `code`, `wall`, `path`, `message`, `instruction`).
- **Exit `2`:** Fail-closed operational, date, schema, syntax, symlink-escape, or non-git `--diff-only` error (valid JSON on `stdout` whenever `--json` is passed).

## 8. Read-Only Sub-Agent Specification

- **Persona:** *Feature Toggle & Rollout Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Read `toggles.json`, AST diffs, router/domain module boundaries, and test suites; run `check_feature_toggles.py` read-only and report findings with minimal Toggle Router / Strategy refactor plans.
- **Hard Boundary:** Zero write permissions to extend `expires_on`, flip `default_value` or `rollback_safe`, delete active flag checks, or silence dual-state tests.
