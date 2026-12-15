# Product & UX Craft Skills

2 skills for UX craft auditing and technical build-vs-buy evaluation.

## Install

```bash
# Claude Code marketplace
/plugin install product-and-craft-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain product-and-craft --apply
```

## Included Skills

- [`uxr-laws-of-ux`](./skills/uxr-laws-of-ux/SKILL.md) — All 20 Laws of UX, 8 Interface Implementation Requirements, Atomic Design & Material 3 / a11y audit
- [`competitive-and-tool-evaluation`](./skills/competitive-and-tool-evaluation/SKILL.md) — Evaluation rubric around Core Thesis, Concrete Delta, license boundaries & ~75–80% reuse gravity
