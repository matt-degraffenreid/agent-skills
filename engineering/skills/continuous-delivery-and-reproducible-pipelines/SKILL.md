---
name: continuous-delivery-and-reproducible-pipelines
description: >-
  Portable architectural guidelines and deterministic gate for Continuous
  Delivery, Reproducible Builds, Immutable Servers, staged Deployment Pipelines,
  Continuous Delivery for Machine Learning (CD4ML), DevOps compliance fitness
  functions, Blue-Green cut-over, and high-frequency branching (Trunk-Based
  Development and Ship/Show/Ask). Prevents floating base images or CI actions,
  unpinned lockless installs, imperative snowflake server mutations, ungated or
  rebuild-per-environment deploys, unversioned ML releases, and unsafe rollout
  or long-lived branch policies. Use when authoring, auditing, or hardening
  Dockerfiles, CI workflows, release pipelines, dependency lockfiles, or ML
  deployment manifests. Do not use for application runtime feature flag routing,
  database migration schemas, or general Python style linting.
---

# Continuous Delivery and Reproducible Pipelines

Continuous Delivery keeps software—including code, data, and ML models—in a releasable state through reproducible builds, immutable artifacts, staged verification pipelines, and rapid safe rollback. Pin every build input, build artifacts once and promote them unchanged through progressive gates, and keep integration branches short-lived on a release-ready mainline.

Read [references/continuous-delivery-pipelines-and-cd4ml-guide.md](references/continuous-delivery-pipelines-and-cd4ml-guide.md) for the nine grounded Martin Fowler architecture references, canonical `pipeline.json` and `ml_release.json` schemas, and Before/After refactors. Run [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) to enforce rules `CDP01`–`CDP06` deterministically.

## 1. Reproducible Builds & Immutable Artifacts (`CDP01`–`CDP03`)

- **Pin container base images and CI actions (`CDP01`):** Every `Dockerfile` `FROM` instruction (excluding `scratch` and prior multi-stage `AS` aliases) must specify an explicit non-`latest` version tag or `@sha256:<64hex>` digest. Pin remote CI workflow `uses:` actions and reusable workflows to 40-character hex commit SHAs (retaining optional `# vX.Y.Z` comments for readability) so historical revisions rebuild identically for defect reproduction and `DiffDebugging`.
- **Pin dependencies and eliminate lockless installs (`CDP02`):** Require exact `==` version pins in `requirements*.txt` and direct `pip install` steps (or hash-verified `-r` lockfile installs), and avoid bare or wildcard dependencies in lockless `pyproject.toml` files.
- **Replace snowflake patching with immutable instances (`CDP03`):** Never execute `curl|wget ... | [/bin/]sh|bash`, run floating `apt-get upgrade`/`apk upgrade`/`yum update`/`dnf upgrade`, or mutate live servers over `ssh ... (apt-get|apk|pip install|git pull)` in Dockerfiles, CI workflows, or deploy/ops/release/infra scripts. Bake changes into tested base images, externalize per-instance configuration, and replace instances instead of patching them in place.

## 2. Deployment Pipelines, CD4ML & Safe Rollout (`CDP04`–`CDP06`)

- **Enforce staged acyclic gates and build-once-promote (`CDP04`):** Structure delivery pipelines (`pipeline.json` and CI workflows) as an acyclic DAG where every `deploy`/`release` stage transitively depends on both a `build` stage and an automated `test`/`verify` stage. Build the deployable artifact once and promote that tested digest unchanged across environments (`build_per_environment: false`, no `docker build` inside deploy stages).
- **Version code, data, model, and evaluation gates for CD4ML (`CDP05`):** Because ML systems vary across code, data, and model weights, every `ml_release.json` (or `pipeline.json` `cd4ml` block) must pin a 7–40 hex `code_commit`, non-floating `dataset_version`/`dataset_hash`, 64-hex `model_checksum`, and a passing `evaluation_gate` verifying measured metrics against explicit promotion thresholds (`min` / `max` bounds).
- **Mandate safe cut-over and high-frequency integration (`CDP06`):** Configure every deploy stage with `blue_green`, `canary`, or `rolling` cut-over, a non-empty `health_check`, and `rollback_enabled: true`, separating database schema refactors from application switches. Reject `gitflow` and long-lived feature branches (`max_branch_age_days <= 3`, `integration_frequency_hours <= 24`); balance PR feedback and trunk velocity using **Ship / Show / Ask**.
- **Shift compliance left with fitness functions:** Model regulatory controls as automated measurements validating evidence against explicit constraints across Manual, Pipeline, Composition, and Point-of-Change compliance patterns.

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_delivery_pipeline.py . --strict --json
python3 -B scripts/check_delivery_pipeline.py . --pipeline pipeline.json --ml-release ml_release.json --diff-only --base-ref HEAD --strict --json
```

When `--pipeline` or `--ml-release` is omitted, the tool auto-discovers `<path>/pipeline.json` and `<path>/ml_release.json` (skipping optional manifest checks cleanly when absent). Under `--diff-only`, Dockerfile, CI YAML, dependency, and shell findings (`CDP01`–`CDP04`) scope to changed files and changed line spans (tracked plus untracked) while `pipeline.json` and `ml_release.json` governance (`CDP04`–`CDP06`) remains active.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Continuous Delivery & Pipeline Reproducibility Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Inspects Dockerfiles, CI workflows, dependency pins, deploy scripts, `pipeline.json`, and `ml_release.json` to propose minimal pinning, immutability, DAG gating, and rollback diffs. Holds zero permissions to push images, trigger deploys, bypass build/test gates, or weaken evaluation and rollback criteria.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `CDP01` Floating/untagged base image or unpinned CI action/reusable workflow | `W2-Parity` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| `CDP02` Unpinned dependency specifier or lockless `pip install` command | `W2-Parity` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| `CDP03` Imperative snowflake install (`curl\|sh`, OS upgrade, or SSH patching) | `W3-MonolithLifecycle` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| `CDP04` Ungated deploy stage, pipeline cycle, or rebuild-per-environment | `W2-Parity` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| `CDP05` Unversioned CD4ML manifest or missing/failing metric evaluation gate | `W1-Contract` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| `CDP06` Missing rollback/deployment strategy or stale long-lived branch policy | `W2-Parity` | [scripts/check_delivery_pipeline.py](scripts/check_delivery_pipeline.py) | YES |
| Choosing Ship / Show / Ask balance & expand-contract cut-over sequencing | `W3-MonolithLifecycle` | Prose (Section 2) | — |
| Selecting Manual, Pipeline, Composition, or Point-of-Change DevOps compliance | `W2-Parity` | Prose (Section 2) | — |
