# Pre-Development Validation & Blind-Critic Rubric

Use this reference to audit every SDD specification **before any code is written** (grounded in the `sddplanner.com` 10-point Pre-Development Validation Gate, multi-lens adversarial review, and empirical primary-source verification).

---

## 1. The 10-Point Pre-Development Validation Gate

Every spec MUST satisfy all 10 checks prior to implementation sign-off:

1. **Problem Clarity:** Defines today's verified gap, concrete operational/security impact, and affected personas/systems.
2. **Explicit Scope Boundaries:** Both `In Scope` and `Out of Scope` are bounded cleanly to prevent scope creep.
3. **Complete User Flows:** Every entry point, interaction step, and end-state outcome is traced end-to-end.
4. **Full 5-State Coverage:** `Default`, `Loading`, `Error`, `Empty`, and `Success` states are explicitly specified across all affected UI, API, CLI, daemon, hook, or CI surfaces.
5. **Deterministic Business Logic:** All rules, validation orders, defaults, and conditional branches use unambiguous `IF -> THEN` logic or decision tables.
6. **Edge-Case & Failure Coverage:** Missing data, malformed inputs, empty-vs-unset config, concurrency/race conflicts, ephemeral disk/memory bounds, timeouts, and partial failures have explicit expected behavior.
7. **Concrete Data Structures:** Exact types, field names, defaults, serialization formats, and storage keys are specified.
8. **Permissions & Fail-Closed Roles:** Every caller/role, auth mechanism, authorization predicate, and rejection response is explicit and fails closed by default.
9. **Measurable Acceptance Criteria:** Numbered `AC-*` gates state objective pass/fail outcomes backed by empirically probed verification commands.
10. **Ambiguity-Free & Mechanically Verified:** Zero unresolved `TBD`s, banned hedging words, ungrounded paths, lane collisions, or unresolved open decisions (`check_sdd_spec.py --strict` exits `0`).

---

## 2. Banned Ambiguous Language (Normative Sections)

Replace hedging or open-ended wording inside **Scope**, **Business Logic**, **Permissions & Roles**, and **Acceptance Criteria**:

| Ambiguous Phrase (Ban) | Why It Causes Rework | Deterministic Replacement |
|---|---|---|
| `should` / `might` / `could` | Unclear whether mandatory or optional | `MUST` / `MUST NOT` or explicit `IF <cond> -> THEN <action>` |
| `depending on` / `as appropriate` | Leaves branching criteria to developer guesswork | Enumerate every branch explicitly in a decision table |
| `TBD` / `TODO` / `to be decided` | Unresolved design blocker hidden inside a "ready" spec | Resolve before sign-off or hoist to `Open Decisions Requiring Sign-Off` |
| `etc.` / `and so on` / `various` | Open-ended list hides unowned files, headers, endpoints, or errors | List the exact bounded set or cite the authoritative registry/schema |
| `handle gracefully` / `properly` | Non-testable outcome | Specify exact status code, exit code, retry/backoff, log level, and state transition |

---

## 3. Blind-Critic Five-Lens Audit Checklist

Audit every draft spec independently as an adversarial reviewer who has **not** assumed the author's intent:

### Lens 1 — Security & Fail-Closed Defaults
- Do missing/empty credentials, secrets, origin allowlists, or auth flags **fail closed** (refuse startup or return `401`/`403`/`1008`) instead of falling back to open access?
- Are secrets generated via CSPRNG (never low-entropy shell RNG), never overwritten destructively on redeploy, and kept out of URL query params, logs, error bodies, and test hacks?
- Are secret comparisons constant-time, error responses sanitized (no raw stack traces/XSS), and untrusted host/path/header inputs regex-validated before outbound calls or logging?
- Is authentication/authorization enforced **before** parsing untrusted request bodies or invoking billable downstream APIs?

### Lens 2 — Contract & Wire Parity
- Are all routes, event names, headers, status codes, storage keys, and CLI flags reconciled against **live source code** (never generic placeholders)?
- Is validation precedence consistent across inbound adapters, domain models, and application services (e.g., passing raw payload bytes if auth/path checks precede JSON parsing)?
- Are unset vs. explicit empty-string (`""`) environment/config semantics, optional token-prefix normalization (e.g., `Bearer `), and non-finite numeric edge cases (`NaN`, `Inf`) explicitly specified?
- Are framework/SDK version quirks (e.g., empty allowlist disabling origin checks, tuple-vs-list type requirements, IaC cross-variable validation version minimums) verified?

### Lens 3 — Completeness & Ambiguity
- Are all 10 SDD sections present, substantive, and free of `"N/A"` stubs?
- Does Section 4 map all 5 states (`Default`, `Loading`, `Error`, `Empty`, `Success`) to every real user/operator surface?
- Are normative rules free of banned weasel terms, and does every Acceptance Criterion have a numbered `AC-*` ID?
- Are Facts, Assumptions, and Open Decisions Requiring Sign-Off cleanly separated?

### Lens 4 — Lifecycle, Resources & Rollback
- **Runtime Logging & Ephemeral Disk/Memory Bounds:** Audit startup/config modules for unbounded local file logging (e.g., `FileHandler` writing onto container in-memory `tmpfs`), unbounded in-memory caches/streams, or missing log-stream stdout defaults.
- **Concurrency, Draining & Platform Traps:** Audit lock reentrancy, shutdown/drain ordering (`SIGTERM`, connection teardown vs. registry cleanup), keepalive/idle timeouts, symlink resolution (`sys.prefix` vs. resolved executable), and concurrent DB snapshot safety (e.g., WAL checkpoints vs. raw file copies).
- **Null/Late-Bound Providers & Rollback:** Specify behavior when optional/late-bound providers return `None`, and define both an instant runtime rollback toggle and a bounded code-level rollback blast radius for every risky wave/spec.

### Lens 5 — Toolchain, CI & Hygiene
- **Primary-Source Path Grounding (`SDD05`):** Verify every existing repo path exists; tag every net-new file explicitly with `[new]` in spec headers and prose.
- **Empirical Command & Glob Probing (`SDD11`):** Run a read-only probe on every cited `git ls-files` glob, package-runner flag, `Makefile` target, linter, and typechecker scope before freezing the spec:
  - Remember `git ls-files '<dir>/**/*.ext'` requires at least one intermediate directory and silently skips `<dir>/*.ext` — pair both patterns whenever top-level files exist.
  - Check whether package-runner flags combining `--directory` with relative editable paths fail on the installed tool version, and verify build context rules (e.g., root `.dockerignore` vs. service-local ignore files) and static-analysis `include` lists (do not drop root shims like `main.py`).
- **Parallel Lanes & Hot-File Serialization (`SDD07`, `SDD08`):** Confirm concurrent write lanes are strictly disjoint and every shared hotspot (lockfiles, manifests, `Makefile`, CI workflows, composition roots) has a single serialized owner or upfront freeze barrier.
- **Public-Repo & Secret Hygiene (`SDD10`):** Scan tracked lockfiles, docs, workflows, and specs for internal registry URLs, tracker IDs, internal shortlinks, corp hostnames/emails, secrets, and hardcoded local home paths.

---

## 4. Completeness Scoring Scale & Refinement Gate

| Score | Meaning | Action Required |
|---|---|---|
| **`9.0–10.0`** | Implementation-ready; zero blocking gaps, verified live parity, probed commands, deterministic rules, and `0E/0W` on `check_sdd_spec.py --strict`. | **`GO`** — Ready for stakeholder sign-off. |
| **`8.0–8.9`** | Sound and actionable with only minor non-blocking polish items clearly documented and `0E` gate pass. | **`GO`** — Ready for sign-off. |
| **`6.0–7.9`** | Material ambiguity, unprobed broken commands, missing failure/resource/state handling, or lane contention. | **Mandatory Immediate Refinement** before presenting spec. |
| **`< 6.0`** | Incomplete schema, skipped sections, fail-open security holes, or contradictory contracts. | **`REVISE`** — Re-author missing sections and re-audit. |
