---
name: mosan-core
description: >-
  Shared zero-dependency cognitive memory, append-only SiLA ledgers, concurrency-safe
  relational OSGM + Edge-First Ghost Node seeding, scope-separated Adaptive Lenses, and
  Two-Gate Adversarial Critics for any agent or workflow in the suite.
---

# `mosan-core` — Shared Agent Cognitive Engine

Use `mosan-core` from any Python agent (`import mosan_core`), CLI hook, or CLI subagent (`bin/mosan`) to eliminate intra-run context dilution and cross-run amnesia without adding third-party runtime dependencies.

## 1. Python Library Usage (Recommended for Hexagonal Repos)

Import strictly inside `adapters/outbound/` or `bootstrap.py` to preserve host hexagonal contracts:

```python
from pathlib import Path
from mosan_core import LensName, OutcomeStatus, create_mosan_runtime

rt = create_mosan_runtime(Path(".mosan"))
lesson, redactions = rt.memory.store_lesson(
    tenant_id="org",
    workspace_id="service-a",
    profile_tag="py3.13-hex-stdlib",
    error_taxonomy="ERR_GRPC_DEADLINE",
    source_run_id="run_0001",
    outcome_status=OutcomeStatus.VERIFIED_FIX,
    raw_lesson_text="Configure grpc.WithDefaultServiceConfig retry budget for v1.68.",
    toolchain_epoch="sha256:abc",
)
hits = rt.memory.recall(
    tenant_id="org",
    workspace_id="service-a",
    profile_tag="py3.13-hex-stdlib",
    query="grpc-go v1.68 ERR_GRPC_DEADLINE",
    current_toolchain_epoch="sha256:abc",
)
```

## 2. CLI Usage (Subagents, Hooks & Non-Python Agents)

```bash
# Start a new SiLA cycle ledger
bin/mosan --state-dir .mosan ledger start --tenant-id org --workspace-id svc-a --lens HAWK

# Store & recall redacted, utility-ranked strategic lessons
bin/mosan --state-dir .mosan memory store --tenant-id org --workspace-id svc-a \
  --profile-tag py3.13 --error-taxonomy ERR_TIMEOUT --run-id run_0001 --text "Fix retry budget"
bin/mosan --state-dir .mosan memory recall --tenant-id org --workspace-id svc-a \
  --profile-tag py3.13 --query "ERR_TIMEOUT retry"

# Register manifest, record OSGM transition, and plan via positive A* + Virtual Ghost Bridge
bin/mosan --state-dir .mosan graph manifest --tenant-id org --workspace-id svc-b \
  --profile-family python --build-system uv --deps "pytest,ruff,pyright"
bin/mosan --state-dir .mosan graph plan --tenant-id org --workspace-id svc-b \
  --stage unit_test --build-system uv --error ERR_TIMEOUT --lens HAWK

# Run deterministic Gate 2 Anti-Fake-Green verification on a diff
bin/mosan --state-dir .mosan critic gate2 --target-id run_0001 \
  --diff-file /tmp/candidate.diff --executed-tools pytest,ruff --required-tools pytest,ruff,pyright
```

## 3. Core Invariants
- **Zero third-party runtime deps (`dependencies = []`)** — pure Python 3.12+/3.13 stdlib.
- **Hard anti-ghost DB guard:** `CHECK (is_ephemeral = 0)` prevents ephemeral sibling priors from ever persisting.
- **Hard redaction DB guard:** `CHECK (redaction_verified = 1)` + deterministic secret/PII scrubber blocks credential leakage across pools.
- **Out-of-band HITL directives:** Rejects control files residing inside untrusted repo/worktree trees and supports HMAC-SHA256 verification (`MOSAN_DIRECTIVE_KEY`).
