---
name: factory-postmortem-audit
description: >-
  Portable, tool-agnostic reasoning rubric for auditing autonomous software
  pipeline or assembly-line postmortem telemetry (JSON or Markdown summaries).
  Classifies failure modes, traces bounce and rework attribution, calibrates
  gate false positives, ranks step/token waste hotspots, and routes fixes to
  the right architectural layer (Tool, Skill, Sub-Agent, or Infra). Use when
  analyzing pipeline postmortems or recurring automation friction. Do not use
  for single-PR code reviews or editing pipeline runtime code directly.
---

# Pipeline & Assembly-Line Postmortem Audit

Portable, tool-agnostic rubric for analyzing postmortem telemetry, trajectory error counts, and rework logs from any autonomous multi-stage build/review pipeline—without coupling the analysis to internal implementation details.

## 1. Failure Mode Taxonomy

Classify every recorded failure or station bounce into exactly one primary bucket before proposing fixes:

| Category | Signal | Typical Root Cause |
|---|---|---|
| **Contract / Schema Violation** | Invalid JSON fields, missing required keys, bad enum strings, wrong CLI flags | Unenforced prose rules that belong in strict tool schemas or validators |
| **Ambient / Path Drift** | Repeated file-not-found, stale paths, concurrent edit collisions, wrong CWD | Missing atomic state tool or stale documentation/prompt references |
| **Gate False Positive** | Policy/hook blocks a legitimate read-only or required station command | Overly broad string-matching guard lacking explicit allowlisted operations |
| **Capability / Routing Mismatch** | Disallowed subagent names, skill names invoked as agents, wrong model tier | Missing enum allowlist or unclear specialist boundaries |
| **Real Implementation Defect** | Genuine logic bug, security flaw, broken test, or contract mismatch caught in review | Missing shift-left static check or underspecified story acceptance criteria |
| **External / Environment Flake** | Rate limit (429), transient network/quota error, missing host binary | Missing backoff/cache fallback or host preflight verification |

## 2. Bounce & Rework Attribution (Shift-Left Analysis)

For every rework cycle (for example, Review -> Fix -> Re-Review):
1. **Injection Stage vs. Detection Stage:** Identify where the defect entered (spec, architecture, implementation, test authoring) vs. where it was caught.
2. **Repeat-Offender Count:** Group recurring bounce reasons across runs. Any defect pattern appearing `>= 3` times across runs is a **systemic shift-left candidate** (move detection earlier into a deterministic pre-check or typed tool), not an individual agent prompt tweak.
3. **False-Positive Cost:** Separate valid catches (which protected quality) from false positives (which burned cycles without finding a real defect). Never weaken a valid safety gate to hide real defects.

## 3. Waste Hotspot Ranking

Rank friction sources by **Impact = Frequency × Rework Cost × Blast Radius**:
- Highlight top 3–5 concrete error signatures with exact counts and observed step/turn overhead from the telemetry input.
- Separate **Measured Fact** (exact counts present in the telemetry) from **Hypothesis** (suspected cause not directly logged). Never extrapolate unobserved counts.

## 4. Layer-Routed Remediation Backlog

Route every recommended fix to the single cleanest architectural layer (never duplicate the same constraint across layers):

| Remediation Layer | When to Route Here |
|---|---|
| **Tool Schema / Validator** | Deterministic input rules, enum allowlists, atomic file/state mutations, structured error payloads |
| **Shift-Left Check / Hook** | Fast deterministic checks (lint, AST, generated-file drift, secret/leak scan) before expensive review cycles |
| **Portable Skill** | Cross-cutting reasoning, grading, or formatting guidance that stays tool-agnostic |
| **Sub-Agent Scope / Isolation** | Narrowing over-broad toolsets, stripping constant-skill prompt bloat, enforcing read-only isolation |
| **Host / Environment Infra** | Missing binaries, PATH/cache traps, quota/backoff defaults |

## 5. Audit Output Format

Deliver a concise report containing:
1. **Executive Verdict:** Top 3 systemic bottlenecks ranked by measured impact.
2. **Failure & Bounce Breakdown Table:** Category, measured count, affected stage, and shift-left verdict.
3. **Gate Calibration Findings:** Confirmed true-positive guards to preserve vs. verified false positives to tighten.
4. **Prioritized Action Plan:** Smallest high-leverage waves grouped by owning boundary (keeping standalone apps/plugins decoupled), with explicit verification criteria for each fix.
