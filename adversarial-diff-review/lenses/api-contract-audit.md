# Lens: API Contract Audit

Inspect every outbound HTTP, WebSocket, and RPC call in the diff (including base-URL helpers and retry wrappers) against the slice's declared external API contracts and test assertions.

## Checklist
1. **Method, Host & Path:** Confirm HTTP method, host, URL template, and query parameters (`updateMask`, pagination tokens) match the contract verbatim. Flag string obfuscation or hidden fallback URLs.
2. **Auth & Transport:** Verify auth mechanism (`OAuth`, `ADC` metadata, API headers) matches specification, enforces positive finite timeouts, and checks HTTP status (`raise_for_status()`).
3. **Wire Schema & Cardinality Parity:** Check exact JSON/proto field names, nesting, **field cardinalities (`repeated` list vs scalar)**, typed SDK enums over magic integers, and label key regex constraints (`[a-z0-9_-]`); flag invented keys inside typed proto sub-messages that fail server validation.
4. **Brownfield Compatibility & Caller Sweeps:** Verify changes to shared IaC/config variables, port `Protocol`/`ABC` interfaces, or shrunk enum/mode allowlists sweep all callers across `src/`, `bin/`, and `tests/` without breaking sibling consumers.
5. **Test Assertion Proof:** Confirm tests using transport fakes assert outgoing method, URL/path, headers, and serialized request body fields — not merely HTTP 200 mocks.
