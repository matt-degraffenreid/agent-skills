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
"""Installs or symlinks skills for Claude Code, Gemini CLI, Codex, and Cursor.

Defaults to dry-run preview; pass `--apply` to write or symlink targets.

Typical usage example:

    python3 -B scripts/sync_skills.py --target agents
    python3 -B scripts/sync_skills.py --target claude --domain engineering \
        --apply
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import dataclasses
import json
import os
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True

DOMAIN_ALIASES: dict[str, str] = {
    'engineering': 'engineering-skills',
    'agent-architecture': 'agent-architecture-skills',
    'autonomous-sdlc': 'autonomous-sdlc-skills',
    'product-and-craft': 'product-and-craft-skills',
}

DOMAINS: tuple[str, ...] = tuple(DOMAIN_ALIASES.keys())

TARGET_DIRS: dict[str, pathlib.Path] = {
    'agents': pathlib.Path('~/.agents/skills'),
    'claude': pathlib.Path('~/.claude/skills'),
    'gemini': pathlib.Path('~/.gemini/skills'),
    'codex': pathlib.Path('~/.codex/skills'),
    'cursor': pathlib.Path('~/.cursor/skills'),
}

_IGNORE = shutil.ignore_patterns('__pycache__', '*.pyc', '.pytest_cache')


@dataclasses.dataclass(frozen=True)
class SyncAction:
    """Represents one planned or applied skill installation action.

    Attributes:
        skill: The skill directory name.
        domain: The collection alias that owns the skill.
        source: The absolute source path of the skill directory.
        destination: The absolute destination path inside the target directory.
        status: The action status, such as `would_copy`, `copied`, `symlinked`,
            or `skipped_exists`.
    """

    skill: str
    domain: str
    source: str
    destination: str
    status: str

    def to_dict(self) -> dict[str, str]:
        """Converts the action metadata to a JSON-serializable dictionary.

        Returns:
            A dictionary with `skill`, `domain`, `source`, `destination`, and
            `status` string entries.
        """
        return {
            'skill': self.skill,
            'domain': self.domain,
            'source': self.source,
            'destination': self.destination,
            'status': self.status,
        }


def _collect_skills(
    root: pathlib.Path,
    domains: Sequence[str],
) -> list[tuple[str, pathlib.Path]]:
    """Collects (domain, skill_dir) pairs from marketplace.json."""
    mkt_path = root / '.claude-plugin' / 'marketplace.json'
    if not mkt_path.is_file():
        return []
    mkt = json.loads(mkt_path.read_text(encoding='utf-8'))
    wanted = {DOMAIN_ALIASES.get(d, d) for d in domains}
    reverse_alias = {v: k for k, v in DOMAIN_ALIASES.items()}
    selected: list[tuple[str, pathlib.Path]] = []
    for plugin in mkt.get('plugins', []):
        pname = str(plugin.get('name', ''))
        if pname not in wanted:
            continue
        domain = reverse_alias.get(pname, pname)
        for raw_sk in sorted(plugin.get('skills', [])):
            sk = str(raw_sk).removeprefix('./').rstrip('/')
            skill_dir = root / sk
            if skill_dir.is_dir() and (skill_dir / 'SKILL.md').is_file():
                selected.append((domain, skill_dir))
    return selected


def _remove_existing(path: pathlib.Path) -> None:
    """Removes an existing symlink, directory, or file before overwriting."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _sync_one_skill(
    domain: str,
    src: pathlib.Path,
    dst: pathlib.Path,
    mode: str,
    apply: bool,
    force: bool,
) -> SyncAction:
    """Plans or executes sync for a single skill directory."""
    exists = dst.exists() or dst.is_symlink()
    if exists and not force:
        status = 'skipped_exists'
    elif not apply:
        status = f'would_{mode}'
    else:
        if exists:
            _remove_existing(dst)
        if mode == 'symlink':
            os.symlink(src, dst)
            status = 'symlinked'
        else:
            shutil.copytree(src, dst, ignore=_IGNORE)
            status = 'copied'
    return SyncAction(
        skill=src.name,
        domain=domain,
        source=str(src),
        destination=str(dst),
        status=status,
    )


def sync_skills(
    root: pathlib.Path,
    dest_root: pathlib.Path,
    domains: Sequence[str],
    mode: str,
    apply: bool,
    force: bool,
) -> list[SyncAction]:
    """Plans or applies skill installations into a destination directory.

    Args:
        root: The repository root directory containing `.claude-plugin/marketplace.json`
            and root skill folders.
        dest_root: The target directory where skills are copied or symlinked.
        domains: The collection aliases or plugin names to include.
        mode: The installation mode, either `copy` or `symlink`.
        apply: If true, writes or symlinks skills to `dest_root`. If false,
            returns a dry-run plan without modifying the filesystem.
        force: If true, overwrites existing entries at the destination. If
            false, skips skills that already exist.

    Returns:
        The list of `SyncAction` records describing each planned or applied
        skill operation.
    """
    if apply:
        dest_root.mkdir(parents=True, exist_ok=True)
    return [
        _sync_one_skill(
            domain=domain,
            src=src,
            dst=dest_root / src.name,
            mode=mode,
            apply=apply,
            force=force,
        )
        for domain, src in _collect_skills(root, domains)
    ]


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI arguments for sync_skills."""
    parser = argparse.ArgumentParser(
        description=(
            'Sync skills to Claude, Gemini, Codex, Cursor, or custom dirs.'
        )
    )
    parser.add_argument(
        '--target',
        choices=tuple(sorted(TARGET_DIRS.keys())),
        default='agents',
        help='Agent preset directory (default: agents -> ~/.agents/skills).',
    )
    parser.add_argument('--dest', help='Explicit destination directory.')
    parser.add_argument(
        '--domain',
        action='append',
        choices=(*DOMAINS, *DOMAIN_ALIASES.values(), 'all'),
        help='Collection to sync (repeatable; defaults to all).',
    )
    parser.add_argument(
        '--mode',
        choices=('copy', 'symlink'),
        default='copy',
        help='Install mode when --apply is set (default: copy).',
    )
    parser.add_argument(
        '--apply',
        action='store_true',
        help='Apply filesystem changes (default is dry-run preview).',
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Overwrite existing skills at the destination.',
    )
    parser.add_argument('--json', action='store_true', dest='as_json')
    return parser.parse_args(argv)


def _render_output(
    actions: Sequence[SyncAction],
    dest_root: pathlib.Path,
    args: argparse.Namespace,
) -> None:
    """Prints human-readable or JSON sync results to stdout."""
    if args.as_json:
        payload = {
            'applied': args.apply,
            'mode': args.mode,
            'destination': str(dest_root),
            'count': len(actions),
            'actions': [act.to_dict() for act in actions],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + '\n')
        return
    verb = 'APPLIED' if args.apply else 'DRY-RUN'
    sys.stdout.write(f'[{verb}] destination={dest_root} mode={args.mode}\n')
    for act in actions:
        sys.stdout.write(
            f'  - {act.status:14s} {act.domain}/{act.skill} -> '
            f'{act.destination}\n'
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the cross-agent skill sync utility from command-line arguments.

    Args:
        argv: Optional. The argument sequence to parse. Defaults to `sys.argv`
            when `None`.

    Returns:
        The process exit code (`0` on success).
    """
    args = _parse_args(argv)
    root = pathlib.Path(__file__).resolve().parents[1]
    dest_root = (
        pathlib.Path(args.dest).expanduser().resolve()
        if args.dest
        else TARGET_DIRS[args.target].expanduser().resolve()
    )
    req_domains = args.domain or ['all']
    domains = (
        DOMAINS if 'all' in req_domains else tuple(dict.fromkeys(req_domains))
    )
    actions = sync_skills(
        root=root,
        dest_root=dest_root,
        domains=domains,
        mode=args.mode,
        apply=args.apply,
        force=args.force,
    )
    _render_output(actions, dest_root, args)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
