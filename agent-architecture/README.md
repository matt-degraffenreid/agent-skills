# Agent Architecture Skills

2 architectural design skills for deciding between Tools, Skills, and Sub-Agents and integrating persistent cognitive memory and anti-fake-green critics.

## Install

```bash
# Claude Code marketplace
/plugin install agent-architecture-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain agent-architecture --apply
```

## Included Skills

- [`agent-authoring`](./skills/agent-authoring/SKILL.md) — Decision matrix and review rubric for Tools vs. Skills vs. Sub-Agents (`references/examples.md`)
- [`mosan-core`](./skills/mosan-core/SKILL.md) — Zero-dependency cognitive memory, append-only SiLA ledgers, OSGM graphs, and Gate 2 anti-fake-green critics
