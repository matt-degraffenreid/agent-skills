# Product, UX, and docs craft skills

3 skills for UX craft auditing, technical build-vs-buy evaluation, and developer documentation style and technical writing.

## Install

```bash
# Claude Code marketplace
/plugin install product-and-craft-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain product-and-craft --apply
```

## Included skills

Use the following skills for product, UX, and documentation quality:

- [`uxr-laws-of-ux`](./skills/uxr-laws-of-ux/SKILL.md) — All 20 Laws of UX, 8 Interface Implementation Requirements, Atomic Design & Material 3 / a11y audit
- [`competitive-and-tool-evaluation`](./skills/competitive-and-tool-evaluation/SKILL.md) — Evaluation rubric around Core Thesis, Concrete Delta, license boundaries & ~75–80% reuse gravity
- [`developer-docs-style`](./skills/developer-docs-style/SKILL.md) — Portable developer technical writing guidelines, editorial workflow, and deterministic `--diff-only` style gate ([`check_doc_style.py`](./skills/developer-docs-style/scripts/check_doc_style.py))
