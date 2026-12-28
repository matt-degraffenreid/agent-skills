---
name: ux-and-docs
description: 'Conditional UX, Accessibility (a11y), Angular Material 3 (M3), CLI ergonomics, and Docs-as-Code skill for frontend, contract, and documentation shards. Enforces 4-file component quads, Atomic Design import boundaries, WCAG AA contrast, safe DOM/iframe messaging, non-clobbering CLI flags, executable 2-page runbooks with env/command parity, and the local Laws of UX reference.'
---

# Autonomous SDLC — UX & Docs-as-Code (`ux-and-docs`)

Load on any shard touching frontend assets (`.ts`, `.tsx`, `.js`, `.jsx`, `.css`, `.scss`, `.html`, `.ng.html`, `.toml` contracts), CLI scripts, or docs (`.md`, `.txt`).

## 1. Angular Material 3 (M3) & Atomic Design Boundaries
- **4-File Component Quads:** Every `@Component(` file under `frontend/src/app/` must ship as a 4-file quad (`.ts`, `.ng.html`, `.scss`, `.spec.ts`) with zero inline templates/styles and zero non-`.ng.html` templates under `app/`.
- **Strict Layer DAG:** Keep `ui/atoms/` and `ui/molecules/` pure/presentational (`props` in, semantic outputs out). Pure `ui/` components must never import `core/services/`, `core/selectors/`, `features/`, `@org/ui-kit/core`, or `MatDialog`/`MatDialogRef`/`MAT_DIALOG_DATA`. Keep TypeScript imports acyclic.
- **Material 3 Tokens Only:** Style with `--mat-sys-*`, `mat.theme`, and `:root[data-theme='dark']`. Never use `--vscode-`, `::ng-deep`, `!important`, or negative-margin layout hacks.

## 2. Accessibility, Contrast & Theme Cascade Safety
- **Accessible Selectors:** Query UI elements by ARIA role and visible label (`getByRole('button', {name: 'Submit'})`), never brittle CSS classes (`querySelector('.btn-...')`) in UI tests.
- **a11y & i18n by Default:** Enforce keyboard focus indicators, ARIA landmarks, and `>= 4.5:1` WCAG AA contrast across both light and dark themes; never hardcode user-facing copy or locale formats inside business logic.
- **Theme Specificity Guard:** Any `html[data-theme]` / `[data-theme]` rule for interactive states (`.selected`, `:hover`) must exclude terminal validation/disabled states (`:not(.correct):not(.incorrect):not(.disabled)`) so theme overrides never mask graded or disabled states.
- **Design Inspection:** Inspect local `docs/DESIGN.md`, `docs/EXPERIENCE.md`, and `docs/design/` screenshots first; use Figma/Stitch tools read-only and never hardcode expiring `figma.com/api/mcp/asset/...` URLs.

## 3. Frontend Security, Iframe Bridges & CLI Ergonomics
- **Zero Unsafe DOM Sinks:** Never write `.innerHTML`, `.outerHTML`, `insertAdjacentHTML`, `document.write()`, `bypassSecurityTrust*`, `eval()`, `onload=`, `prompt()`, `alert()`, `confirm()`, or unguarded `localStorage` inside frontend/iframe code.
- **Bounded Iframe Messaging:** Validate and clamp finite numeric `postMessage` heights (e.g., `[400, 40000]`, never raw `e.data.h + 20`), never echo theme messages back inside resize handlers (verify message counts settle `<= 3` over `1000ms` fake timers), and reset monotonic sequence counters only on session/attempt ID rotation—never on lease/nonce renewal.
- **Non-Clobbering Optional CLI Flags:** For optional boolean `parseArgs` flags resolved via `??` over persisted config (`setup.json`), pass `values['flag'] ? true : undefined`—never `Boolean(values['flag'])` or `!!values['flag']`, which coerce omitted flags to `false`.
- **Hermetic UI Tests:** Never assume gitignored worktree directories (`output/`, `node_modules/`) exist; support env-var or temp-dir fixture fallbacks.

## 4. Docs-as-Code & 2-Page Service Runbooks
- **Executable Runbooks:** Replace copy-paste command lists with idempotent scripts supporting dry-run defaults, explicit `--apply` for mutations, `--json` output, and deterministic exit codes.
- **2-Page Service `README.md` Parity:** Every service `README.md` must contain at least 20 non-empty lines covering Architecture, Configuration/Env Vars, Local Test/Deploy Commands, and Troubleshooting, with 1:1 parity against actual `pyproject.toml`/`deploy.sh` env vars and CLI flags, zero broken relative links, and zero stale filler.

## 5. Cognitive Laws of UX (Local Self-Contained Reference)
- For UI layout, hierarchy, forms, error recovery, and progressive disclosure audits, read the encapsulated local reference [`uxr-laws-of-ux.md`](./uxr-laws-of-ux.md) (complete 20 Laws of UX, 8 Interface Implementation Requirements, and UXR Audit Checklist).
