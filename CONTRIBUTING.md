# Contributing to Agent Skills

Thank you for contributing! Every skill in this repository follows a self-contained top-level package layout with zero third-party Python dependencies.

## Skill Package Layout

```text
<skill-name>/
├── SKILL.md          # Required: YAML frontmatter (`name`, `description`) + instructions
├── references/       # Optional: Flat, one-level deep domain guides loaded on demand
├── lenses/           # Optional: Focused review lenses
└── scripts/          # Optional: Pure-stdlib Python (3.11+) deterministic CLI gates
```

## Repository Structure

- **Root skill directories (`<skill-name>/`)**: Canonical source for all skills.
- **Single source of truth (`.claude-plugin/marketplace.json`)**: Defines plugin collections, versions, and skill membership (`./<skill-name>`).
- **Store copy (`scripts/listings.json`)**: Display names, short descriptions, categories, and starter prompts for generated plugin manifests.
- **Generated artifacts (never hand-edit)**:
  - IDE symlink mirrors: `.claude/skills/`, `.cursor/skills/`, `.windsurf/skills/`, `.pi/skills/`, `.agents/skills/`
  - Self-contained plugin trees: `plugins/<collection>/` and `plugins/agent-skills/` (real copies of skills, zero symlinks)
  - Multi-harness marketplaces: `.agents/plugins/marketplace.json`, `.cursor-plugin/marketplace.json`, `.grok-plugin/marketplace.json`, `gemini-extension.json`

After adding, removing, or editing any skill, regenerate the IDE mirrors and plugin trees:

```bash
python3 -B scripts/sync_ide_skills.py
```

## Authoring Rules

1. **Tool-Agnostic & Portable:** Keep `SKILL.md` independent of proprietary host-IDE internals, model names, or private trackers.
2. **Concise Progressive Disclosure:** Keep `SKILL.md` crisp and move long checklists, schemas, and examples into `references/`.
3. **Zero-Leak Discipline:** Never commit corporate domains, private tracker IDs, internal hostnames, personal home paths, or credentials.
4. **Python Style:** Follow PEP 8 (`4-space` indentation, module/function docstrings, lazy `%`-formatted `logging`, pure stdlib).

## Local Verification Gate

Before committing any change, regenerate mirrors/plugins and pass the full strict validation suite:

```bash
python3 -B scripts/sync_ide_skills.py
python3 -B scripts/validate_skills.py --strict --run-scripts
```
