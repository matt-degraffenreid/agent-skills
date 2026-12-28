#!/usr/bin/env python3
# Copyright 2026 agent-skills contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Syncs root skill symlinks into IDE directories and regenerates plugins.

Discovers every top-level directory containing `SKILL.md` at the repository
root, creates relative symlinks in `.claude/skills/`, `.cursor/skills/`,
`.windsurf/skills/`, `.pi/skills/`, and `.agents/skills/`, verifies zero
broken links, and runs `scripts/generate_plugins.py`.

Typical usage example:

    python3 -B scripts/sync_ide_skills.py
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import os
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True

_SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import generate_plugins  # noqa: E402

IDE_SKILL_DIRS: tuple[str, ...] = (
    '.claude/skills',
    '.cursor/skills',
    '.windsurf/skills',
    '.pi/skills',
    '.agents/skills',
)


def discover_root_skills(root: pathlib.Path) -> list[str]:
    """Returns sorted top-level skill directory names containing SKILL.md."""
    skills: list[str] = []
    for entry in sorted(root.iterdir()):
        if entry.name.startswith('.') or entry.is_symlink():
            continue
        if entry.is_dir() and (entry / 'SKILL.md').is_file():
            skills.append(entry.name)
    return skills


def sync_ide_symlinks(root: pathlib.Path) -> list[str]:
    """Recreates relative symlinks in all IDE skill directories."""
    skills = discover_root_skills(root)
    if not skills:
        raise RuntimeError(
            'No top-level skill directories with SKILL.md found.'
        )

    for rel_dir in IDE_SKILL_DIRS:
        target_dir = root / rel_dir
        if target_dir.exists() or target_dir.is_symlink():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        for skill in skills:
            link_path = target_dir / skill
            os.symlink(f'../../{skill}', link_path)
            if not (link_path / 'SKILL.md').is_file():
                raise RuntimeError(f'Broken symlink created: {link_path}')
        sys.stdout.write(f'OK  {rel_dir}/ — {len(skills)} symlinks\n')
    return skills


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for syncing IDE mirrors and plugin trees."""
    parser = argparse.ArgumentParser(
        description='Sync IDE skill symlinks and regenerate plugin trees.'
    )
    parser.add_argument(
        '--root',
        default=str(pathlib.Path(__file__).resolve().parents[1]),
        help='Repository root directory.',
    )
    parser.add_argument(
        '--no-plugins',
        action='store_true',
        help='Only sync IDE symlinks without regenerating plugins/.',
    )
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    skills = sync_ide_symlinks(root)
    sys.stdout.write(
        f'Synced {len(skills)} skills across {len(IDE_SKILL_DIRS)} '
        'IDE directories.\n'
    )
    if not args.no_plugins:
        stats = generate_plugins.generate_plugins(root)
        sys.stdout.write(
            f"Generated {stats['collections']} collections "
            f"({stats['collection_copies']} skill copies) + "
            f"{generate_plugins.BUNDLE_NAME} bundle "
            f"({stats['bundle_skills']} skills)\n"
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
