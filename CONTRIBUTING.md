# Contributing to Agent Skills

Thank you for contributing! Every skill in this repository follows a self-contained package layout with zero third-party Python dependencies.

## Skill Package Layout

```text
<domain>/skills/<skill-name>/
├── SKILL.md          # Required: YAML frontmatter (`name`, `description`) + instructions
├── references/       # Optional: Flat, one-level deep domain guides loaded on demand
├── lenses/           # Optional: Focused review lenses
└── scripts/          # Optional: Pure-stdlib Python (3.11+) deterministic CLI gates
```

## Authoring Rules

1. **Tool-Agnostic & Portable:** Keep `SKILL.md` independent of proprietary host-IDE internals, model names, or private trackers.
2. **Concise Progressive Disclosure:** Keep `SKILL.md` crisp and move long checklists, schemas, and examples into `references/`.
3. **Zero-Leak Discipline:** Never commit corporate domains, private tracker IDs, internal hostnames, personal home paths, or credentials.
4. **Python Style:** Follow PEP 8 (`4-space` indentation, module/function docstrings, lazy `%`-formatted `logging`, pure stdlib).

## Local Verification Gate

Before committing any change, pass the full strict validation suite:

```bash
python3 -B scripts/validate_skills.py --strict --run-scripts
```
