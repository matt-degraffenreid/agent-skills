# Atomic & Conventional Commits — Reference Examples

Tool-agnostic Before/After examples for splitting mixed diffs, sizing cohesive commits, aligning Conventional Commit types/scopes, isolating generated bundles and independent services, and sanitizing public commit messages.

---

## 1. Splitting a Mixed Diff (Formatting + Refactor + Bug Fix) (`AT05`)

**Before (1 tangled commit — whitespace noise hides the functional bug):**
> `fix: reformat parser with 3 spaces, extract token helper, and handle empty input`

**After (3 focused, reviewable, independently revertable commits):**

1. **Formatting pass (zero logic change):**
   ```text
   style(parser): normalize indentation from tabs to spaces
   ```
2. **Behavior-preserving refactor:**
   ```text
   refactor(parser): extract tokenize_line helper from parse_payload
   ```
3. **Isolated bug fix + regression test:**
   ```text
   fix(parser): guard against empty payload before indexing tokens

   Returns an empty token list when input is blank instead of raising
   IndexError during header extraction.

   Refs: #412
   ```

---

## 2. Isolating Generated Bundles & Lockfiles from Source (`AT01`)

**Before (1 mixed commit — compiled CSS/JS bundle noise drowns SCSS/TS review):**
> `refactor(ui): delegate theme variables to shared tokens`
> (`frontend/src/styles.scss`, `frontend/src/_theme.scss`, `src/pkg/ui/styles.css`, `package-lock.json`)

**After (2 clean commits — source change reviewed clearly, bundle isolated):**
```text
refactor(ui): delegate theme stylesheets to shared design tokens
```
*(touches only `frontend/src/styles.scss` and `frontend/src/_theme.scss`)*
```text
chore(ui): rebuild compiled CSS bundle for shared token delegation
```
*(touches only `src/pkg/ui/styles.css`; lockfile updates likewise get `build(deps): update lockfile`)*

---

## 3. Isolating Independent Services / Apps (`AT02`)

**Before (1 cross-service commit — blasts two independent deployables and exceeds 72 chars):**
> `feat(core-services): support multi-instance conversation routing in Redis across services`
> (`services/gateway/main.py`, `services/worker/consumer.py`)

**After (1 commit per independent service, `<= 72` chars each):**
```text
feat(gateway): register active instances in Redis routing set
```
```text
feat(worker): fan out pubsub events via Redis instance routing set
```

---

## 4. Semantic Type, Durable Scope & Public-Repo Sanitization (`CC02`, `AT03`, `AT07`)

| Anti-Pattern (`Before`) | Defect | Clean Replacement (`After`) |
|---|---|---|
| `feat(story-3.3): add integration runbooks` *(docs only)* | `CC02` + `AT07` | `docs(integrations): add partner integration runbook` |
| `fix(userHelper.ts): handle null role` *(filename scope)* | `AT07` | `fix(users): guard null role during permission lookup` |
| `fix(proxy): validate region path (internal tracker ID / corp URL)` | `AT03` | `fix(proxy): validate region path before upstream forward` |

---

## 5. When Multiple Files Belong in One Atomic Commit

Atomicity means **one logical unit**, not "one file per commit." Splitting tightly coupled files breaks intermediate builds and binary-search bisecting:

- **Frontend UI Component (Single Commit):** `feat(alerts): add dismissible banner component` (template + stylesheet + controller + unit spec).
- **Backend Schema + Model (Single Commit):** `feat(billing): add currency column to invoice entity` (migration script + entity mapping + test).

---

## 6. Conventional Commits v1.0.0 Message & Cleanup Reference

### Bug Fix with Body & Hyphenated Footers (`PATCH`, `CC03`)
```text
fix(pool): prevent request racing on idle connection eviction

Return early when a connection is already marked for teardown before
handing it to a caller from the idle queue.

Reviewed-by: Alice Smith
Refs: #123
```

### Breaking Changes (`MAJOR`, `CC03`)
```text
feat(api)!: drop support for v1 webhook payloads
```
```text
refactor(sdk)!: rename client timeout option to timeoutMs

BREAKING CHANGE: `ClientConfig.timeout` was removed; pass `timeoutMs`
in milliseconds instead.
```

### Non-SemVer Types & Revert
```text
test(retry): cover exponential backoff jitter bounds
perf(index): replace linear tag scan with hash lookup
ci(lint): cache dependency archive across workflow runs
revert: let us never again speak of the noodle incident

Refs: 676104e, a215868
```

### Ransom-Note Cleanup (`AT06`)
**Before:** `wip` -> `fix typo` -> `format and add timeout retry` -> `oops`
**After:**
```text
style(http): format retry middleware with project rules
feat(http): add configurable request timeout retry
```
