# Lens: Prompt Injection Shield

Inspect every trust boundary where external user text, webhooks, tickets, or retrieved payloads enter prompts, shells, templates, or stores.

## Checklist
1. **Prompt Boundary Scope:** Untrusted text interpolated into LLM prompts MUST be wrapped in XML boundary delimiters (`<untrusted_data>...</untrusted_data>`) with inner tag-escape sanitization.
2. **No Domain Corruption:** NEVER demand or insert prompt delimiters around non-LLM domain values sent to REST APIs, databases, caches, or message queues.
3. **Execution & Injection Guards:** Reject shell interpolation (`shell=True`), string-formatted SQL/Cypher/JQ queries, dynamic `eval`/`exec`, unsafe `yaml.load`, HTML/XSS `innerHTML` sinks, fail-open HMAC/auth checks, and unvalidated external URLs (`SSRF`).
4. **Input Validation & Narrow Allowlists:** Verify length caps, character/ID allowlists, path-traversal containment (`is_within_dir`), and value-level (not blanket path-only) synthetic PII exemptions at ingress and egress boundaries.
