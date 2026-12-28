---
name: competitive-and-tool-evaluation
description: >-
  Portable synthesis rubric for evaluating research papers, open-source
  repositories, vendor tools, or architectural proposals against an existing
  baseline. Structures decisions around Core Thesis, Concrete Delta,
  1P/License/Clean-Room boundaries, ~75–80% Reuse Gravity, and phased
  Implementation Waves. Use when evaluating external tech, papers, libraries,
  or build-vs-buy options. Do not use for line-by-line PR reviews or prose
  rewriting.
---

# Competitive & Tool Evaluation Rubric

Portable, tool-agnostic decision framework for evaluating research papers, external repositories, frameworks, or vendor capabilities without falling for hype or triggering unnecessary rebuilds.

## 1. Evaluation Structure (Required 5 Sections)

Always organize the evaluation in this exact sequence:

### 1. Core Thesis & Verified Mechanics
- State in 2–3 sentences what the candidate actually does at the mechanism level (algorithms, runtime contracts, data flow, failure modes).
- Explicitly separate **Verified Mechanics** (observed in code, benchmarks, or primary specs) from **Marketing / Unverified Claims**.

### 2. Concrete Delta vs. Current Baseline
- Compare against what already exists today across concrete dimensions:

| Dimension | Current Baseline | Candidate | Verified Delta |
|---|---|---|---|
| Capability / Quality | ... | ... | ... |
| Latency / Cost / Ops Burden | ... | ... | ... |
| Failure Modes & Blast Radius | ... | ... | ... |
| Integration / Migration Cost | ... | ... | ... |

- If the delta is incremental or cosmetic, say so plainly.

### 3. Compliance, Licensing & Data Boundaries
- **1P-Only Data Boundary:** Can this run 100% inside approved 1P infrastructure with zero corporate/customer data leaving to external clouds or 3P LLM APIs?
- **License & Clean-Room Hygiene:** Identify exact software, dataset, and model licenses (reserve "open source" strictly for software/docs; use "open-weight models" and "open datasets" for weights/data). Flag GPL/AGPL/non-commercial restrictions or clean-room reimplementation requirements.
- **Supply-Chain & Maintenance Risk:** Bus factor, release cadence, native binary/runtime dependencies, and security posture.

### 4. ~75–80% Reuse Gravity Check (Adopt vs. Wrap vs. Absorb vs. Reject)
Apply a strict build-vs-absorb test before recommending net-new engineering:
- **Adopt / Wrap** if an existing internal or approved tool covers ~75–80%+ of the need with low glue cost.
- **Absorb Pattern Only (Clean-Room)** if only 1–2 ideas/invariants are high-leverage and the surrounding framework adds bloat.
- **Reject / Defer** if the candidate solves a secondary bottleneck ("meta-tooling detour") while higher-priority production/customer work waits.

### 5. Phased Implementation Waves & Go/No-Go Gate
If recommending adoption or absorption, break execution into small reversible waves:
- **Wave 1 (Reversible Spike / Proof):** Smallest experiment that tests the riskiest assumption; define explicit **Pass Criteria** and **Kill Criteria** before expanding scope.
- **Wave 2 (Scoped Integration):** Wire into one real workflow with contract tests and rollback path.
- **Wave 3 (Hardening & Scale):** Only after Wave 2 proves measurable delta in production or benchmark evidence.

## 2. Recommendation Verdict

Open the evaluation with a one-line recommendation: **`ADOPT`**, **`ABSORB_PATTERN`**, **`SPIKE_FIRST`**, or **`REJECT`** — followed by the single strongest reason.
