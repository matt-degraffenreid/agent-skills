---
name: frontend-modular-architecture
description: >-
  Portable architectural guidelines and deterministic gate for modular frontend
  applications: Presentation-Domain Separation, Segregated DOM, Headless
  Component hook extraction, parallel SPA data fetching, Design Token-based UI
  architecture, Micro Frontend boundary isolation, and layered HTML template
  testing. Prevents network-in-presentation leaks, request waterfalls, raw
  style token bypasses, DOM leakage into domain logic, monolithic JSX
  components, and cross-MFE coupling. Use when designing, auditing, or
  refactoring React/TypeScript UI layers, design-token stylesheets, or micro
  frontends. Do not use for backend-only services, visual aesthetics polish, or
  general bundler configuration.
---

# Modular Frontend Architecture, Design Tokens & Micro Frontends

Treat frontend code as layered software engineering rather than component soup. Keep views declarative and thin, isolate state orchestration in Headless Components, eliminate request waterfalls, centralize visual decisions as data in Design Tokens, segregate DOM access away from domain models, and isolate Micro Frontend boundaries.

Read [references/frontend-modularity-tokens-and-mfe-guide.md](references/frontend-modularity-tokens-and-mfe-guide.md) for the eight grounded Martin Fowler architecture references, canonical `design-tokens.json` and `mfe_boundaries.json` schemas, and Before/After refactors. Run [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) to enforce rules `FMA01`–`FMA06` deterministically.

## 1. Layered Separation, Headless Components & Data Fetching (`FMA01`, `FMA02`, `FMA04`, `FMA05`)

- **Separate presentation from network transport (`FMA01`):** Keep UI presentation modules (`components/`, `views/`, `pages/`, `ui/`, `*View`/`*Page` JSX files) free of direct `fetch(...)` or `axios.*(...)` calls. Delegate HTTP transport, retries, and DTO mapping to dedicated network clients (`services/`, `api/`, `clients/`, `repositories/`) or data hooks (`hooks/use*`, `use*Query`).
- **Eliminate request waterfalls (`FMA02`):** Inside `useEffect` callbacks or `async` functions, launch independent remote requests concurrently via `Promise.all` (or prefetch ahead of navigation) instead of chaining independent `await` fetches in the same block or awaiting network calls inside `for`/`while` loops. Reserve sequential `await` chains strictly for genuine data dependencies.
- **Segregate DOM access from domain logic (`FMA04`):** Apply *Presentation Domain Separation* and *Segregated DOM*: forbid direct `document.querySelector*`, `getElementById`, `innerHTML`, `window.location`, or Web Storage calls inside pure `domain/`, `models/`, `logic/`, `state/`, `store/`, or `services/` modules. Encapsulate browser APIs in `dom/` or `adapters/` modules passing plain data.
- **Extract Headless Components (`FMA05`):** When a JSX component mixes markup with `> 4` raw React hooks (`useState`, `useEffect`, `useReducer`, `useMemo`, `useCallback`, `useRef`) or exceeds `150` lines with `>= 2` raw hooks, extract state machines, keyboard navigation, and side effects into a reusable custom hook (`hooks/use*.ts`) so behavior can be unit-tested independently of visual rendering.
- **Test-drive server-rendered HTML templates in three layers:** Verify sound HTML compilation (Level 1), query semantic structure and dynamic content via CSS selectors rather than brittle full-string equality (Level 2), and reserve browser automation for interactive CSS/JS behavior (Level 3).

## 2. Design Tokens & Micro Frontend Boundaries (`FMA03`, `FMA06`)

- **Enforce Design Tokens as single source of truth (`FMA03`):** Organize tokens across private **Option** (palette/scale), semantic **Decision**, and **Component** layers in `design-tokens.json`. Reference registered CSS custom properties (`var(--...)`) rather than hardcoded hex/RGB/HSL colors or raw `> 1px` spacing/font-size literals in governed stylesheets and inline JSX `style={{ ... }}` objects.
- **Keep Micro Frontends decoupled (`FMA06`):** Never import internal modules across MFE boundaries declared in `mfe_boundaries.json` (consume only curated `shared_packages` or declared `public_entry` mount points). Never write shared mutable state to `window.<key>` or `globalThis.<key>`; coordinate across micro frontends via URL routing or `window.dispatchEvent(new CustomEvent(...))`.
- **Weigh MFE and token adoption trade-offs honestly:** Prefer organic shared component extraction over premature "Foundation Platforms", isolate CSS per micro frontend (CSS Modules, BEM, or Shadow DOM), and weigh bundle payload duplication before splitting small teams.

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_frontend_architecture.py . --strict --json
python3 -B scripts/check_frontend_architecture.py src/ --tokens design-tokens.json --boundaries mfe_boundaries.json --diff-only --base-ref HEAD --strict --json
```

When `--tokens` or `--boundaries` are omitted, the tool auto-discovers `<path>/design-tokens.json` and `<path>/mfe_boundaries.json` cleanly (skipping governed stylesheet token checks when `design-tokens.json` is absent while still auditing inline JSX `style={{ ... }}`). Under `--diff-only`, source/style rules (`FMA01`–`FMA06`) scope to changed files and changed line spans (tracked plus untracked) while manifest validation stays active.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Frontend Modularity & Token Boundary Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Inspects React/TS modules, CSS/SCSS tokens, DOM adapter seams, and MFE boundaries to propose minimal Headless Component, parallel-fetch, and decoupling refactors. Holds zero write permissions to hardcode raw styles, mutate globals, or bypass MFE boundaries.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `FMA01` Direct `fetch`/`axios` network call inside UI presentation module | `W3-MonolithLifecycle` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| `FMA02` Sequential independent `await` request waterfall or loop `await` | `W3-MonolithLifecycle` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| `FMA03` Hardcoded color/px style literal or undefined `var(--token)` bypass | `W2-Parity` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| `FMA04` Direct DOM or browser global access inside pure domain/logic module | `W1-Contract` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| `FMA05` Monolithic JSX component exceeding hook or line+hook limits | `W3-MonolithLifecycle` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| `FMA06` Cross-MFE internal import or shared mutable `window`/`globalThis` write | `W1-Contract` | [scripts/check_frontend_architecture.py](scripts/check_frontend_architecture.py) | YES |
| Three-level HTML template TDD (soundness, CSS selectors, browser behavior) | `W5-AgentHarness` | Prose (Section 1) | — |
| Design-token layer scoping & MFE integration/payload trade-offs | `W3-MonolithLifecycle` | Prose (Section 2) | — |
