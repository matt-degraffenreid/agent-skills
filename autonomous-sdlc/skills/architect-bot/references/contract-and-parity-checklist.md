# Contract, Parity & Port Seam Checklist

Reference companion for `architect-bot`. Verify every applicable row before publishing a TDD or slicing `tickets.toml`.

## 1. External API Contracts (`W1-Contract`)
- [ ] Every outbound HTTP/RPC endpoint is tabulated with exact method, host, path template, query params, and auth mode (`OAuth` / `ADC` / header).
- [ ] Every outbound HTTP call enforces a finite `timeout=` and checks response status (`.raise_for_status()` or explicit `.status_code` branch).
- [ ] Typed SDK enum constants are specified instead of magic integers or unverified string literals.
- [ ] Cloud/platform label constraints (charset, length, max count) are validated in pure domain helpers.
- [ ] Runtime config loads defaults through `from_env()` rather than hardcoded literals scattered across modules.

## 2. Env-Var & Deliverable Parity (`W2-Parity`)
- [ ] Single Canonical Env Vars table matches 1:1 across code (`os.environ`), `.env.example`, Terraform/IaC blocks, and deploy scripts.
- [ ] Reserved Cloud Run `PORT` variable is never passed via `--set-env-vars`.
- [ ] Container `Dockerfile` uses non-root user, valid `COPY` paths, and real health/readiness endpoints.
- [ ] `requirements.txt` contains runtime dependencies only (zero `[test]` extras or relative `../` editable paths).
- [ ] Station profiles and skill bundles contain zero retired legacy paths.

## 3. Port Seams, Async & Fan-In (`W3-MonolithLifecycle`)
- [ ] Foundation slice (Entry 1) locks shared typed models, `interfaces.py` `Protocol`/`ABC` ports, manifests, and shared stateful test fakes.
- [ ] Adapter shards explicitly implement declared port protocols with zero untyped `dict` bags across boundaries.
- [ ] Blocking sync I/O (`requests.*`, `urllib.request.*`) and `time.sleep` are prohibited inside `async def` coroutines.
- [ ] Reconnect and `SIGTERM`/cancellation cleanup paths are explicitly designed and tested in the fan-in slice.

## 4. Slicing, Hermeticity & Prompt Hygiene (`W4-SpecPolyglot`, `W5-AgentHarness`)
- [ ] Every `CAP-n` requirement maps to concrete Normal, Boundary/Null, and Error test scenarios.
- [ ] Parallel middle slices own strictly disjoint `allowed_paths` and share fixtures from Entry 1.
- [ ] Every slice in `tickets.toml` specifies both a `<10s` worktree-hermetic `test_cmd` and a deterministic `lint_cmd`.
- [ ] Untrusted-data XML delimiters wrap LLM prompt interpolations only — never REST/RPC/state-store payloads.
