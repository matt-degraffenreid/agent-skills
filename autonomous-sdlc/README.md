# Autonomous SDLC Pipeline Skills

10 stage-specific skills for operating and auditing a multi-stage autonomous software delivery assembly line from ticket intake through architecture, DAG sharding, TDD implementation, adversarial QA, orchestration, spin watchdogs, UX/docs parity, and postmortem distillation.

## Install

```bash
# Claude Code marketplace
/plugin install autonomous-sdlc-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain autonomous-sdlc
python3 -B scripts/sync_skills.py --target agents --domain autonomous-sdlc --apply
```

## Included Skills

- [`pm-bot`](./skills/pm-bot/SKILL.md) — Stage 1 intake triage, XY-problem discovery, and 9-section `CAP-n` PRD synthesis
- [`codebase-recon`](./skills/codebase-recon/SKILL.md) — Stage 1.5 deterministic symbol/caller/monolith (`>500` LOC) and worktree trap reconnaissance
- [`architect-bot`](./skills/architect-bot/SKILL.md) — Stage 2 decisive TDDs, two-way door reversibility, typed ports, and env/API parity
- [`po-sm-sharding`](./skills/po-sm-sharding/SKILL.md) — Stage 2.5 atomic `tickets.toml` DAG sharding, prefactor-first ordering, and YAGNI trimming
- [`dev-station`](./skills/dev-station/SKILL.md) — Stage 3 TDD craftsmanship, Functional Core / Imperative Shell, loopback testing & anti-vibe checks
- [`qa-station`](./skills/qa-station/SKILL.md) — Stage 3 read-only QA audit, fuzzing, DAMP assertions & `[P0|P1]` defect triage
- [`factory-orchestrator`](./skills/factory-orchestrator/SKILL.md) — Serialized tick loop, warm-rework caps, quota routing & Priority-0 QA preemption
- [`spin-watchdog`](./skills/spin-watchdog/SKILL.md) — Transcript spin-loop detection, risk-tiered cliff budgets & 2-strike resets
- [`ux-and-docs`](./skills/ux-and-docs/SKILL.md) — Angular Material 3, a11y contrast, safe DOM/iframe bridges & 2-page runbooks
- [`factory-postmortem-audit`](./skills/factory-postmortem-audit/SKILL.md) — Pipeline postmortem telemetry audit, bounce attribution & layer routing
