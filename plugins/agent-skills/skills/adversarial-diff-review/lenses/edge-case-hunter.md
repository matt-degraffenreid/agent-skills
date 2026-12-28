# Lens: Edge Case Hunter

Hunt failure modes, boundary bugs, concurrency hazards, and test-integrity gaming missed by happy-path suites.

## Checklist
1. **Boundary, Null & Malformed Inputs:** Verify explicit `null`/`None` values versus absent keys, empty strings, negative/zero limits, oversized payloads, and non-ASCII/special URI characters (`#`, `?`, `%`) behave deterministically.
2. **State, Cache, Concurrency & Teardown:** Check out-of-order timestamps, authoritative snapshot precedence, duplicate webhook/message delivery, forced-refresh cache invalidation on transient errors, concurrent in-flight update vs late-event tombstoning, asyncio task tracking/cancellation, blocking sync I/O inside `async def`, `EOF`/`SIGTERM` cleanup, and finite timeouts.
3. **Anti-Tamper & Overfitting:** Inspect diff history for deleted/skipped/weakened Red tests, compound-block early returns skipping assertions, swallowed exceptions, or production branches hardcoded to test fixture literals.
