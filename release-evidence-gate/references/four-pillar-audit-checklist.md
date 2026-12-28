# Four-Pillar Release Gate Audit Checklist

On-demand reference for `release-evidence-gate`. Apply only the sections relevant to the consolidated epic's stack.

## Pillar 1: Behavioral, Concurrency & Boundary Probes
- **Input & Encoding Boundaries:** Probe empty/null payloads, non-ASCII Unicode digits in numeric headers (`Content-Length`), control characters (`U+0000`) in JSON/DB payloads, and malformed IPv6/URL origins.
- **Prompt vs. Domain Separation:** Confirm untrusted text entering LLM prompts uses XML boundary tags with inner-tag escaping, while non-LLM REST/RPC/DB payloads remain raw and uncorrupted.
- **Narrow Security Exemptions:** Never grant blanket test-file bypasses for PII or secret scanners; permit only provably synthetic/invalid fixtures or explicit inline allowlist annotations while keeping real-looking PII and credentials blocked.
- **Lifecycle & Concurrency:** Verify forced token/cache refreshes invalidate stale entries before network calls, concurrent updates during in-flight retries do not drop late events, and abandoned worker threads cannot race on shared cleanup state.
- **Test Non-Circularity:** Spot-check that security/validation guards fail when perturbed rather than relying on mocks that mirror implementation assumptions.

## Pillar 2: NFR, Schema Cardinality & Cross-Slice Parity
- **Proto / External Schema Cardinality:** Inspect actual external schema/proto field types (e.g., `repeated` lists vs. scalars) across producer and consumer slices; flag any slice that narrows a repeated field to a scalar.
- **Sibling Constant & Enum Parity:** When modifying routing pools, status codes, or root sentinels, sweep every sibling constant list and downstream consumer so defaults and status labels stay synchronized.
- **Env Var & Packaging Parity:** Confirm 1:1 parity between production config readers, deployment manifests, and runbooks while ignoring `.venv`, `site-packages`, and `node_modules`. Reject reserved `PORT` overrides and `[test]` extras in production requirements.
- **Brownfield IaC Compatibility:** When an epic touches shared Terraform/IaC variables or modules, verify every sibling service consumer remains backward-compatible.
- **Fail-Closed Static Gates & Async Safety:** Reject static analyzers that silently swallow `SyntaxError`, blocking I/O inside async loops, unbounded in-memory buffers, and lock TTLs shorter than bounded multi-step downstream retry chains.

## Pillar 3: Epic-Wide `CAP-n` Traceability
- Build a concise table mapping each `CAP-n` -> implementing slice(s) -> executed test evidence -> status (`COVERED` / `GAP`).
- Flag duplicated adapters or test fakes across parallel slices as non-blocking consolidation follow-ups (`CONCERNS`) rather than silent debt.

## Pillar 4: Pareto Rework & Gate Calibration Attribution
- Partition historical slice bounces into **True-Positive Catches** (preserve gate), **Spec/Architecture Gaps** (shift left to design), and **Gate False Positives** (recalibrate gate).
- Scan commit subjects and diff comments for gate-gaming indicators (e.g., `"avoid ... false positive"`, `"bypass ... gate"`). Surface any hit as a high-priority gate calibration finding.
- Verify `WAIVED` verdicts name an explicit owner and concrete mitigation; reject anonymous waivers.
