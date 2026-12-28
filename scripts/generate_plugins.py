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
"""Generates multi-harness plugin trees and marketplace manifests.

Single source of truth: `.claude-plugin/marketplace.json` +
`scripts/listings.json`. Regenerates:

- `plugins/<collection>/` (Agent Plugins v1.0.0, Claude, and Codex manifests
  plus real copies of every member skill)
- `plugins/agent-skills/` (all-in-one bundle with every skill)
- `.agents/plugins/marketplace.json` (Codex marketplace)
- `.cursor-plugin/marketplace.json` (Cursor marketplace)
- `.grok-plugin/marketplace.json` (Grok Build marketplace)
- `gemini-extension.json` (Gemini CLI extension manifest)

Typical usage example:

    python3 -B scripts/generate_plugins.py
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import pathlib
import re
import shutil
import sys
from typing import Any

sys.dont_write_bytecode = True

AP_SCHEMA = 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
BUNDLE_NAME = 'agent-skills'
REPO_URL = 'https://github.com/matt-degraffenreid/agent-skills'
ISSUES_URL = f'{REPO_URL}/issues'
_IGNORE = shutil.ignore_patterns(
    '__pycache__', '*.pyc', '.pytest_cache', '.DS_Store'
)


def _write_json(path: pathlib.Path, payload: dict[str, Any]) -> None:
    """Writes formatted UTF-8 JSON with trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + '\n',
        encoding='utf-8',
    )


def _read_skill_description(skill_md: pathlib.Path) -> str:
    """Extracts the frontmatter description from SKILL.md."""
    text = skill_md.read_text(encoding='utf-8', errors='replace')
    match = re.match(r'^---\n(.*?)\n---\n?', text, re.DOTALL)
    if not match:
        return ''
    lines = match.group(1).splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line.startswith('description:'):
            val = line.split(':', 1)[1].strip()
            if val in ('>-', '>', '|', '|-'):
                parts: list[str] = []
                idx += 1
                while idx < len(lines) and (
                    lines[idx].startswith('  ') or not lines[idx].strip()
                ):
                    parts.append(lines[idx].strip())
                    idx += 1
                return ' '.join(p for p in parts if p)
            return val.strip('"\'')
        idx += 1
    return ''


def _validate_listings(
    plugins: Sequence[dict[str, Any]],
    listings: dict[str, Any],
) -> None:
    """Checks that every plugin and bundle has valid store copy."""
    entries = listings.get('plugins', {})
    names = [str(p['name']) for p in plugins]
    if BUNDLE_NAME in names:
        raise ValueError(
            f'Collection name {BUNDLE_NAME!r} clashes with bundle dir.'
        )
    bad: list[str] = []
    for name in (*names, BUNDLE_NAME):
        cfg = entries.get(name)
        if not isinstance(cfg, dict):
            bad.append(name)
            continue
        display = str(cfg.get('displayName', ''))
        short = str(cfg.get('shortDescription', ''))
        prompts = cfg.get('prompts', [])
        if (
            not display
            or len(display) > 30
            or not short
            or len(short) > 30
            or not isinstance(prompts, list)
            or len(prompts) != 3
            or any(not isinstance(p, str) or len(p) > 128 for p in prompts)
        ):
            bad.append(name)
    if bad:
        raise ValueError(
            f'Invalid or over-limit store copy in listings.json: '
            f'{", ".join(bad)}'
        )


def _build_interface(
    name: str,
    long_desc: str,
    listings: dict[str, Any],
) -> dict[str, Any]:
    """Builds the OpenAI/Codex plugin interface object."""
    cfg = listings['plugins'][name]
    parts = [long_desc]
    if cfg.get('detail'):
        parts.append(str(cfg['detail']))
    return {
        'displayName': cfg['displayName'],
        'shortDescription': cfg['shortDescription'],
        'longDescription': '\n\n'.join(parts),
        'developerName': 'agent-skills maintainers',
        'category': cfg['category'],
        'capabilities': [],
        'websiteURL': REPO_URL,
        'supportURL': ISSUES_URL,
        'defaultPrompt': cfg['prompts'],
    }


def _render_plugin_readme(
    name: str,
    iface: dict[str, Any],
    skill_dirs: Sequence[pathlib.Path],
) -> str:
    """Renders the generated README.md inside a plugin directory."""
    lines: list[str] = [
        f"# {iface['displayName']}",
        '',
        iface['longDescription'],
        '',
        '## Try it',
        '',
    ]
    for prompt in iface['defaultPrompt']:
        lines.append(f'- {prompt}')
    lines.append('')
    if name == BUNDLE_NAME:
        lines.extend([
            '## Install',
            '',
            '```bash',
            'npx skills add matt-degraffenreid/agent-skills --all --global',
            '```',
        ])
    else:
        lines.extend([
            '## Install',
            '',
            'In Claude Code:',
            '',
            '```text',
            f'/plugin install {name}@agent-skills',
            '```',
        ])
    lines.extend([
        '',
        f'Other tools: [installation guide]({REPO_URL}#installation).',
        '',
        '## Skills',
        '',
        '| Skill | Summary |',
        '|---|---|',
    ])
    for sdir in skill_dirs:
        desc = _read_skill_description(sdir / 'SKILL.md').replace('|', '\\|')
        if len(desc) > 160:
            desc = desc[:157].rstrip() + '...'
        lines.append(f'| [`{sdir.name}`](./skills/{sdir.name}/SKILL.md) | {desc} |')
    lines.extend([
        '',
        '## Support and License',
        '',
        f'Questions and issues: [GitHub Issues]({ISSUES_URL}). '
        'Licensed under Apache-2.0.',
        '',
    ])
    return '\n'.join(lines)


def _finish_plugin(
    root: pathlib.Path,
    pdir: pathlib.Path,
    base_manifest: dict[str, Any],
    listings: dict[str, Any],
    *,
    codex_manifest: dict[str, Any] | None = None,
) -> None:
    """Writes manifests, README, LICENSE, and SECURITY.md for one plugin."""
    name = str(base_manifest['name'])
    desc = str(base_manifest['description'])
    iface = _build_interface(name, desc, listings)

    for doc_name in ('LICENSE', 'SECURITY.md'):
        src = root / doc_name
        if src.is_file():
            shutil.copy2(src, pdir / doc_name)

    claude_manifest = {
        k: v for k, v in base_manifest.items() if k != '$schema'
    }
    claude_manifest.update({
        'displayName': iface['displayName'],
        'documentationUrl': iface['websiteURL'],
        'supportUrl': iface['supportURL'],
    })
    _write_json(pdir / '.claude-plugin' / 'plugin.json', claude_manifest)

    if codex_manifest is not None:
        codex_full = dict(codex_manifest)
        codex_full['interface'] = iface
        _write_json(pdir / '.codex-plugin' / 'plugin.json', codex_full)

    ap_manifest = dict(base_manifest)
    ap_manifest['extensions'] = {'com.openai': {'interface': iface}}
    _write_json(pdir / 'plugin.json', ap_manifest)

    skill_dirs = sorted(
        d for d in (pdir / 'skills').iterdir() if d.is_dir()
    )
    (pdir / 'README.md').write_text(
        _render_plugin_readme(name, iface, skill_dirs),
        encoding='utf-8',
    )


def generate_plugins(root: pathlib.Path) -> dict[str, int]:
    """Generates self-contained plugin bundles and multi-harness marketplaces.

    Reads `.claude-plugin/marketplace.json` and `scripts/listings.json`,
    recreates `plugins/` and `.agents/plugins/`, writes Codex, Cursor, Grok,
    and Gemini manifests, copies skill directories without symlinks, and
    verifies that zero symlinks exist inside `plugins/`.

    Args:
        root: The repository root directory.

    Returns:
        A summary mapping containing `collections`, `collection_copies`, and
        `bundle_skills` integer counts.

    Raises:
        ValueError: If a collection name clashes with `agent-skills` or if
            `scripts/listings.json` is missing required fields or exceeds
            character limits.
        FileNotFoundError: If a skill listed in `.claude-plugin/marketplace.json`
            lacks a root `SKILL.md` file.
        RuntimeError: If any symlink is detected in the generated `plugins/`
            tree.
    """
    mkt_path = root / '.claude-plugin' / 'marketplace.json'
    listings_path = root / 'scripts' / 'listings.json'
    mkt = json.loads(mkt_path.read_text(encoding='utf-8'))
    listings = json.loads(listings_path.read_text(encoding='utf-8'))
    plugins: list[dict[str, Any]] = mkt['plugins']
    _validate_listings(plugins, listings)

    plugins_dir = root / 'plugins'
    codex_mp_dir = root / '.agents' / 'plugins'
    if plugins_dir.exists():
        shutil.rmtree(plugins_dir)
    if codex_mp_dir.exists():
        shutil.rmtree(codex_mp_dir)
    plugins_dir.mkdir(parents=True, exist_ok=True)
    codex_mp_dir.mkdir(parents=True, exist_ok=True)

    # 1) Codex marketplace (.agents/plugins/marketplace.json)
    codex_mp = {
        'name': mkt['name'],
        'interface': {'displayName': listings['plugins'][BUNDLE_NAME]['displayName']},
        'plugins': [
            {
                'name': p['name'],
                'source': {'source': 'local', 'path': f"./plugins/{p['name']}"},
                'policy': {
                    'installation': 'AVAILABLE',
                    'authentication': 'ON_USE',
                },
                'category': listings['plugins'][p['name']]['category'],
            }
            for p in plugins
        ],
    }
    _write_json(codex_mp_dir / 'marketplace.json', codex_mp)

    # 2) Cursor marketplace (.cursor-plugin/marketplace.json)
    cursor_mp = {
        'name': mkt['name'],
        'owner': mkt['owner'],
        'metadata': {
            'description': mkt['description'],
            'version': mkt['metadata']['version'],
        },
        'plugins': [
            {
                'name': p['name'],
                'source': f"plugins/{p['name']}",
                'description': p['description'],
                'version': p['version'],
                'author': p['author'],
                'homepage': p['homepage'],
                'repository': p['repository'],
                'license': p['license'],
                'keywords': p['keywords'],
            }
            for p in plugins
        ],
    }
    _write_json(root / '.cursor-plugin' / 'marketplace.json', cursor_mp)

    # 3) Grok Build marketplace (.grok-plugin/marketplace.json)
    grok_mp = {
        'name': mkt['name'],
        'description': mkt['description'],
        'owner': mkt['owner'],
        'plugins': [
            {
                'name': p['name'],
                'description': p['description'],
                'version': p['version'],
                'author': p['author'],
                'homepage': p['homepage'],
                'license': p['license'],
                'keywords': p['keywords'],
                'category': p['category'],
                'source': {'type': 'local', 'path': f"./plugins/{p['name']}"},
            }
            for p in plugins
        ],
    }
    _write_json(root / '.grok-plugin' / 'marketplace.json', grok_mp)

    # 4) Gemini CLI extension manifest (gemini-extension.json)
    gemini_ext = {
        'name': BUNDLE_NAME,
        'version': mkt['metadata']['version'],
        'description': mkt['description'],
    }
    _write_json(root / 'gemini-extension.json', gemini_ext)

    # 5) Per-collection plugin trees
    total_copies = 0
    unique_skills: list[str] = []
    seen: set[str] = set()
    for p in plugins:
        name = str(p['name'])
        pdir = plugins_dir / name
        skills_out = pdir / 'skills'
        skills_out.mkdir(parents=True, exist_ok=True)
        for raw_sk in p.get('skills', []):
            sk = str(raw_sk).removeprefix('./').rstrip('/')
            src_dir = root / sk
            if not (src_dir / 'SKILL.md').is_file():
                raise FileNotFoundError(
                    f'Missing SKILL.md for skill {sk!r} in plugin {name!r}.'
                )
            shutil.copytree(src_dir, skills_out / sk, ignore=_IGNORE)
            total_copies += 1
            if sk not in seen:
                seen.add(sk)
                unique_skills.append(sk)

        codex_manifest = {
            'name': name,
            'version': p['version'],
            'description': p['description'],
            'license': p['license'],
            'keywords': p['keywords'],
            'repository': p['repository'],
            'homepage': p['homepage'],
            'skills': './skills/',
        }
        ap_manifest = {
            '$schema': AP_SCHEMA,
            'name': name,
            'version': p['version'],
            'description': p['description'],
            'author': p['author'],
            'homepage': p['homepage'],
            'repository': p['repository'],
            'license': p['license'],
            'keywords': p['keywords'],
        }
        _finish_plugin(
            root, pdir, ap_manifest, listings, codex_manifest=codex_manifest
        )

    # 6) All-in-one bundle (plugins/agent-skills/)
    bdir = plugins_dir / BUNDLE_NAME
    bskills = bdir / 'skills'
    bskills.mkdir(parents=True, exist_ok=True)
    for sk in sorted(unique_skills):
        shutil.copytree(root / sk, bskills / sk, ignore=_IGNORE)
    bundle_manifest = {
        '$schema': AP_SCHEMA,
        'name': BUNDLE_NAME,
        'version': mkt['metadata']['version'],
        'description': mkt['description'],
        'author': {**mkt['owner'], 'url': REPO_URL},
        'homepage': REPO_URL,
        'repository': REPO_URL,
        'license': 'Apache-2.0',
    }
    _finish_plugin(root, bdir, bundle_manifest, listings, codex_manifest=None)

    # 7) Self-verify zero symlinks in plugins/
    for item in plugins_dir.rglob('*'):
        if item.is_symlink():
            raise RuntimeError(f'Unexpected symlink in plugins/: {item}')

    return {
        'collections': len(plugins),
        'collection_copies': total_copies,
        'bundle_skills': len(unique_skills),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the plugin and marketplace generator from command-line arguments.

    Args:
        argv: Optional. The argument sequence to parse. Defaults to `sys.argv`
            when `None`.

    Returns:
        The process exit code (`0` on success).
    """
    parser = argparse.ArgumentParser(
        description='Generate multi-harness plugin trees and marketplaces.'
    )
    parser.add_argument(
        '--root',
        default=str(pathlib.Path(__file__).resolve().parents[1]),
        help='Repository root directory.',
    )
    args = parser.parse_args(argv)
    stats = generate_plugins(pathlib.Path(args.root).resolve())
    sys.stdout.write(
        f"Generated {stats['collections']} collections "
        f"({stats['collection_copies']} skill copies) + "
        f"{BUNDLE_NAME} bundle ({stats['bundle_skills']} skills)\n"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
