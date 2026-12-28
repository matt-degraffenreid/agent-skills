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
"""Packages the Gemini CLI extension release archive.

Creates a `.tar.gz` archive containing `gemini-extension.json`, `LICENSE`,
`README.md`, and `skills/` from `plugins/agent-skills/`.

Typical usage example:

    python3 -B scripts/build_gemini_extension.py agent-skills.tar.gz
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import pathlib
import sys
import tarfile

sys.dont_write_bytecode = True


def build_archive(root: pathlib.Path, out_path: pathlib.Path) -> tuple[int, str]:
    """Builds the Gemini CLI extension release archive.

    Packages `gemini-extension.json`, `LICENSE`, `plugins/agent-skills/README.md`,
    and `plugins/agent-skills/skills/` into a gzip-compressed tar archive.

    Args:
        root: The repository root directory containing the extension manifest
            and generated bundle.
        out_path: The destination path for the `.tar.gz` archive.

    Returns:
        A `(skill_count, version)` tuple containing the number of packaged
        skills and the extension version string.

    Raises:
        FileNotFoundError: If `gemini-extension.json`, `LICENSE`, the bundle
            README, or the bundle skills directory does not exist.
    """
    ext_manifest = root / 'gemini-extension.json'
    license_file = root / 'LICENSE'
    bundle_dir = root / 'plugins' / 'agent-skills'
    bundle_readme = bundle_dir / 'README.md'
    bundle_skills = bundle_dir / 'skills'

    for req in (ext_manifest, license_file, bundle_readme):
        if not req.is_file():
            raise FileNotFoundError(f'Missing required file: {req}')
    if not bundle_skills.is_dir():
        raise FileNotFoundError(f'Missing bundle skills dir: {bundle_skills}')

    meta = json.loads(ext_manifest.read_text(encoding='utf-8'))
    version = str(meta.get('version', '0.0.0'))
    skill_count = sum(1 for _ in bundle_skills.glob('*/SKILL.md'))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out_path, 'w:gz') as tar:
        tar.add(ext_manifest, arcname='gemini-extension.json')
        tar.add(license_file, arcname='LICENSE')
        tar.add(bundle_readme, arcname='README.md')
        tar.add(bundle_skills, arcname='skills')
    return skill_count, version


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the Gemini CLI extension packager from command-line arguments.

    Args:
        argv: Optional. The argument sequence to parse. Defaults to `sys.argv`
            when `None`.

    Returns:
        The process exit code (`0` on success).
    """
    parser = argparse.ArgumentParser(
        description='Build Gemini CLI extension release archive.'
    )
    parser.add_argument(
        'output',
        nargs='?',
        default='agent-skills.tar.gz',
        help='Output archive path (default: agent-skills.tar.gz).',
    )
    parser.add_argument(
        '--root',
        default=str(pathlib.Path(__file__).resolve().parents[1]),
        help='Repository root directory.',
    )
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    out_path = pathlib.Path(args.output).resolve()
    count, version = build_archive(root, out_path)
    sys.stdout.write(
        f'Built {out_path.name} ({count} skills, version {version})\n'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
