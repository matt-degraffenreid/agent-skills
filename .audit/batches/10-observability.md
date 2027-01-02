# Batch Manifest: `10-observability`

- **Batch Name:** `10-observability`
- **Category:** `observability` — Observability and eval-ops (Full category)
- **Category Scope:** Tracing, monitoring, and production evaluation for live agent runs: capture every step, tool call, and token, then score and debug in the loop. Distinct from the fixed-task benchmarks above—this is what you run against your own traffic.
- **Project Count:** 4
- **Stars Range:** 39,111 – 12,829 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 174 | **Langfuse** | [`langfuse/langfuse`](https://github.com/langfuse/langfuse) | slightly complex | open-source | TypeScript/JavaScript | 39,111 | `evals`, `typescript` |
| 2 | 175 | **MLflow** | [`mlflow/mlflow`](https://github.com/mlflow/mlflow) | complex | open-source | Python | 30,611 | `evals`, `python` |
| 3 | 176 | **Opik** | [`comet-ml/opik`](https://github.com/comet-ml/opik) | slightly complex | open-source | Python | 23,733 | `evals`, `python` |
| 4 | 177 | **Arize Phoenix** | [`Arize-ai/phoenix`](https://github.com/Arize-ai/phoenix) | slightly complex | restricted (Elastic-2.0) | Python | 12,829 | `evals`, `python` |

## Project Details

### 1. Langfuse (`langfuse/langfuse`)
- **Repo URL:** https://github.com/langfuse/langfuse
- **Category:** `observability` (Observability and eval-ops)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (tracing + evals platform)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 39,111
- **Tags:** `evals`, `typescript`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Docs](https://langfuse.com/docs)
- **Description:** Open-code LLM engineering platform: full-trace observability, online and offline evals, prompt management, and cost metrics for agent runs in production—the monitoring layer most harnesses lack out of the box.

### 2. MLflow (`mlflow/mlflow`)
- **Repo URL:** https://github.com/mlflow/mlflow
- **Category:** `observability` (Observability and eval-ops)
- **Complexity Tier:** `complex` (rank 4/4) — complex (full ML + GenAI platform)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 30,611
- **Tags:** `evals`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Docs](https://mlflow.org)
- **Description:** Mature ML platform now covering GenAI: MLflow Tracing captures every agent step, tool call, and token, with built-in LLM evals and prompt versioning—observability for teams already standardized on MLflow.

### 3. Opik (`comet-ml/opik`)
- **Repo URL:** https://github.com/comet-ml/opik
- **Category:** `observability` (Observability and eval-ops)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (tracing + evals platform)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 23,733
- **Tags:** `evals`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Docs](https://www.comet.com/docs/opik/)
- **Description:** Comet's open-source agent observability and evaluation platform: tracing, scoring, and experiment comparison with the whole core feature set free to self-host under Apache-2.0.

### 4. Arize Phoenix (`Arize-ai/phoenix`)
- **Repo URL:** https://github.com/Arize-ai/phoenix
- **Category:** `observability` (Observability and eval-ops)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (local-first tracing + evals)
- **License Status:** `restricted (Elastic-2.0)`
- **Language:** Python
- **Stars:** 12,829
- **Tags:** `evals`, `python`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Docs](https://arize.com/docs/phoenix)
- **Description:** Arize's source-available, local-first tracing and eval layer: run it on your laptop or your own infra, and graduate to the managed Arize AX platform only when you need it.
