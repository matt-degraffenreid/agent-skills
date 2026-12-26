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
"""Validates skill packages, plugin manifests, links, and zero-leak hygiene.

Typical usage example:

    python3 -B scripts/validate_skills.py --strict
    python3 -B scripts/validate_skills.py --strict --run-scripts --json
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import dataclasses
import json
import os
import pathlib
import re
import subprocess
import sys

DOMAINS: tuple[str, ...] = (
    'engineering',
    'agent-architecture',
    'autonomous-sdlc',
    'product-and-craft',
)

SKIP_DIRS: frozenset[str] = frozenset({
    '.git',
    '.venv',
    '__pycache__',
    '.pytest_cache',
    '.ruff_cache',
    'node_modules',
})

BINARY_SUFFIXES: frozenset[str] = frozenset({
    '.png',
    '.jpg',
    '.jpeg',
    '.gif',
    '.ico',
    '.pdf',
    '.pyc',
    '.pyo',
    '.sqlite',
    '.db',
})

_FENCE_RE = re.compile(r'^\s*(`{3,}|~{3,})')
_LINK_RE = re.compile(r'\[[^\]\n]+\]\(([^)\s]+)\)')


def _j(*parts: str) -> str:
    """Joins string fragments so static leak rules contain no literal tokens."""
    return ''.join(parts)


def _build_leak_rules() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Builds regex rules blocking corporate, user, and secret leaks."""
    ci_specs: tuple[tuple[str, str], ...] = (
        ('corp_domain', _j(r'@goo', r'gle\.com\b|', r'\.corp\.', 'goo', 'gle')),
        ('corp_host_g3', _j(r'\bgoo', r'gle3\b|', r'goog', r'lers\.com\b')),
        ('corp_tracker', _j(r'\bbug', r'anizer\b')),
        ('corp_vcs', _j(r'\bci', r'tc\b|\bpi', r'per\b|\bcopy', r'bara\b')),
        (
            'corp_build_lint',
            _j(r'\bbl', r'aze\b|\bgpy', r'lint\b|\btric', r'order\b'),
        ),
        (
            'corp_review_ci',
            _j(r'\bspo', r'nge2?\b|\bsaw', r'mill\b|\bdat', r'apol\b'),
        ),
        ('corp_ide', _j(r'\bjet', r'ski\b|\banti', r'gravity\b')),
        (
            'corp_agent',
            _j(r'\bclaw', r'chief\b|\bevil[- ]', r'twin\b|\bgem', r'claw\b'),
        ),
        ('corp_org', _j(r'\bcs', r'ai\b|\bcc', r'ai\b|\bbidi', r'sac\b')),
        ('corp_user', _j(r'(?<!matt-)\bdegraffen', r'reid\b')),
        ('corp_home', _j(r'/usr/local/', 'goo', 'gle/')),
        ('secret_google_key', r'AIza[0-9A-Za-z_-]{35}'),
        ('secret_github_pat', r'gh[pousr]_[0-9A-Za-z]{36}'),
        ('secret_oauth', r'ya29\.[0-9A-Za-z_-]{20,}'),
        ('secret_pem', r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    )
    short_pat = _j(
        r'(?<![A-Za-z0-9_./])go/', r'(?!no-go\b)[a-z0-9][a-z0-9_-]{2,}\b'
    )
    cs_specs: tuple[tuple[str, str], ...] = (
        ('corp_shortlink', short_pat),
        ('corp_bug_id', _j(r'(?<![A-Za-z0-9_./])b/', r'\d{5,}\b')),
        ('corp_cl_id', _j(r'(?<![A-Za-z0-9_./])cl/', r'\d{6,}\b')),
    )
    return tuple(
        [(n, re.compile(p, re.IGNORECASE)) for n, p in ci_specs]
        + [(n, re.compile(p)) for n, p in cs_specs]
    )


def _build_term_rules() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Builds terminology rules keeping open-source reserved for code/docs."""
    prefix = _j(r'\bopen', r'[\s-]+', r'source\s+')
    return (
        ('banned_os_ai', re.compile(prefix + r'ai\b', re.IGNORECASE)),
        ('banned_os_models', re.compile(prefix + r'models?\b', re.IGNORECASE)),
        ('banned_os_llms', re.compile(prefix + r'llms?\b', re.IGNORECASE)),
        (
            'banned_os_data',
            re.compile(prefix + r'data(?:sets?)?\b', re.IGNORECASE),
        ),
    )


@dataclasses.dataclass(frozen=True)
class ValidationIssue:
    """One validation error or warning."""

    severity: str
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Serializes the issue for JSON output."""
        return {
            'severity': self.severity,
            'code': self.code,
            'path': self.path,
            'message': self.message,
        }


def _parse_frontmatter(skill_md: pathlib.Path) -> tuple[dict[str, str], str]:
    """Parses simple YAML frontmatter keys from SKILL.md."""
    text = skill_md.read_text(encoding='utf-8', errors='replace')
    match = re.match(r'^---\n(.*?)\n---\n?', text, re.DOTALL)
    if not match:
        return {}, text
    lines = match.group(1).splitlines()
    data: dict[str, str] = {}
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if ':' in line and not line.startswith(' '):
            key, raw_val = line.split(':', 1)
            val = raw_val.strip()
            if val in ('>-', '>', '|', '|-'):
                parts: list[str] = []
                idx += 1
                while idx < len(lines) and (
                    lines[idx].startswith('  ') or not lines[idx].strip()
                ):
                    parts.append(lines[idx].strip())
                    idx += 1
                data[key.strip()] = ' '.join(p for p in parts if p)
                continue
            data[key.strip()] = val.strip('"\'')
        idx += 1
    return data, text[match.end():]


def _iter_markdown_links(text: str) -> list[str]:
    """Extracts relative link targets outside fenced code blocks."""
    targets: list[str] = []
    in_fence = False
    fence_char = ''
    for line in text.splitlines():
        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
            elif marker[0] == fence_char:
                in_fence = False
                fence_char = ''
            continue
        if not in_fence:
            targets.extend(m.group(1) for m in _LINK_RE.finditer(line))
    return targets


def _load_json(
    path: pathlib.Path,
    rel_path: str,
    code_missing: str,
    code_invalid: str,
    issues: list[ValidationIssue],
) -> dict[str, object] | None:
    """Loads a JSON object file or records a structured validation issue."""
    if not path.is_file():
        issues.append(
            ValidationIssue('ERROR', code_missing, rel_path, 'Missing file.')
        )
        return None
    try:
        parsed = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as err:
        issues.append(
            ValidationIssue(
                'ERROR', code_invalid, rel_path, f'Invalid JSON: {err}'
            )
        )
        return None
    if not isinstance(parsed, dict):
        issues.append(
            ValidationIssue(
                'ERROR',
                code_invalid,
                rel_path,
                'Top-level JSON must be object.',
            )
        )
        return None
    return parsed


def _validate_plugin_manifest(
    root: pathlib.Path,
    src: str,
    issues: list[ValidationIssue],
) -> None:
    """Validates one domain plugin.json manifest."""
    rel = f'{src}/.claude-plugin/plugin.json'
    pdata = _load_json(root / rel, rel, 'PLG01', 'PLG02', issues)
    if pdata is None:
        return
    if 'skills' in pdata:
        issues.append(
            ValidationIssue(
                'ERROR',
                'PLG03',
                rel,
                'Remove `skills` key; Claude auto-discovers `skills/`.',
            )
        )
    for req_key in ('name', 'version', 'description'):
        if not pdata.get(req_key):
            issues.append(
                ValidationIssue(
                    'ERROR', 'PLG04', rel, f'Missing required key `{req_key}`.'
                )
            )


def _validate_manifests(
    root: pathlib.Path,
    issues: list[ValidationIssue],
) -> set[str]:
    """Validates marketplace.json and per-domain plugin.json manifests."""
    registered: set[str] = set()
    mkt_rel = '.claude-plugin/marketplace.json'
    mkt = _load_json(root / mkt_rel, mkt_rel, 'MKT01', 'MKT02', issues)
    if mkt is None:
        return registered
    for req_key in ('name', 'version', 'plugins'):
        if not mkt.get(req_key):
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'MKT03',
                    mkt_rel,
                    f'Missing required key `{req_key}`.',
                )
            )
    plugins = mkt.get('plugins', [])
    if not isinstance(plugins, list):
        issues.append(
            ValidationIssue(
                'ERROR', 'MKT04', mkt_rel, '`plugins` must be a JSON array.'
            )
        )
        return registered
    for entry in plugins:
        if isinstance(entry, dict):
            src = str(entry.get('source', '')).lstrip('./')
            registered.add(src)
            _validate_plugin_manifest(root, src, issues)
    return registered


def _validate_one_skill(
    root: pathlib.Path,
    skill_dir: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Validates SKILL.md frontmatter and relative links inside a skill dir."""
    rel_skill = skill_dir.relative_to(root).as_posix()
    skill_md = skill_dir / 'SKILL.md'
    if not skill_md.is_file():
        issues.append(
            ValidationIssue(
                'ERROR', 'SKL01', rel_skill, 'Skill dir missing SKILL.md.'
            )
        )
        return
    fm, _ = _parse_frontmatter(skill_md)
    if fm.get('name') != skill_dir.name:
        issues.append(
            ValidationIssue(
                'ERROR',
                'SKL02',
                f'{rel_skill}/SKILL.md',
                f'Frontmatter name {fm.get("name")!r} != {skill_dir.name!r}.',
            )
        )
    if not fm.get('description'):
        issues.append(
            ValidationIssue(
                'ERROR',
                'SKL03',
                f'{rel_skill}/SKILL.md',
                'Frontmatter description is missing.',
            )
        )
    _check_skill_links(root, skill_dir, issues)


def _check_skill_links(
    root: pathlib.Path,
    skill_dir: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Checks relative markdown links inside a skill directory."""
    for md_file in sorted(skill_dir.rglob('*.md')):
        rel_md = md_file.relative_to(root).as_posix()
        body = md_file.read_text(encoding='utf-8', errors='replace')
        for target in _iter_markdown_links(body):
            if target.startswith(('http://', 'https://', 'mailto:', '#')):
                continue
            clean = target.split('#', 1)[0]
            if clean and not (md_file.parent / clean).resolve().exists():
                issues.append(
                    ValidationIssue(
                        'ERROR',
                        'LNK01',
                        rel_md,
                        f'Broken relative link: {target}',
                    )
                )


def _validate_skills(
    root: pathlib.Path,
    registered: set[str],
    issues: list[ValidationIssue],
) -> int:
    """Validates all domain bundles and skill packages."""
    skill_count = 0
    for domain in DOMAINS:
        if domain not in registered:
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'DOM01',
                    domain,
                    f'Domain `{domain}` not registered in marketplace.json.',
                )
            )
        skills_dir = root / domain / 'skills'
        if not skills_dir.is_dir():
            issues.append(
                ValidationIssue(
                    'ERROR', 'DOM02', f'{domain}/skills', 'Missing skills dir.'
                )
            )
            continue
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_dir():
                skill_count += 1
                _validate_one_skill(root, entry, issues)
    return skill_count


def _scan_file_lines(
    fp: pathlib.Path,
    rel: str,
    leak_rules: tuple[tuple[str, re.Pattern[str]], ...],
    term_rules: tuple[tuple[str, re.Pattern[str]], ...],
    issues: list[ValidationIssue],
) -> None:
    """Scans one file for internal leaks and banned licensing phrasing."""
    text = fp.read_text(encoding='utf-8', errors='ignore')
    for lineno, line in enumerate(text.splitlines(), 1):
        for rname, rx in leak_rules:
            if rx.search(line):
                issues.append(
                    ValidationIssue(
                        'ERROR',
                        f'LEAK_{rname.upper()}',
                        f'{rel}:{lineno}',
                        f'Matched {rname}: {line.strip()[:100]}',
                    )
                )
        for rname, rx in term_rules:
            if rx.search(line):
                issues.append(
                    ValidationIssue(
                        'WARNING',
                        f'TERM_{rname.upper()}',
                        f'{rel}:{lineno}',
                        f'Matched {rname}: {line.strip()[:100]}',
                    )
                )


def _scan_leaks(root: pathlib.Path, issues: list[ValidationIssue]) -> int:
    """Scans repository text files for internal leaks, secrets, and terms."""
    leak_rules = _build_leak_rules()
    term_rules = _build_term_rules()
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = pathlib.Path(dirpath)
        for fname in sorted(filenames):
            fp = base / fname
            if fp.suffix.lower() in BINARY_SUFFIXES:
                continue
            scanned += 1
            rel = fp.relative_to(root).as_posix()
            _scan_file_lines(fp, rel, leak_rules, term_rules, issues)
    return scanned


def _embedded_checks(root: pathlib.Path) -> tuple[tuple[str, list[str]], ...]:
    """Returns embedded script verification commands."""
    py = sys.executable
    eng = root / 'engineering' / 'skills'
    pc = root / 'product-and-craft' / 'skills'
    acc = eng / 'atomic-conventional-commits/scripts/check_atomic_commit.py'
    sdd = eng / 'spec-driven-design/scripts/check_sdd_spec.py'
    kof = eng / 'sdd-execution-kickoff/scripts/sdd_kickoff_tool.py'
    doc_dir = pc / 'developer-docs-style'
    doc = doc_dir / 'scripts/check_doc_style.py'
    sync = root / 'scripts/sync_skills.py'
    return (
        (
            'py_compile scripts',
            [
                py,
                '-B',
                '-m',
                'py_compile',
                str(sync),
                str(acc),
                str(sdd),
                str(kof),
                str(doc),
            ],
        ),
        ('check_atomic_commit --help', [py, '-B', str(acc), '--help']),
        ('check_sdd_spec --help', [py, '-B', str(sdd), '--help']),
        ('sdd_kickoff_tool --help', [py, '-B', str(kof), '--help']),
        ('check_doc_style --help', [py, '-B', str(doc), '--help']),
        (
            'check_doc_style self-dogfood',
            [py, '-B', str(doc), str(doc_dir), '--public-repo', '--strict'],
        ),
        (
            'sync_skills dry-run',
            [py, '-B', str(sync), '--target', 'agents', '--json'],
        ),
    )


def _run_embedded_scripts(
    root: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Runs script self-tests and CLI smoke probes."""
    for label, cmd in _embedded_checks(root):
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()[:200]
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'SCR01',
                    label,
                    f'Exited {proc.returncode}: {detail}',
                )
            )


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI options for validate_skills."""
    parser = argparse.ArgumentParser(
        description=(
            'Validate skill manifests, links, zero-leak hygiene, and scripts.'
        )
    )
    parser.add_argument(
        '--root',
        default=str(pathlib.Path(__file__).resolve().parents[1]),
        help='Repository root directory.',
    )
    parser.add_argument(
        '--run-scripts',
        action='store_true',
        help='Execute embedded Python script self-tests and CLI probes.',
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='Treat warnings as errors.',
    )
    parser.add_argument('--json', action='store_true', dest='as_json')
    return parser.parse_args(argv)


def _render_report(
    issues: Sequence[ValidationIssue],
    skill_count: int,
    scanned_files: int,
    failed: bool,
    as_json: bool,
) -> None:
    """Writes text or JSON validation report to stdout."""
    errors = sum(1 for item in issues if item.severity == 'ERROR')
    warnings = len(issues) - errors
    if as_json:
        payload = {
            'ok': not failed,
            'skills': skill_count,
            'scanned_files': scanned_files,
            'errors': errors,
            'warnings': warnings,
            'issues': [item.to_dict() for item in issues],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + '\n')
        return
    for item in issues:
        sys.stdout.write(
            f'[{item.severity}] {item.code} {item.path}: {item.message}\n'
        )
    status = 'FAILED' if failed else 'PASSED'
    sys.stdout.write(
        f'Validation {status}: skills={skill_count} files={scanned_files} '
        f'errors={errors} warnings={warnings}\n'
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for repository skill and hygiene validation."""
    args = _parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    issues: list[ValidationIssue] = []

    registered = _validate_manifests(root, issues)
    skill_count = _validate_skills(root, registered, issues)
    scanned_files = _scan_leaks(root, issues)
    if args.run_scripts:
        _run_embedded_scripts(root, issues)

    errors = [i for i in issues if i.severity == 'ERROR']
    warnings = [i for i in issues if i.severity == 'WARNING']
    failed = bool(errors) or (args.strict and bool(warnings))
    _render_report(issues, skill_count, scanned_files, failed, args.as_json)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
