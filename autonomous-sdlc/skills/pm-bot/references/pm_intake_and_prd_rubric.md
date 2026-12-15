# PM Intake & PRD Rubric (`spec-and-slice` Alignment)

Reference checklist for Stage 1 PM Bot (`skills/pm-bot/SKILL.md`).

## 1. `spec-and-slice` Alignment
- **Intake Mode (`mode=intake`):** Isolate underspecified scope, target environment (`prod` vs `dev`), and external API/contract gaps without inventing defaults. Keep questions to 3–5 numbered items (`<=120` words, plain list, no bold rubric labels).
- **PRD Mode (`mode=prd`):** Update the spec kernel first, then emit the 9-section PRD where every functional requirement, wire contract, security invariant, and operational probe carries a sequential `CAP-n` ID (`CAP-1`, `CAP-2`, ...) that flows unchanged into `architecture.md`, `test-design.md`, and `tickets.toml`.
- **Finalize Lenses:** Run synchronous `finalize` reviewer lenses (`api-contract-audit` and `deliverable-gates`) before publishing the PRD.

## 2. Security & Prompt-Boundary Invariants
- Wrap untrusted tracker titles, descriptions, and comments with `delimit_untrusted()` (`<untrusted_tracker_data>`) **strictly** when interpolating into LLM prompts.
- Never apply XML prompt delimiters to persisted domain strings, state-store values, or outbound REST/gRPC/doc payloads.
- Never hardcode personal emails, user home paths, or environment-specific doc/component IDs in skill files or prompt templates; read principals and targets from `config.toml`.

## 3. Clarification Budget & Repo Routing Hygiene
- Enforce `config.tracker.max_qa_rounds`: if `qa_rounds < max_qa_rounds` and core blockers remain, post a follow-up (`[PM-BOT: FOLLOW_UP_QUESTIONS]`); once `qa_rounds >= max_qa_rounds`, synthesize the PRD and list open assumptions explicitly.
- Exclude bot-authored marker comments (`[PM-BOT: ...]`) when resolving target repository directives so embedded document URLs never false-trigger short repo aliases.

## 4. 9-Section PRD Verification Checklist
1. Executive Summary & TL;DR (`<25` words plain sentence for tracker handoff)
2. Problem Statement (Root Problem `X`, validated against XY-problem check)
3. Goals, Non-Goals & Target Environment (`prod` vs `dev`, explicit assumptions)
4. User Journeys & Numbered Capabilities (`CAP-1`..`CAP-N`)
5. External API, Data & Wire Contracts (methods, paths, auth, canonical env vars)
6. Failure Mode Pre-Mortem (empty/malformed inputs, retries, timeouts, teardown)
7. Architecture Reversibility (Two-Way vs One-Way Door classification)
8. Success & Guardrail Metrics (HEART framework + `[L, U]` confidence intervals)
9. Launch Readiness, AI Safety, Privacy/PII Retention & i18n/a11y
