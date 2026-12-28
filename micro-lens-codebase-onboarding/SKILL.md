---
name: micro-lens-codebase-onboarding
description: >-
  Structured 4-layer onboarding methodology for mastering unfamiliar codebases
  deeply: Domain Model, Micro File/Symbol Execution Trace, Invariant & Trap
  Map, and Progressive Mastery Curriculum. Use when asked to walk through,
  explain, or onboard onto a complex service, adapter, or repository. Do not
  use for quick single-bug patches or high-level marketing summaries.
---

# Micro-Lens Codebase Onboarding

Portable, tool-agnostic methodology for turning an unfamiliar repository or service into an accurate, durable mental model—grounded strictly in live code rather than outdated READMEs.

## 1. Layer 1 — Domain Model & Bounded Contexts

Establish the system's conceptual skeleton before opening peripheral files:
- **Core Entities & Lifecycle:** What are the 3–6 primary domain objects, their state transitions, and where state persists (in-memory, cache, DB, external API)?
- **Ingress & Egress Boundaries:** Entry points (HTTP, gRPC, WebSocket, pub/sub, CLI, cron), external dependencies, and trust/auth boundaries.
- **Ownership Split:** Which modules hold pure domain logic vs. transport/protocol adapters vs. infrastructure wiring?

## 2. Layer 2 — Micro File & Symbol Execution Trace

Pick the 1–2 highest-value end-to-end runtime paths (the "golden path" and the primary failure/retry path) and trace them symbol-by-symbol:
- Cite exact **file paths, functions/classes, and line ranges** for every hop.
- Show the **data shape transformation** at each boundary (inbound payload -> validated domain model -> outbound call -> response/event).
- Explicitly mark **async boundaries, queues, retries, timeouts, and shared locks**.
- Never rely solely on interfaces or `.proto`/schema declarations—verify the live implementation handler at every hop.

## 3. Layer 3 — Invariant, Gate & Trap Map

Document the non-obvious mechanics that bite engineers during real incidents or refactors:

| Trap / Invariant | Exact Location | What Breaks If Violated | How to Verify |
|---|---|---|---|
| Implicit config / feature gate | ... | ... | ... |
| Silent fallback / swallowed error | ... | ... | ... |
| Concurrency / ordering / reconnect edge case | ... | ... | ... |
| Schema / version pinning constraint | ... | ... | ... |

Call out any **doc-vs-code drift** explicitly (where comments, diagrams, or READMEs disagree with the live code).

## 4. Layer 4 — Progressive Mastery Curriculum

End with a compact 4-tier hands-on progression ordered from zero-risk exploration to safe modification:
1. **Read (15 min):** The 3–5 exact anchor files to read first (in order) and what question each answers.
2. **Trace (20 min):** One concrete request/event to follow through logs or unit tests to verify the golden path locally.
3. **Break Safely (20 min):** One edge case or error injection to test locally in isolation (e.g., malformed payload, timeout, missing config flag) to observe actual failure handling.
4. **Extend (45 min):** A small, reversible starter change with the exact verification checks that prove no invariant regressed.
