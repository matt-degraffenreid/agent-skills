# Batch Manifest: `11-research-task`

- **Batch Name:** `11-research-task`
- **Category:** `research-task` — Research and task-specific harnesses (Full category)
- **Category Scope:** Deep research, document QA, and domain-specific agent loops.
- **Project Count:** 6
- **Stars Range:** 86,834 – 255 (captured 2026-12-27)
- **Source:** [https://github.com/RyanAlberts/best-of-Agent-Harnesses](https://github.com/RyanAlberts/best-of-Agent-Harnesses) @ `50e8fcd02e99` ([live catalog](https://ryanalberts.github.io/best-of-Agent-Harnesses/))

## Summary Table

| # | Global # | Name | GitHub Repo | Complexity Tier | License Status | Language | Stars | Tags |
|---:|---:|---|---|---|---|---|---:|---|
| 1 | 178 | **DeerFlow** | [`bytedance/deer-flow`](https://github.com/bytedance/deer-flow) | complex | open-source | Python | 86,834 | `memory`, `multi-agent`, `sandbox`, `python` |
| 2 | 179 | **gpt-researcher** | [`assafelovic/gpt-researcher`](https://github.com/assafelovic/gpt-researcher) | complex | open-source | Python | 31,367 | `multi-agent`, `python` |
| 3 | 180 | **AutoResearchClaw** | [`aiming-lab/AutoResearchClaw`](https://github.com/aiming-lab/AutoResearchClaw) | complex | unknown | unspecified | 15,135 | `multi-agent` |
| 4 | 181 | **MiroThinker** | [`MiroMindAI/MiroThinker`](https://github.com/MiroMindAI/MiroThinker) | slightly complex | unknown | unspecified | 8,463 | `evals` |
| 5 | 182 | **openagents** | [`OpenAgentsInc/openagents`](https://github.com/OpenAgentsInc/openagents) | complex | open-source | unspecified | 519 | — |
| 6 | 183 | **Jev Social** | [`socai-io/jev-social`](https://github.com/socai-io/jev-social) | mostly simple | open-source | TypeScript/JavaScript | 255 | `browser`, `cli`, `typescript` |

## Project Details

### 1. DeerFlow (`bytedance/deer-flow`)
- **Repo URL:** https://github.com/bytedance/deer-flow
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (sandboxes, memory, subagents — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 86,834
- **Tags:** `memory`, `multi-agent`, `sandbox`, `python`
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Project README](https://github.com/bytedance/deer-flow#readme)
- **Description:** ByteDance's long-horizon research **harness**: a LangGraph-based agent loop that researches, codes, and creates using sandboxes, memory, tools, and subagents behind a message gateway—an alternative to the reference gpt-researcher stack for multi-hour tasks.

### 2. gpt-researcher (`assafelovic/gpt-researcher`)
- **Repo URL:** https://github.com/assafelovic/gpt-researcher
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (deep research, multi-agent — product suite)
- **License Status:** `open-source`
- **Language:** Python
- **Stars:** 31,367
- **Tags:** `multi-agent`, `python`
- **Autonomy / Recovery:** `bounded` / `retry`
- **Example Reference:** [Multi-agent LangGraph walkthrough](https://github.com/assafelovic/gpt-researcher/blob/master/docs/blog/2024-05-19-gptr-langgraph/index.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`basic`, lifecycle_hooks=`partial`, prompt_optimization=`configurable`, build_vs_buy=`blueprint`
- **Description:** Autonomous deep-research agent: web + local sources, citation-grounded reports, multi-agent and deep-research modes. The reference open-source research harness.

### 3. AutoResearchClaw (`aiming-lab/AutoResearchClaw`)
- **Repo URL:** https://github.com/aiming-lab/AutoResearchClaw
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (autonomous research, multi-agent debate — product suite)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 15,135
- **Tags:** `multi-agent`
- **Autonomy / Recovery:** `n/a` / `n/a`
- **Example Reference:** [Project README](https://github.com/aiming-lab/AutoResearchClaw#readme)
- **Description:** Fully autonomous, self-evolving research **harness**: multi-agent debate and citation verification carry a project from idea to a written paper without a human in the loop.

### 4. MiroThinker (`MiroMindAI/MiroThinker`)
- **Repo URL:** https://github.com/MiroMindAI/MiroThinker
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `slightly complex` (rank 3/4) — slightly complex (benchmark-tuned research loop)
- **License Status:** `unknown`
- **Language:** unspecified
- **Stars:** 8,463
- **Tags:** `evals`
- **Autonomy / Recovery:** `headless` / `retry`
- **Example Reference:** [Project README](https://github.com/MiroMindAI/MiroThinker#readme)
- **Description:** Deep-research **harness** tuned for long browsing-and-reasoning chains; benchmarked on BrowseComp, GAIA, and HLE by pairing a dedicated agent loop with its own MiroThinker models rather than bolting search onto a generic chat agent.

### 5. openagents (`OpenAgentsInc/openagents`)
- **Repo URL:** https://github.com/OpenAgentsInc/openagents
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `complex` (rank 4/4) — complex (platform, decentralized — product suite)
- **License Status:** `open-source`
- **Language:** unspecified
- **Stars:** 519
- **Tags:** none
- **Autonomy / Recovery:** `headless` / `resumable`
- **Example Reference:** [Production earning proof](https://github.com/OpenAgentsInc/openagents/blob/main/docs/reports/nexus/2026-04-23-autopilot-pylon-production-earning-proof.md)
- **Catalog Deep-Dive Ratings:** tooling_sandboxing=`basic`, context_memory=`strong`, lifecycle_hooks=`partial`, prompt_optimization=`unknown`, build_vs_buy=`blueprint`
- **Description:** Platform for autonomous agents and autopilot-style workflows; decentralized/Nostr-oriented (Pylon runtime, actively shipped in 2026).

### 6. Jev Social (`socai-io/jev-social`)
- **Repo URL:** https://github.com/socai-io/jev-social
- **Category:** `research-task` (Research and task-specific harnesses)
- **Complexity Tier:** `mostly simple` (rank 2/4) — mostly simple (bounded loop, read-only actions, local browser session)
- **License Status:** `open-source`
- **Language:** TypeScript/JavaScript
- **Stars:** 255
- **Tags:** `browser`, `cli`, `typescript`
- **Autonomy / Recovery:** `bounded` / `resumable`
- **Example Reference:** [Example report](https://github.com/socai-io/jev-social/blob/main/docs/example-report.md)
- **Description:** Local-first social media research agent for Instagram, TikTok, and LinkedIn. The **harness** is a bounded decide-act-observe loop: the agent picks a typed, read-only operation from the currently valid candidates, the socai CLI runs it in the user's own Chrome session and returns evidence, and the run ends on an explicit finish or a step cap, keeping partial evidence and recoverable checkpoints when access is blocked.
