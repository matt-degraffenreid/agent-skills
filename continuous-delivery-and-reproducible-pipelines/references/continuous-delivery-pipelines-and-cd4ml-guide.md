# Continuous Delivery, Reproducible Pipelines & CD4ML Reference

Detailed continuous delivery governance, reproducible build and immutable server principles, staged Deployment Pipelines, Continuous Delivery for Machine Learning (CD4ML), DevOps compliance patterns, branching and cut-over strategies, canonical `pipeline.json` and `ml_release.json` schemas, Before/After refactors for `CDP01`–`CDP06`, CLI contract, and read-only sub-agent specification for the `continuous-delivery-and-reproducible-pipelines` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in nine verified primary references:

- **Continuous Integration** — Martin Fowler (18 January 2024): `https://martinfowler.com/articles/continuousIntegration.html`
- **Patterns for Managing Source Code Branches** — Martin Fowler (28 May 2020): `https://martinfowler.com/articles/branching-patterns.html`
- **Ship / Show / Ask** — Rouan Wilsenach (08 September 2021): `https://martinfowler.com/articles/ship-show-ask.html`
- **Deployment Pipeline** — Martin Fowler (30 May 2013): `https://martinfowler.com/bliki/DeploymentPipeline.html`
- **Reproducible Build** — Martin Fowler (30 November 2010): `https://martinfowler.com/bliki/ReproducibleBuild.html`
- **Immutable Server** — Kief Morris (13 June 2013): `https://martinfowler.com/bliki/ImmutableServer.html`
- **Continuous Delivery for Machine Learning** — Danilo Sato, Arif Wider, and Christoph Windheuser (19 September 2019): `https://martinfowler.com/articles/cd4ml.html`
- **Compliance in a DevOps Culture** — Carl Nygard (02 November 2021): `https://martinfowler.com/articles/devops-compliance.html`
- **Blue Green Deployment** — Martin Fowler (1 March 2010; updated 2015-06-05): `https://martinfowler.com/bliki/BlueGreenDeployment.html`

## 2. Reproducible Builds & Immutable Servers (`CDP01`–`CDP03`)

- **Reproducible Builds (*Martin Fowler*):** At any later date, engineers must be able to check out an older revision and build the exact same binary artifact from source. Reproducibility enables recreating customer-reported bugs on historical releases, proving missing regression tests against the released build, and performing binary-search `DiffDebugging` across past revisions. Floating container tags (`:latest` or untagged images), mutable CI action tags (`@v4`, `@main`), and unpinned package installs (`pip install flask`, `requests>=2.0`) silently alter build inputs over time and break reproducibility (`CDP01`, `CDP02`).
- **From Snowflake to Phoenix to Immutable Servers (*Kief Morris*):** Running configuration synchronization tools or ad-hoc SSH commands against long-lived servers invites configuration drift and fragile **Snowflake Servers**. **Phoenix Servers** reset drift by regularly tearing down and rebuilding instances from base images. **Immutable Servers** complete this progression: once an instance is deployed from a tested base image, it is never modified in place — every fix is baked into a new image, validated through automated tests, and rolled out by replacing running instances (`CDP03`).
- **Externalized Config & Persistent Data:** Keep per-instance differences strictly in externalized runtime configuration (platform metadata or configuration registries) and place durable state outside disposable compute (centralized logging, mountable storage volumes, or managed databases).

## 3. Staged Deployment Pipelines & DevOps Compliance (`CDP04`)

- **Deployment Pipeline (*Martin Fowler*):** Fast feedback and comprehensive verification are in tension. A Deployment Pipeline resolves this by splitting verification into progressive stages: early stages compile and package binaries quickly for fast developer feedback, while later stages run deeper automated acceptance, security, performance, or usability checks before production deployment.
- **Build Once, Promote Unchanged:** The first stage builds and packages the deployable artifact once; every subsequent test and deployment stage promotes that exact binary digest rather than rebuilding per environment (`CDP04`). Rebuilding during deployment invalidates earlier verification evidence.
- **Compliance in a DevOps Culture (*Carl Nygard*):** Automated compliance evaluates objective system **Properties** via **Measurements** to produce **Evidence**, then runs **Validation** against explicit **Constraints** (architectural fitness functions) with an auditable **Audit Process** and explicit CI/CD **Threat Model**. Organizations scale across four compliance patterns:
  1. **Manual Compliance:** Human checklists — simple initially, severe bottleneck at scale.
  2. **Pipeline Compliance:** Embedding automated fitness functions and gates inside the Deployment Pipeline.
  3. **Composition Compliance:** Treating compliance as distributive over composition by assembling systems from pre-verified compliant base images and shared components.
  4. **Point-of-Change Compliance:** Splitting measurement from validation and shifting compliance verification directly to the point where each change is introduced.

## 4. Continuous Delivery for Machine Learning (`CDP05`)

- **Three Axes of Change (*Danilo Sato, Arif Wider, Christoph Windheuser*):** Unlike conventional services that vary primarily along code, ML applications evolve across **code**, **data**, and **models**. Bringing Continuous Delivery discipline to ML (CD4ML) requires cross-functional teams shipping small, safe increments across all three axes so models remain reproducible, auditable, and releasable at any time in short adaptation cycles.
- **Reproducible Provenance & Quality Gates (`CDP05`):** Every releasable ML artifact must pin its source `code_commit`, immutable training `dataset_version` / `dataset_hash`, serialized `model_checksum`, and an automated `evaluation_gate` recording measured metrics against explicit promotion thresholds (supporting both higher-is-better minimums such as `f1` and lower-is-better `{"max": ...}` bounds such as `rmse` or `loss`).
- **Testing & Serving Patterns:** Combine schema/range data validation, feature-engineering unit tests, model evaluation benchmarks, and experiment tracking. Serve validated models as an **embedded model** packaged inside the consuming application, a **separate model service** behind a Published Interface, or **shadow models** evaluated against live traffic before cut-over.

## 5. Safe Cut-Over, Rollback & Integration Branching (`CDP06`)

- **Blue-Green Deployment (*Martin Fowler*):** Maintain two production environments as identical as possible (blue and green). While blue serves live traffic, deploy and run final verification against green, then switch the router to green for near-zero-downtime cut-over. If issues appear, flip the router back to blue for instant rollback — exercising the same hot-standby mechanism on every release. Decouple schema migrations from application cut-overs using expand-contract database refactorings so both versions remain compatible across the switch. Canary and rolling strategies similarly require explicit health verification and automated rollback (`CDP06`).
- **Continuous Integration & Trunk-Based Integration (*Martin Fowler*):** Continuous Integration means every team member merges into a version-controlled mainline at least daily (`integration_frequency_hours <= 24`), verified by a fast self-testing build, fixing broken builds immediately and hiding work-in-progress safely rather than hoarding long-lived feature branches (`max_branch_age_days <= 3`). Avoid high-friction multi-branch topologies such as **Git-flow** when targeting a **Release-Ready Mainline**; remember that running CI servers solely on isolated feature branches is only "Continuous Build," not Continuous Integration.
- **Ship / Show / Ask (*Rouan Wilsenach*):** Reconcile pull-request visibility with high-frequency integration by categorizing each change: **Ship** (commit directly to mainline with automated checks for established patterns and trivial fixes), **Show** (open a PR for asynchronous visibility and merge immediately once automated checks pass), or **Ask** (open a PR and wait for synchronous discussion before merging when exploring new designs or uncertain trade-offs). Keep branches short-lived and rebased frequently on mainline.

## 6. Canonical Manifest Schemas

The CLI auto-discovers `<path>/pipeline.json` and `<path>/ml_release.json` when `--pipeline` / `--ml-release` are omitted and skips manifest-specific checks cleanly when optional manifests are absent.

### 6.1 `pipeline.json` Schema
```json
{
  "artifact_strategy": "build_once_promote",
  "build_per_environment": false,
  "stages": [
    {"name": "build", "kind": "build", "depends_on": []},
    {"name": "test", "kind": "test", "depends_on": ["build"]},
    {
      "name": "deploy_prod",
      "kind": "deploy",
      "depends_on": ["test"],
      "deployment_strategy": "blue_green",
      "health_check": "/healthz",
      "rollback_enabled": true
    }
  ],
  "branching_policy": {
    "model": "trunk_based",
    "max_branch_age_days": 2,
    "integration_frequency_hours": 24,
    "long_lived_feature_branches": false
  }
}
```

- `artifact_strategy` (optional `str`): Use `"build_once_promote"`; `"rebuild_per_environment"` fails `CDP04`.
- `build_per_environment` (optional `bool`): Must be `false`; `true` fails `CDP04`.
- `stages` (optional `list[dict]`): Acyclic DAG of stages (`name`, `kind`, `depends_on`, optional `rebuilds_artifact`). Every deploy stage must transitively depend on both `build` and `test`/`verify` (`CDP04`) and declare `deployment_strategy` (`"blue_green"`, `"canary"`, or `"rolling"`), non-empty `health_check`, and `rollback_enabled: true` (`CDP06`).
- `branching_policy` (optional `dict`): Rejects `model: "gitflow"`, `long_lived_feature_branches: true`, `max_branch_age_days > 3`, and `integration_frequency_hours > 24` (`CDP06`). Non-positive or boolean numeric limits fail closed with exit `2` (`INVALID_MANIFEST`).
- `cd4ml` (optional `dict`): Optional embedded CD4ML release block audited under `CDP05`.

### 6.2 `ml_release.json` Schema
```json
{
  "model_name": "fraud-scorer",
  "code_commit": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0",
  "dataset_version": "v2026.06.01",
  "dataset_hash": "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "model_checksum": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "evaluation_gate": {
    "passed": true,
    "metrics": {"f1": 0.94, "rmse": 0.11},
    "thresholds": {"f1": 0.90, "rmse": {"max": 0.15}}
  }
}
```

- `code_commit` (required `str`): 7–40 hex character git commit SHA.
- `dataset_version` / `dataset_hash` (at least one required `str`): Must be non-empty and non-floating (never `latest`, `dev`, `none`, `unversioned`).
- `model_checksum` (required `str`): 64-hex SHA-256 checksum (`sha256:<64hex>` or `<64hex>`).
- `evaluation_gate` (required `dict`): Must have `passed: true`, non-empty `metrics` and `thresholds`, every thresholded metric present, and all bounds satisfied (numeric threshold enforces `metric >= threshold`; object `{"min"?: num, "max"?: num}` enforces lower/upper bounds).

## 7. Concrete Before/After Refactors (`CDP01`–`CDP06`)

### 7.1 Floating Base Image & Unpinned CI Action (`CDP01`)
**Before (Fails `CDP01`):**
```dockerfile
FROM python:latest
```
```yaml
- uses: actions/checkout@v4
```
**After (Passes `CDP01`):**
```dockerfile
FROM --platform=linux/amd64 python:3.11.9-slim AS builder
FROM builder
```
```yaml
- uses: actions/checkout@b4ffde65f46336ab88eb53be808477a3936bae11 # v4.1.1
```

### 7.2 Unpinned Dependencies & Lockless Installs (`CDP02`)
**Before (Fails `CDP02`):**
```text
requests>=2.31
flask
```
```dockerfile
RUN pip install --index-url https://pypi.example.org/simple flask
```
**After (Passes `CDP02`):**
```text
requests==2.32.3
flask==3.0.3
```
```dockerfile
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
```

### 7.3 Imperative Snowflake / Mutable Server Commands (`CDP03`)
**Before (Fails `CDP03` in Dockerfiles, CI YAML, or `deploy/`/`ops/`/`infra/`/`release/`/`.sh`/`.bash` scripts):**
```bash
curl -fsSL https://downloads.example.org/install.sh | /usr/bin/env bash
apk --no-cache upgrade
ssh deploy@example.com "cd /srv/app && git pull && apt-get upgrade -y"
```
**After (Passes `CDP03`):**
```bash
curl -fsSL https://downloads.example.org/tool-1.4.2.tgz -o tool.tgz
sha256sum -c tool.tgz.sha256
apk add --no-cache curl=8.5.0-r0
```

### 7.4 Unverified Direct Deploy & Rebuild-Per-Environment (`CDP04`)
**Before (Fails `CDP04` — Deploy Skips Test & Rebuilds Image):**
```yaml
jobs:
  build:
    steps:
      - run: docker build -t app:1.0 .
  test:
    needs: build
    steps:
      - run: pytest
  deploy_prod:
    needs: build
    steps:
      - run: docker build -t app:prod .
```
**After (Passes `CDP04` — Acyclic `build -> test -> deploy` Promoting Tested Digest):**
```yaml
jobs:
  build:
    steps:
      - run: docker build -t app:1.0 .
  test:
    needs: build
    steps:
      - run: pytest
  deploy_prod:
    needs: [build, test]
    steps:
      - run: ./scripts/promote_digest.sh
```

### 7.5 Unversioned CD4ML Release Manifest (`CDP05`)
**Before (Fails `CDP05` — Floating Dataset, Missing Checksum, Failing Threshold):**
```json
{
  "model_name": "fraud-scorer",
  "code_commit": "main",
  "dataset_version": "latest",
  "evaluation_gate": {
    "passed": true,
    "metrics": {"f1": 0.82},
    "thresholds": {"f1": 0.90}
  }
}
```
**After (Passes `CDP05`):** Pin `code_commit` to a 7–40 hex SHA, pin `dataset_version` / `dataset_hash`, record the 64-hex `model_checksum`, and block release until every metric meets its threshold with `passed: true` (as shown in Section 6.2).

### 7.6 Unsafe Cut-Over & Stale Branching Policy (`CDP06`)
**Before (Fails `CDP06` — Missing Rollback Strategy & Git-flow Policy):**
```json
{
  "stages": [
    {"name": "build", "kind": "build", "depends_on": []},
    {"name": "test", "kind": "test", "depends_on": ["build"]},
    {"name": "deploy", "kind": "deploy", "depends_on": ["test"], "rollback_enabled": false}
  ],
  "branching_policy": {
    "model": "gitflow",
    "max_branch_age_days": 14,
    "integration_frequency_hours": 168,
    "long_lived_feature_branches": true
  }
}
```
**After (Passes `CDP06`):** Configure `"deployment_strategy": "blue_green"`, `"health_check": "/healthz"`, `"rollback_enabled": true`, and trunk-based branching (`max_branch_age_days <= 3`, `integration_frequency_hours <= 24`, `long_lived_feature_branches: false`).

## 8. Deterministic CLI Contract (`check_delivery_pipeline.py`)

```bash
# Full repository audit (auto-discovers pipeline.json, ml_release.json, Dockerfiles, CI YAML, deps, deploy scripts)
python3 -B scripts/check_delivery_pipeline.py . --strict --json

# Explicit manifests
python3 -B scripts/check_delivery_pipeline.py . --pipeline pipeline.json --ml-release ml_release.json --json

# Diff-scoped file checks (CDP01-CDP04) + manifest-wide governance (CDP04-CDP06)
python3 -B scripts/check_delivery_pipeline.py . --diff-only --base-ref HEAD --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more `CDP01`–`CDP06` violations emitted as exact 6-key findings (`severity`, `code`, `wall`, `path`, `message`, `instruction`).
- **Exit `2`:** Fail-closed operational, schema, JSON/TOML syntax, invalid numeric policy limit, symlink-escape, invalid `--base-ref`, or non-git `--diff-only` error (valid JSON on `stdout` whenever `--json` is passed).

## 9. Read-Only Sub-Agent Specification

- **Persona:** *Continuous Delivery & Pipeline Reproducibility Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Read Dockerfiles, CI workflows, dependency files, deploy scripts, `pipeline.json`, and `ml_release.json`; run `check_delivery_pipeline.py` read-only and propose minimal pinning, immutability, DAG gating, and rollback refactors.
- **Hard Boundary:** Zero write permissions to push container images, trigger deployments, bypass build/test gates, weaken CD4ML evaluation thresholds, or disable rollback verification.
