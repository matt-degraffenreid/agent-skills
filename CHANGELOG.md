# Changelog

All notable changes to Agent Skills are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Breaking:** All 47 skill directories move from `<domain>/skills/<skill-name>/`
  to `<skill-name>/` at the repository root. If your scripts or agent configs
  reference a domain path or pass `claude --plugin-dir ./<domain>`, update those
  paths to `./<skill-name>/` or `./plugins/<collection>/`. See
  [Migrate from domain folders to the flat root layout](#migrate-from-domain-folders-to-the-flat-root-layout).
- **Breaking:** `.claude-plugin/marketplace.json` uses `"source": "./"` with
  explicit `"skills"` arrays for all four collections and sets
  `metadata.version` to `1.1.0`. Tools that read per-domain manifests from
  `./<domain>/.claude-plugin/plugin.json` must read from
  `./plugins/<collection>/.claude-plugin/plugin.json` instead. See
  [Migrate from domain folders to the flat root layout](#migrate-from-domain-folders-to-the-flat-root-layout).
- `scripts/sync_skills.py` reads collection membership from
  `.claude-plugin/marketplace.json` instead of scanning `<domain>/skills/`
  folders. Both short aliases (`--domain engineering`) and full collection names
  (`--domain engineering-skills`) are accepted.
- The architecture triage document is moved to `docs/architecture-triage.md`.
  Update any bookmarks or links to the previous filename.

### Removed

- **Breaking:** The top-level `engineering/`, `agent-architecture/`,
  `autonomous-sdlc/`, and `product-and-craft/` directories (including their
  per-domain `README.md` and `.claude-plugin/plugin.json` files) are removed.
  Use the generated bundles under `plugins/` instead. See
  [Migrate from domain folders to the flat root layout](#migrate-from-domain-folders-to-the-flat-root-layout).

### Added

- 47 portable skills across four collections (`engineering-skills`,
  `agent-architecture-skills`, `autonomous-sdlc-skills`, and
  `product-and-craft-skills`), including 27 pure-stdlib Python 3.11+
  deterministic CLI validation gates.
- `scripts/generate_plugins.py` and `scripts/sync_ide_skills.py` generate
  self-contained [Agent Plugins](https://agent-plugins.org/) v1.0.0 bundles
  under `plugins/` (including the all-in-one `plugins/agent-skills/` bundle),
  IDE symlink mirrors (`.claude/skills/`, `.cursor/skills/`,
  `.windsurf/skills/`, `.pi/skills/`, and `.agents/skills/`), and marketplace
  manifests for Codex (`.agents/plugins/marketplace.json`), Cursor
  (`.cursor-plugin/marketplace.json`), Grok Build
  (`.grok-plugin/marketplace.json`), and Gemini CLI (`gemini-extension.json`).
- `scripts/build_gemini_extension.py` packages `gemini-extension.json`,
  `LICENSE`, `README.md`, and `skills/` into a release `.tar.gz` archive for
  Gemini CLI.
- `scripts/listings.json` defines display names, short descriptions, categories,
  and starter prompts for generated plugin manifests.

### Security

- `SECURITY.md` documents vulnerability reporting and confirms that all bundled
  scripts run on the Python 3.11+ standard library with zero third-party
  dependencies.
- `scripts/validate_skills.py` checks repository files for credential leaks,
  non-RFC-8259 JSON constants (`NaN` and `Infinity`), dangling or escaping
  symlinks, and out-of-bounds relative links.

[Unreleased]: https://github.com/matt-degraffenreid/agent-skills/compare/b3fa9e5...HEAD

---

## Migrate from domain folders to the flat root layout

Applies to anyone who cloned this repository before commit `84120ed`, invoked
bundled scripts through `<domain>/skills/<skill-name>/scripts/`, or loaded a
local plugin with `claude --plugin-dir ./<domain>`. Expect about 5 minutes.

### Before you begin

- Confirm your working tree is clean (`git status` reports no uncommitted
  changes).
- Confirm Python 3.11 or later is installed (`python3 --version`).

### Update your local setup

1. Pull the latest `main` branch:

   ```bash
   git pull origin main
   ```

2. Regenerate the IDE skill symlinks and self-contained plugin bundles:

   ```bash
   python3 -B scripts/sync_ide_skills.py
   ```

   The command prints `OK` for all five IDE directories and reports 4
   collections (47 skill copies) plus the `agent-skills` bundle.

3. Update any local Claude Code `--plugin-dir` commands to point to `plugins/`:

   ```bash
   # Before
   claude --plugin-dir ./engineering

   # After
   claude --plugin-dir ./plugins/engineering-skills
   ```

4. Update any direct paths to skill files or CLI gates by removing
   `<domain>/skills/`:

   ```bash
   # Before
   python3 -B engineering/skills/spec-driven-design/scripts/check_sdd_spec.py --help

   # After
   python3 -B spec-driven-design/scripts/check_sdd_spec.py --help
   ```

5. Optional: if you previously installed skills into global agent directories
   with `scripts/sync_skills.py`, re-sync with `--force` to replace stale
   symlinks or copies:

   ```bash
   python3 -B scripts/sync_skills.py --target agents --force --apply
   ```

### Verify the migration

Run the strict validation suite from the repository root:

```bash
python3 -B scripts/validate_skills.py --strict --run-scripts
```

Confirm that the command exits `0` and prints:

```text
Validation PASSED: skills=47 files=437 errors=0 warnings=0
```

### Roll back

To return to the previous domain-folder layout, check out the last pre-migration
commit and re-sync your local agent directories:

```bash
git checkout a0712ef
python3 -B scripts/sync_skills.py --target agents --force --apply
```

Any global symlinks created under `~/.agents/skills/` (or `~/.claude/skills/`)
must be overwritten with `--force` so they point back to `<domain>/skills/`.

### What's next

- See the [README](README.md) for updated multi-harness installation commands.
- See the [Contributing guide](CONTRIBUTING.md) for the flat skill authoring
  and generator workflow.
