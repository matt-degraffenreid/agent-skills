# Frontend Modularity, Design Tokens & Micro Frontends Reference

Detailed architectural patterns, layered UI separation, Headless Components, SPA data-fetching concurrency, Design Token hierarchies, Micro Frontend boundary isolation, HTML template TDD levels, canonical `design-tokens.json` and `mfe_boundaries.json` schemas, Before/After refactors for `FMA01`–`FMA06`, CLI contract, and read-only sub-agent specification for the `frontend-modular-architecture` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in eight verified primary references:

- **Modularizing React Applications with Established UI Patterns** — Juntao QIU (16 February 2023): `https://martinfowler.com/articles/modularizing-react-apps.html`
- **Headless Component: a pattern for composing React UIs** — Juntao QIU (07 November 2023): `https://martinfowler.com/articles/headless-component.html`
- **Data Fetching Patterns in Single-Page Applications** — Juntao QIU (29 May 2024): `https://martinfowler.com/articles/data-fetch-spa.html`
- **Design Token-Based UI Architecture** — Andreas Kutschmann (12 December 2024): `https://martinfowler.com/articles/design-token-based-ui-architecture.html`
- **Test-Driving HTML Templates** — Matteo Vaccari (05 June 2024): `https://martinfowler.com/articles/tdd-html-templates.html`
- **Micro Frontends** — Cam Jackson (19 June 2019): `https://martinfowler.com/articles/micro-frontends.html`
- **Presentation Domain Separation** — Martin Fowler (9 October 2003): `https://martinfowler.com/bliki/PresentationDomainSeparation.html`
- **Segregated DOM** — Martin Fowler (16 January 2014): `https://martinfowler.com/bliki/SegregatedDOM.html`

## 2. Layered Frontend Separation & Headless Components

### Presentation Domain Separation & Segregated DOM
Martin Fowler's **Presentation Domain Separation** emphasizes a logical separation (not merely a client/server split) between UI presentation code and domain logic: UI code is harder to test, requires different skills, and should never own business rules. **Segregated DOM** extends this principle to browser code so applications do not decay into unstructured DOM soup: isolate every `document.querySelector`, `getElementById`, `innerHTML`, and `window.*` interaction inside dedicated DOM adapter objects (`dom/`, `adapters/`, `browser/`) that exchange plain data structures with DOM-agnostic controllers and domain models (`FMA04`).

### Layered React Architecture
As Juntao QIU argues in *Modularizing React Applications with Established UI Patterns*, React is a view library, not a license to collapse networking, domain calculations, and rendering into monolithic components. Organize non-trivial frontends along **Presentation -> Domain -> Data** layers:
- **View / Presentation layer (`components/`, `views/`, `pages/`, `ui/`):** Thin declarative components receiving typed props and emitting callbacks. Never call `fetch(...)` or `axios.*(...)` directly inside presentation components (`FMA01`).
- **Headless Component / Hook layer (`hooks/use*.ts`):** Extracts non-visual state machines, keyboard navigation, accessibility state, and async coordination into custom hooks (the modern React realization of Fowler's *Presentation Model* / MVVM *View-Model*, as explored in *Headless Component*). Separating the component's "brain" from its visual JSX enables unit testing without DOM scaffolding and reuse across multiple visual skins (`FMA05`).
- **Domain / Model layer (`domain/`, `models/`, `logic/`, `state/`):** Pure TypeScript/JavaScript classes and functions encapsulating business rules, polymorphism, and data transformations with zero React or DOM imports (`FMA04`).
- **Network Client / Data layer (`services/`, `api/`, `clients/`, `repositories/`):** Encapsulates HTTP transport, retries, serialization, and mapping from remote DTOs into domain models.

## 3. SPA Data Fetching Patterns & Waterfall Elimination

Juntao QIU's *Data Fetching Patterns in Single-Page Applications* identifies five complementary patterns for responsive UIs:

| Pattern | Mechanism | Primary Trade-Off |
|---|---|---|
| **Asynchronous State Handler** | Wrap remote queries in a reusable hook returning `{ loading, error, data }` meta-state. | Centralizes loading/error boilerplate; pairs cleanly with a dedicated network client. |
| **Parallel Data Fetching** | Initiate independent queries concurrently (`Promise.all`) near the parent/root boundary so total latency equals the slowest single call instead of the sum (`FMA02`). | Requires explicit error handling (`Promise.all` rejects on first failure; use `Promise.allSettled` when partial data is acceptable). |
| **Fallback Markup** | Declare loading placeholders in markup (e.g., React `Suspense` boundaries) so shells paint immediately. | Choose boundary granularity carefully to avoid jarring pop-in cascades. |
| **Code Splitting** | Split non-critical routes/widgets via dynamic `import()` so initial bundles remain lean. | Adds chunk-loading latency if over-fragmented without prefetching. |
| **Prefetching** | Trigger data or chunk fetches ahead of navigation (on hover, route intent, or parent mount). | Trades modest speculative bandwidth for near-instant perceived transitions. |

**Eliminating Request Waterfalls (`FMA02`):** Sequential independent `await fetch(...)` / `await axios.*(...)` / `await api.*(...)` calls inside the same `useEffect` or `async` block — or `await` network calls inside `for`/`while` loops — serialize round-trips unnecessarily. Reserve sequential `await` chains strictly for genuine data dependencies where the second request consumes an identifier bound by the first (e.g., `const { accountId } = await fetchUser(); await fetchOrders(accountId)`).

## 4. Design Token-Based UI Architecture

In *Design Token-Based UI Architecture*, Andreas Kutschmann defines design tokens as **fundamental design decisions represented as data** serving as a single source of truth shared between design and engineering through automated transformation pipelines (W3C Design Tokens format -> CSS custom properties, iOS/Android constants).

### Three-Layer Token Hierarchy
1. **Option Tokens (Primitive / Base / Foundation):** Raw palette values, spacing scales, and font families (e.g., `color.options.blue-600`). Keep option tokens private to token stylesheets so palette refactors remain non-breaking.
2. **Decision Tokens (Semantic / System):** Contextual intent referencing option tokens (e.g., `--color-surface`, `--color-text-default`, `--color-accent`). Application stylesheets should consume semantic decision tokens (`var(--...)`) rather than raw hex/RGB colors or arbitrary pixel literals (`FMA03`).
3. **Component Tokens:** Scoped bindings mapping decision tokens onto specific UI controls (e.g., `--button-primary-bg`) when components need independent theming overrides.

**Adoption Trade-Offs:** Design tokens shine in multi-platform, multi-application, or frequently re-themed products. Small single-app prototypes with rare visual updates may not justify full automated token pipelines; when `design-tokens.json` is absent, `check_frontend_architecture.py` skips stylesheet token checks while still flagging hardcoded inline JSX `style={{ ... }}` magic values.

## 5. Micro Frontends & Server-Rendered HTML Template TDD

### Micro Frontends Boundaries (`FMA06`)
Cam Jackson's *Micro Frontends* decomposes large frontend monoliths into vertical slices owned end-to-end by autonomous full-stack teams (often paired with a dedicated **Backend for Frontend (BFF)** per micro frontend) for incremental upgrades, decoupled codebases, and independent deployments. Key architectural guardrails:
- **Integration Approaches:** Prefer server-side template composition or runtime composition (JavaScript entrypoints, Web Components, or iframes) over build-time npm coupling that forces lockstep releases.
- **No Internal Cross-MFE Imports (`FMA06`):** One micro frontend must never import internal modules of another micro frontend. Consume only explicitly curated `shared_packages` (evolving organically from real reuse, never a premature "Foundation Platform") or declared `public_entry` mount contracts.
- **Minimal Cross-Application Communication (`FMA06`):** Never couple micro frontends through mutable globals (`window.sharedState = ...` or `globalThis.* = ...`). Pass parameters through URL / client-side routing or decoupled browser `CustomEvent` dispatch (`window.dispatchEvent(new CustomEvent(...))`).
- **Styling Isolation & Downsides:** Scope CSS via BEM, CSS Modules, or Shadow DOM so global rules do not collide across teams, and actively monitor bundle payload duplication, environment parity, and governance overhead.

### Test-Driving HTML Templates (3-Level Pyramid)
When rendering server-side HTML templates (including HTMX/Turbo-enhanced UIs), Matteo Vaccari's *Test-Driving HTML Templates* recommends a fast, layered feedback loop rather than brittle full-string equality or exclusively slow E2E suites:
- **Level 1 (Sound HTML):** Fast unit tests compiling templates and parsing output to catch malformed tags/nesting immediately.
- **Level 2 (HTML Structure & Content):** Data-driven server-side unit tests querying rendered markup with **CSS selectors** (verifying semantic structure and dynamic content while ignoring incidental whitespace/styling churn).
- **Level 3 (HTML Behavior):** Targeted browser tests (e.g., Playwright) strictly for interactive client behavior combining HTML, CSS, and JavaScript.

## 6. Canonical Manifest Schemas

The CLI auto-discovers `<path>/design-tokens.json` and `<path>/mfe_boundaries.json` when omitted, and accepts explicit paths via `--tokens` and `--boundaries`.

### 6.1 `design-tokens.json` (Flat and/or Nested W3C Design Tokens)
```json
{
  "tokens": {
    "--space-4": "16px",
    "--font-size-body": "14px"
  },
  "color": {
    "$type": "color",
    "primary": {
      "$value": "#0055cc",
      "$description": "Primary interactive accent color"
    },
    "surface": {
      "$value": "#f8fafc"
    }
  }
}
```
Nested W3C `$value` token groups flatten deterministically to CSS custom properties (`color.primary` -> `--color-primary`, `color.surface` -> `--color-surface`) while ignoring `$type`, `$description`, and other `$`-prefixed metadata keys.

### 6.2 `mfe_boundaries.json`
```json
{
  "micro_frontends": {
    "catalog": {
      "path": "apps/catalog",
      "public_entry": "apps/catalog/src/index.ts"
    },
    "checkout": {
      "path": "apps/checkout",
      "public_entry": "src/index.ts"
    }
  },
  "shared_packages": [
    "@acme/design-system",
    "packages/shared"
  ]
}
```
- `micro_frontends` (required `dict`): Maps each MFE name to a relative `path` directory (no absolute paths or `..` traversal) and optional `public_entry` entrypoint file.
- `shared_packages` (optional `list[str]`): Allowed shared package names (`@acme/design-system`) or relative shared directories/globs (`packages/shared`).

## 7. Concrete Before/After Refactors (`FMA01`–`FMA06`)

### 7.1 Network-in-Presentation Leak (`FMA01`)
**Before (Fails `FMA01` — Direct `fetch` in `src/components/PaymentView.tsx`):**
```tsx
export function PaymentView() {
  const [methods, setMethods] = useState([]);
  useEffect(() => {
    fetch("https://api.example.com/payment-methods")
      .then((res) => res.json())
      .then(setMethods);
  }, []);
  return <ul>{methods.map((m) => <li key={m.id}>{m.label}</li>)}</ul>;
}
```
**After (Passes `FMA01` — Dedicated Network Client + Hook):**
```ts
// src/services/paymentClient.ts
export async function fetchPaymentMethods() {
  const response = await fetch("https://api.example.com/payment-methods");
  return response.json();
}
// src/hooks/usePaymentMethods.ts -> calls fetchPaymentMethods()
// src/components/PaymentView.tsx -> consumes usePaymentMethods()
```

### 7.2 Request-Waterfall Anti-Pattern (`FMA02`)
**Before (Fails `FMA02` — Sequential Independent Awaits & Loop Await):**
```ts
export async function loadDashboard(ids: string[]) {
  const user = await fetch("https://api.example.com/user");
  const friends = await fetch("https://api.example.com/friends");
  for (const id of ids) {
    await fetch(`https://api.example.com/items/${id}`);
  }
  return { user, friends };
}
```
**After (Passes `FMA02` — Parallel `Promise.all` & Batched Fetch):**
```ts
export async function loadDashboard(ids: string[]) {
  const [user, friends, items] = await Promise.all([
    fetch("https://api.example.com/user"),
    fetch("https://api.example.com/friends"),
    fetch(`https://api.example.com/items?ids=${ids.join(",")}`),
  ]);
  return { user, friends, items };
}
```

### 7.3 Design Token Bypass (`FMA03`)
**Before (Fails `FMA03` — Raw Hex/Pixel Values & Undefined Token):**
```css
.checkout-card {
  color: #112233;
  padding: 24px;
  border-color: var(--color-nonexistent);
}
```
**After (Passes `FMA03` — Registered Semantic Design Tokens):**
```css
.checkout-card {
  color: var(--color-primary);
  padding: var(--space-4);
  border: 1px solid var(--color-surface);
}
```
CSS ID selectors (`#bad`, `#facade`), `@media` breakpoints, `0px`/`1px` borders, and `:root` token declarations never false-trigger `FMA03`.

### 7.4 Segregated DOM / Presentation-Domain Separation Breach (`FMA04`)
**Before (Fails `FMA04` — Direct DOM Query Inside `src/domain/filterCatalog.ts`):**
```ts
export function getVisibleGames(games: Game[]): Game[] {
  const box = document.getElementById("euro-only") as HTMLInputElement | null;
  return box?.checked ? games.filter((g) => g.category === "euro") : games;
}
```
**After (Passes `FMA04` — Pure Domain Function + Segregated DOM Adapter):**
```ts
// src/domain/filterCatalog.ts
export function getVisibleGames(games: Game[], euroOnly: boolean): Game[] {
  return euroOnly ? games.filter((g) => g.category === "euro") : games;
}
// src/dom/filterPanelAdapter.ts reads document.getElementById("euro-only")
```
Guarded optional-chaining or `globalThis` forms (`window?.location?.href`, `document?.querySelector`, `globalThis?.document?.body`, `el?.innerHTML`) inside domain modules are equally flagged by `FMA04`.

### 7.5 Monolithic UI Component Missing Headless Extraction (`FMA05`)
**Before (Fails `FMA05` — 5+ Raw Hooks Intertwined with JSX in `src/components/Dropdown.tsx`):**
```tsx
export function Dropdown({ items }: { items: string[] }) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  useEffect(() => { /* keyboard & outside-click listeners */ }, [open]);
  return <div ref={containerRef}><button onClick={() => setOpen(!open)}>{selected}</button></div>;
}
```
**After (Passes `FMA05` — Headless Component Hook `src/hooks/useDropdown.ts` + Thin JSX View):**
```tsx
// src/components/Dropdown.tsx
export function Dropdown({ items }: { items: string[] }) {
  const { isOpen, selected, toggle, containerRef } = useDropdown(items);
  return (
    <div ref={containerRef}>
      <button onClick={toggle}>{selected ?? "Select"}</button>
      {isOpen && <ul>{items.map((item) => <li key={item}>{item}</li>)}</ul>}
    </div>
  );
}
```

### 7.6 Micro Frontend Coupling Violation (`FMA06`)
**Before (Fails `FMA06` — Cross-MFE Internal Import & Global Window Mutation):**
```ts
// apps/catalog/src/AddToCart.ts
import { internalStore } from "../../checkout/src/internal/store";
window.sharedCartCount = internalStore.items.length;
```
**After (Passes `FMA06` — Shared Contract Package & CustomEvent Dispatch):**
```ts
// apps/catalog/src/AddToCart.ts
import type { CartAddedDetail } from "@acme/design-system";

export function notifyItemAdded(detail: CartAddedDetail): void {
  window.dispatchEvent(new CustomEvent("cart:item-added", { detail }));
}
```
Both dot (`window.sharedState = ...`) and bracket (`window["__MFE_CART__"] = ...`, `globalThis['sharedBus'] = ...`) global writes fail `FMA06` with the exact key preserved in diagnostics, whereas equality checks (`===`/`==`) and `CustomEvent` dispatch pass cleanly.

## 8. Deterministic CLI Contract (`check_frontend_architecture.py`)

```bash
# Full repository audit (auto-discovers design-tokens.json and mfe_boundaries.json)
python3 -B scripts/check_frontend_architecture.py . --strict --json

# Explicit manifests and custom Headless Component thresholds
python3 -B scripts/check_frontend_architecture.py src/ \
  --tokens design-tokens.json \
  --boundaries mfe_boundaries.json \
  --max-component-hooks 4 \
  --max-component-lines 150 \
  --json

# Diff-scoped source/style checks (tracked + untracked)
python3 -B scripts/check_frontend_architecture.py . --diff-only --base-ref HEAD --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more rule violations (`FMA01`–`FMA06`), emitted as sorted 6-key findings (`severity`, `code`, `wall`, `path`, `message`, `instruction`).
- **Exit `2`:** Fail-closed operational, threshold (`<= 0`), manifest schema, JSON/UTF-8, symlink-escape, invalid `--base-ref`, or non-git `--diff-only` error (valid JSON on `stdout` whenever `--json` is passed).

## 9. Read-Only Sub-Agent Specification

- **Persona:** *Frontend Modularity & Token Boundary Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Inspect TypeScript/JavaScript/JSX/CSS/SCSS modules, `design-tokens.json`, and `mfe_boundaries.json`; execute `check_frontend_architecture.py` read-only and propose minimal Headless Component, parallel-fetch, token-adoption, Segregated DOM, and MFE-decoupling diffs.
- **Hard Boundary:** Zero write permissions to hardcode raw styles, bypass `mfe_boundaries.json` public entries, mutate `window`/`globalThis` globals, or weaken component complexity thresholds.
