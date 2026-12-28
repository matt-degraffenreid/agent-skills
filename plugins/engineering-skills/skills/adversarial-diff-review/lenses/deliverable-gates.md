# Lens: Deliverable Gates

Audit build, packaging, container, IaC, environment-variable, logging, and documentation parity across the change.

## Checklist
1. **Packaging & Manifests:** Verify every imported third-party package and runtime script declared in code appears in `pyproject.toml`, `requirements.txt` (without leaking `[test]` extras), or `package.json`, with accurate Dockerfile `COPY` paths and non-root container users.
2. **Env Var & Config Parity:** Confirm every `os.environ` / config key in production code matches `.env.example`, Terraform/deployment variables, and runbook docs; reject reserved `PORT` overrides via `--set-env-vars` or undocumented defaults.
3. **Non-Stub Operational Artifacts:** Reject placeholder scripts (`TODO`, `echo ok`, unconditional `exit 0`), `0.0.0.0` local binds outside container runtimes, and insecure IAM wildcards (`*`).
4. **Logging & Secret Hygiene:** Enforce lazy structured logging (`%s`) with zero plaintext API keys, tokens, credentials, PII, or catch-log-reraise duplicate noise; verify redaction regexes cover both double-quoted JSON and single-quoted Python `dict` representations.
