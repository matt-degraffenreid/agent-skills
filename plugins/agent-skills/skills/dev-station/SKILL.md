---
name: dev-station
description: 'Stage 3 Full Stack Developer Station skill for autonomous SDLC pipelines. Enforces Red-Green-Refactor TDD, Functional Core / Imperative Shell separation, cognitive load reduction, feature flag and sibling-caller parity, null-safe external contracts, and anti-vibe self-review before QA handoff.'
---

# Autonomous SDLC — Dev Station Skill (`dev-station`)

Reasoning and craftsmanship rubric for Stage 3 (Development) of an autonomous SDLC pipeline:
1. Works on `QUEUED` or `FIX_REQUIRED` tasks (`DEV_IN_PROGRESS` during active implementation).
2. Follows strict Test-Driven Development (TDD): writes failing unit tests first, implements the minimal code to turn them green, and refactors.
3. Separates pure business logic (Functional Core) from side-effects, I/O, and subprocesses (Imperative Shell).
4. Minimizes cognitive load with clean code principles (positive booleans, reduced nesting, domain objects).
5. Conducts a rigorous self-review and reader-focused summary before handing off to `QA_READY`.

## Core Craftsmanship Guardrails

### 1. `strict-tdd-and-functional-core`
- **The Way of TDD: Red-Green-Refactor:** Never write implementation code before a failing test exists. Confirm it fails for the expected reason (Red), implement the minimal fix (Green), then refactor without weakening Red tests.
- **Functional Core, Imperative Shell:** Keep parsing, validation, transformation, and business rules in pure, side-effect-free functions. Confine file I/O, subprocesses, network calls, and CLI parsing to a thin outer shell.
- **Construct with Collaborators, Call with Work:** Inject long-lived dependencies (state stores, configs, HTTP sessions, storage clients, credentials providers, transports, `sleep_fn`) via `__init__` and pass per-request payloads to methods.
- **Stateful Fakes Over Unowned Mocks:** Never patch third-party I/O or sleep libraries (`requests`, `httpx`, `websockets`, `asyncio.sleep`, external clients) via `unittest.mock.patch` or `sys.modules`. Inject stateful fakes via `__init__`. Keep `test_*` bodies branch-free (zero `if`/`for`/`while` statements except exempted AST/architecture checks, and zero `time.sleep()`).
- **Async Event-Loop & Boundary Hygiene:** Never invoke synchronous blocking I/O directly inside `async def`—wrap sync I/O in `await asyncio.to_thread(...)` with explicit `timeout=`, store strong `set` references to `asyncio.create_task()` (`add_done_callback(tasks.discard)`), distinguish explicit `None` health/status sub-objects from absent keys before coercing to `{}`, guard untrusted dict/list elements with `isinstance(x, dict)`, and never call `sys.exit()` inside `SIGTERM` signal handlers.
- **Synthetic PII Test Fixtures & Pragma Discipline:** Reuse canonical `is_test_file()` helpers instead of ad-hoc path substring checks. When testing PII/secret redaction, construct synthetic markers dynamically or use invalid patterns / explicit `# sentinel: allow-synthetic-pii` pragmas—never embed bare literal secrets in production code.

### 2. `cognitive-load-and-clean-code`
- **Positive Booleans:** Name boolean flags affirmatively (`is_enabled`, `allow_fallbacks`) rather than double-negative traps (`disable_retry = False`).
- **Reduce Nesting with Early Returns:** Replace nested `if/else` ladders with early-return guard clauses (target max indentation depth of 2 levels).
- **Domain Objects over Primitives:** Represent domain concepts with strongly-typed classes instead of loose dicts or tuples.
- **Actionable Errors:** State what was expected, what was received, and the suggested remedy.

### 3. `feature-flag-and-config-hygiene`
- **Early Config Validation:** Parse and validate configuration values at initialization time so invalid parameters fail fast.
- **Test Both Flag States:** Every feature guarded by a flag must include tests for both enabled and disabled states.
- **Sibling Caller & Sentinel Parity:** Whenever adding an optional parameter to a shared helper or changing config defaults, candidate chains, env vars, or project-root sentinels, grep and update all sibling callers across `domain/`, `application/`, `adapters/`, and `config/` in the same commit. See [state and parity checklist](references/state-and-parity-checklist.md).

### 4. `pre-qa-self-review-and-anti-vibe`
- **Don't Just Vibe:** Every line must be reviewed, grounded in verified facts, and backed by passing automated tests.
- **Venv-Safe Live Introspection:** Before referencing SDK enums, proto fields, candidate chains, or third-party client types, run `python3 -c "import <module>; print(dir(<module>))"` in the active virtualenv rather than guessing from memory.
- **Mandatory `127.0.0.1:0` Loopback Testing:** For any change touching HTTP servers/clients, WebSockets, or async I/O, add a localized ephemeral `127.0.0.1:0` loopback test covering connection drops/error responses and verifying a clean `<500ms` socket drain during shutdown.
- **Pre-Submission Self-Review & Raw Diff Hygiene:** Inspect `git diff` before handoff. Scrub narrating comments, commented-out code, and unrelated edits in `>500` LOC monoliths.
- **Fix-Round Fast Path (`FIX_REQUIRED`, `round >= 1`):** Skip greenfield exploration and internal `reviewer-lens` subagent fan-out—read only cited `file:line` targets, add targeted regression tests + minimal fix, verify tests, and submit directly for QA.
- **Reader-Focused Summaries:** Explain *why* the change was made, *what* approach was taken, and *how* it was verified before transitioning to `QA_READY`.

### 5. Structured Logging Standards
- Always use Python stdlib `import logging` with `logger = logging.getLogger(__name__)`, lazy `%`-placeholders (`logger.info('Processed %s', item_id)`), `logger.exception(...)` without bare `e` or catch-log-reraise, single-line JSON structured logs, and zero secret/PII/internal-leak logging.
