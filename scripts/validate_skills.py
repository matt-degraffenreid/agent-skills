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
import tempfile

sys.dont_write_bytecode = True

COLLECTIONS: tuple[str, ...] = (
    'engineering-skills',
    'agent-architecture-skills',
    'autonomous-sdlc-skills',
    'product-and-craft-skills',
)

NON_SKILL_DIRS: frozenset[str] = frozenset({
    'docs',
    'plugins',
    'scripts',
    'tests',
})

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
    """Represents one validation error or warning found in the repository.

    Attributes:
        severity: The issue severity, either `ERROR` or `WARNING`.
        code: The machine-readable rule identifier, such as `MKT01` or `LNK01`.
        path: The repository-relative file path or check label.
        message: The human-readable diagnostic explaining the failure.
    """

    severity: str
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Converts the validation issue to a JSON-serializable dictionary.

        Returns:
            A dictionary with `severity`, `code`, `path`, and `message` keys.
        """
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


def _reject_json_constant(token: str) -> object:
    """Rejects non-RFC-8259 JSON constants such as NaN and Infinity."""
    raise ValueError(f'Non-standard JSON constant: {token}')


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
        raw = path.read_text(encoding='utf-8')
        parsed = json.loads(raw, parse_constant=_reject_json_constant)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as err:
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


def _validate_plugin_manifest_file(
    root: pathlib.Path,
    rel: str,
    issues: list[ValidationIssue],
    *,
    forbid_skills_key: bool = False,
) -> None:
    """Validates one plugin.json manifest file."""
    manifest_path = root / rel
    if not manifest_path.resolve().is_relative_to(root.resolve()):
        issues.append(
            ValidationIssue(
                'ERROR',
                'PLG02',
                rel,
                'Plugin manifest path escapes repository root.',
            )
        )
        return
    pdata = _load_json(manifest_path, rel, 'PLG01', 'PLG02', issues)
    if pdata is None:
        return
    if forbid_skills_key and 'skills' in pdata:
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
) -> tuple[set[str], set[str]]:
    """Validates marketplace.json and generated plugin manifests."""
    registered_plugins: set[str] = set()
    registered_skills: set[str] = set()
    mkt_rel = '.claude-plugin/marketplace.json'
    mkt = _load_json(root / mkt_rel, mkt_rel, 'MKT01', 'MKT02', issues)
    if mkt is None:
        return registered_plugins, registered_skills
    for req_key in ('name', 'plugins'):
        if not mkt.get(req_key):
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'MKT03',
                    mkt_rel,
                    f'Missing required key `{req_key}`.',
                )
            )
    meta = mkt.get('metadata')
    has_version = bool(mkt.get('version')) or (
        isinstance(meta, dict) and bool(meta.get('version'))
    )
    if not has_version:
        issues.append(
            ValidationIssue(
                'ERROR',
                'MKT03',
                mkt_rel,
                'Missing required key `version` or `metadata.version`.',
            )
        )
    plugins = mkt.get('plugins', [])
    if not isinstance(plugins, list):
        issues.append(
            ValidationIssue(
                'ERROR', 'MKT04', mkt_rel, '`plugins` must be a JSON array.'
            )
        )
        return registered_plugins, registered_skills

    resolved_root = root.resolve()
    for entry in plugins:
        if not isinstance(entry, dict):
            continue
        pname = str(entry.get('name', ''))
        src = str(entry.get('source', './'))
        src_resolved = (root / src).resolve()
        if not src_resolved.is_relative_to(resolved_root):
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'PLG02',
                    f'{src}/.claude-plugin/plugin.json',
                    'Plugin source path escapes repository root.',
                )
            )
            continue
        if pname:
            registered_plugins.add(pname)
            _validate_plugin_manifest_file(
                root,
                f'plugins/{pname}/.claude-plugin/plugin.json',
                issues,
                forbid_skills_key=True,
            )
            _validate_plugin_manifest_file(
                root,
                f'plugins/{pname}/plugin.json',
                issues,
                forbid_skills_key=True,
            )
            _validate_plugin_manifest_file(
                root,
                f'plugins/{pname}/.codex-plugin/plugin.json',
                issues,
                forbid_skills_key=False,
            )
        skills = entry.get('skills', [])
        if isinstance(skills, list):
            for raw_sk in skills:
                sk = str(raw_sk).removeprefix('./').rstrip('/')
                if sk:
                    registered_skills.add(sk)

    bundle_name = str(mkt.get('name', 'agent-skills'))
    if (root / 'plugins' / bundle_name).is_dir():
        _validate_plugin_manifest_file(
            root,
            f'plugins/{bundle_name}/.claude-plugin/plugin.json',
            issues,
            forbid_skills_key=True,
        )
        _validate_plugin_manifest_file(
            root,
            f'plugins/{bundle_name}/plugin.json',
            issues,
            forbid_skills_key=True,
        )

    for extra_rel in (
        '.agents/plugins/marketplace.json',
        '.cursor-plugin/marketplace.json',
        '.grok-plugin/marketplace.json',
        'gemini-extension.json',
    ):
        if (root / extra_rel).exists():
            _load_json(root / extra_rel, extra_rel, 'MKT01', 'MKT02', issues)

    return registered_plugins, registered_skills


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
    try:
        fm, _ = _parse_frontmatter(skill_md)
    except OSError as err:
        issues.append(
            ValidationIssue(
                'ERROR',
                'FS01',
                f'{rel_skill}/SKILL.md',
                f'Dangling symlink or unreadable file: {err}',
            )
        )
        return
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


def _check_markdown_links(
    root: pathlib.Path,
    md_file: pathlib.Path,
    issues: list[ValidationIssue],
    boundary: pathlib.Path | None = None,
) -> None:
    """Checks relative markdown links stay in bounds and exist."""
    rel_md = md_file.relative_to(root).as_posix()
    try:
        body = md_file.read_text(encoding='utf-8', errors='replace')
    except OSError as err:
        issues.append(
            ValidationIssue(
                'ERROR',
                'FS01',
                rel_md,
                f'Dangling symlink or unreadable file: {err}',
            )
        )
        return
    resolved_root = root.resolve()
    resolved_boundary = (boundary or root).resolve()
    for target in _iter_markdown_links(body):
        if target.startswith(('http://', 'https://', 'mailto:', '#')):
            continue
        clean = target.split('#', 1)[0]
        if not clean:
            continue
        resolved = (md_file.parent / clean).resolve()
        if not resolved.is_relative_to(resolved_root):
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'LNK01',
                    rel_md,
                    f'Relative link escapes repository root: {target}',
                )
            )
            continue
        if not resolved.is_relative_to(resolved_boundary):
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'LNK01',
                    rel_md,
                    f'Relative link escapes skill directory: {target}',
                )
            )
            continue
        if not resolved.exists():
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'LNK01',
                    rel_md,
                    f'Broken relative link: {target}',
                )
            )


def _check_skill_links(
    root: pathlib.Path,
    skill_dir: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Checks relative markdown links inside a skill directory."""
    for md_file in sorted(skill_dir.rglob('*.md')):
        if md_file.is_symlink() and not md_file.exists():
            continue
        _check_markdown_links(root, md_file, issues, boundary=skill_dir)


def _validate_repo_doc_links(
    root: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Checks relative links in root, docs/, and plugin README files."""
    candidates: list[pathlib.Path] = [
        root / 'README.md',
        root / 'CONTRIBUTING.md',
        root / 'SECURITY.md',
    ]
    docs_dir = root / 'docs'
    if docs_dir.is_dir():
        candidates.extend(sorted(docs_dir.rglob('*.md')))
    plugins_dir = root / 'plugins'
    if plugins_dir.is_dir():
        for pdir in sorted(plugins_dir.iterdir()):
            if pdir.is_dir():
                candidates.append(pdir / 'README.md')
    for md_file in candidates:
        if md_file.is_file():
            _check_markdown_links(root, md_file, issues)


def _validate_skills(
    root: pathlib.Path,
    registered_plugins: set[str],
    registered_skills: set[str],
    issues: list[ValidationIssue],
) -> int:
    """Validates root skills, collection registration, and plugin trees."""
    for col in COLLECTIONS:
        if col not in registered_plugins:
            issues.append(
                ValidationIssue(
                    'ERROR',
                    'DOM01',
                    col,
                    f'Collection `{col}` not registered in marketplace.json.',
                )
            )

    discovered: set[str] = set()
    for entry in sorted(root.iterdir()):
        if entry.name.startswith('.') or entry.name in NON_SKILL_DIRS:
            continue
        if entry.is_dir() and not entry.is_symlink():
            if (entry / 'SKILL.md').is_file():
                discovered.add(entry.name)
                _validate_one_skill(root, entry, issues)

    for sk in sorted(discovered - registered_skills):
        issues.append(
            ValidationIssue(
                'ERROR',
                'SKL04',
                sk,
                f'Root skill `{sk}` is not listed in marketplace.json.',
            )
        )
    for sk in sorted(registered_skills - discovered):
        issues.append(
            ValidationIssue(
                'ERROR',
                'SKL01',
                sk,
                f'Registered skill `{sk}` is missing at repository root.',
            )
        )

    plugins_dir = root / 'plugins'
    if plugins_dir.is_dir():
        for item in sorted(plugins_dir.rglob('*')):
            if item.is_symlink():
                issues.append(
                    ValidationIssue(
                        'ERROR',
                        'PLG05',
                        item.relative_to(root).as_posix(),
                        'Symlink found in plugins/; Agent Plugins requires '
                        'real files.',
                    )
                )

    return len(discovered)


def _scan_file_lines(
    fp: pathlib.Path,
    rel: str,
    leak_rules: tuple[tuple[str, re.Pattern[str]], ...],
    term_rules: tuple[tuple[str, re.Pattern[str]], ...],
    issues: list[ValidationIssue],
) -> None:
    """Scans one file for internal leaks and banned licensing phrasing."""
    try:
        text = fp.read_text(encoding='utf-8', errors='ignore')
    except OSError as err:
        issues.append(
            ValidationIssue(
                'ERROR',
                'FS01',
                rel,
                f'Dangling symlink or unreadable file: {err}',
            )
        )
        return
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


def _should_skip_root_teamwork(root: pathlib.Path) -> bool:
    """Returns True only when root/.agents/teamwork is real and untracked."""
    agents_dir = root / '.agents'
    teamwork_dir = agents_dir / 'teamwork'
    if (
        agents_dir.is_symlink()
        or teamwork_dir.is_symlink()
        or not teamwork_dir.is_dir()
        or not (root / '.git').exists()
    ):
        return False
    try:
        proc = subprocess.run(
            ['git', '-C', str(root), 'ls-files', '--', '.agents/teamwork'],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and not proc.stdout.strip()


def _scan_leaks(root: pathlib.Path, issues: list[ValidationIssue]) -> int:
    """Scans repository text files for internal leaks, secrets, and terms."""
    leak_rules = _build_leak_rules()
    term_rules = _build_term_rules()
    skip_root_teamwork = _should_skip_root_teamwork(root)
    root_resolved = root.resolve()
    root_agents = root / '.agents'
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        base = pathlib.Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            if skip_root_teamwork and base == root_agents and d == 'teamwork':
                continue
            dp = base / d
            if dp.is_symlink():
                if not dp.exists() or not dp.resolve().is_relative_to(
                    root_resolved
                ):
                    issues.append(
                        ValidationIssue(
                            'ERROR',
                            'FS01',
                            dp.relative_to(root).as_posix(),
                            'Symlink directory escapes repository root.',
                        )
                    )
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            fp = base / fname
            if fp == root / '.git':
                continue
            rel = fp.relative_to(root).as_posix()
            if fp.is_symlink() and not fp.exists():
                issues.append(
                    ValidationIssue(
                        'ERROR',
                        'FS01',
                        rel,
                        'Dangling symlink or unreadable file.',
                    )
                )
                continue
            if fp.suffix.lower() in BINARY_SUFFIXES:
                continue
            scanned += 1
            _scan_file_lines(fp, rel, leak_rules, term_rules, issues)
    return scanned


def _embedded_checks(root: pathlib.Path) -> tuple[tuple[str, list[str]], ...]:
    """Returns embedded script verification commands."""
    py = sys.executable
    acc = root / 'atomic-conventional-commits/scripts/check_atomic_commit.py'
    sdd = root / 'spec-driven-design/scripts/check_sdd_spec.py'
    kof = root / 'sdd-execution-kickoff/scripts/sdd_kickoff_tool.py'
    doc_dir = root / 'developer-docs-style'
    doc = doc_dir / 'scripts/check_doc_style.py'
    cdc = root / 'contract-driven-verification/scripts/check_contracts.py'
    dst = (
        root
        / 'deterministic-simulation-testing/scripts/check_test_determinism.py'
    )
    evo = (
        root / 'evolutionary-api-migration/scripts/check_migration_boundary.py'
    )
    tad = (
        root
        / 'tests-as-data-and-verification-shapes/scripts/'
        'audit_test_architecture.py'
    )
    leg = (
        root
        / 'legacy-characterization-and-seam-discovery/scripts/'
        'check_legacy_seams.py'
    )
    dat = (
        root
        / 'data-contracts-and-agent-ready-data/scripts/check_data_product.py'
    )
    ftg = (
        root / 'feature-toggle-lifecycle/scripts/check_feature_toggles.py'
    )
    obs = (
        root
        / 'domain-oriented-observability/scripts/'
        'check_domain_observability.py'
    )
    evt = (
        root
        / 'event-driven-and-cqrs-boundaries/scripts/'
        'check_event_architecture.py'
    )
    dcp = (
        root
        / 'distributed-coordination-patterns/scripts/'
        'check_distributed_coordination.py'
    )
    res = (
        root
        / 'resilient-integration-patterns/scripts/'
        'check_resilience_boundaries.py'
    )
    dbm = (
        root / 'evolutionary-database-design/scripts/check_db_migrations.py'
    )
    ddd = (
        root
        / 'bounded-context-and-domain-modeling/scripts/'
        'check_domain_boundaries.py'
    )
    ref = (
        root
        / 'automated-codemods-and-safe-refactoring/scripts/'
        'check_refactoring_safety.py'
    )
    adr = (
        root
        / 'architecture-decision-records-and-fitness/scripts/'
        'check_adr_fitness.py'
    )
    cdp = (
        root
        / 'continuous-delivery-and-reproducible-pipelines/scripts/'
        'check_delivery_pipeline.py'
    )
    fma = (
        root
        / 'frontend-modular-architecture/scripts/'
        'check_frontend_architecture.py'
    )
    prf = (
        root
        / 'mechanical-sympathy-and-performance-invariants/scripts/'
        'check_performance_invariants.py'
    )
    hrn = root / 'coding-agent-harness-engineering/scripts/audit_harness.py'
    dur = root / 'durable-agent-execution/scripts/check_durable_workflow.py'
    sec = (
        root
        / 'agentic-security-boundaries/scripts/check_agent_security.py'
    )
    dsl = (
        root
        / 'llm-dsl-and-structured-boundaries/scripts/check_llm_boundaries.py'
    )
    orc = (
        root
        / 'orchestrator-working-memory-budget/scripts/'
        'check_orchestration_budget.py'
    )
    sync = root / 'scripts/sync_skills.py'
    sync_ide = root / 'scripts/sync_ide_skills.py'
    gen_plugins = root / 'scripts/generate_plugins.py'
    build_gem = root / 'scripts/build_gemini_extension.py'
    validator = root / 'scripts/validate_skills.py'
    return (
        (
            'py_compile scripts',
            [
                py,
                '-B',
                '-m',
                'py_compile',
                str(sync),
                str(sync_ide),
                str(gen_plugins),
                str(build_gem),
                str(validator),
                str(acc),
                str(sdd),
                str(kof),
                str(doc),
                str(hrn),
                str(dur),
                str(cdc),
                str(dst),
                str(evo),
                str(sec),
                str(dsl),
                str(orc),
                str(tad),
                str(leg),
                str(dat),
                str(ftg),
                str(obs),
                str(evt),
                str(dcp),
                str(res),
                str(dbm),
                str(ddd),
                str(ref),
                str(adr),
                str(cdp),
                str(fma),
                str(prf),
            ],
        ),
        ('generate_plugins --help', [py, '-B', str(gen_plugins), '--help']),
        ('sync_ide_skills --help', [py, '-B', str(sync_ide), '--help']),
        ('build_gemini_extension --help', [py, '-B', str(build_gem), '--help']),
        ('check_atomic_commit --help', [py, '-B', str(acc), '--help']),
        ('check_sdd_spec --help', [py, '-B', str(sdd), '--help']),
        ('sdd_kickoff_tool --help', [py, '-B', str(kof), '--help']),
        ('check_doc_style --help', [py, '-B', str(doc), '--help']),
        (
            'check_doc_style self-dogfood',
            [py, '-B', str(doc), str(doc_dir), '--public-repo', '--strict'],
        ),
        ('audit_harness --help', [py, '-B', str(hrn), '--help']),
        ('check_durable_workflow --help', [py, '-B', str(dur), '--help']),
        ('check_contracts --help', [py, '-B', str(cdc), '--help']),
        ('check_test_determinism --help', [py, '-B', str(dst), '--help']),
        ('check_migration_boundary --help', [py, '-B', str(evo), '--help']),
        ('check_agent_security --help', [py, '-B', str(sec), '--help']),
        ('check_llm_boundaries --help', [py, '-B', str(dsl), '--help']),
        (
            'check_orchestration_budget --help',
            [py, '-B', str(orc), '--help'],
        ),
        ('audit_test_architecture --help', [py, '-B', str(tad), '--help']),
        ('check_legacy_seams --help', [py, '-B', str(leg), '--help']),
        ('check_data_product --help', [py, '-B', str(dat), '--help']),
        ('check_feature_toggles --help', [py, '-B', str(ftg), '--help']),
        (
            'check_domain_observability --help',
            [py, '-B', str(obs), '--help'],
        ),
        ('check_event_architecture --help', [py, '-B', str(evt), '--help']),
        (
            'check_distributed_coordination --help',
            [py, '-B', str(dcp), '--help'],
        ),
        (
            'check_resilience_boundaries --help',
            [py, '-B', str(res), '--help'],
        ),
        ('check_db_migrations --help', [py, '-B', str(dbm), '--help']),
        ('check_domain_boundaries --help', [py, '-B', str(ddd), '--help']),
        ('check_refactoring_safety --help', [py, '-B', str(ref), '--help']),
        ('check_adr_fitness --help', [py, '-B', str(adr), '--help']),
        ('check_delivery_pipeline --help', [py, '-B', str(cdp), '--help']),
        (
            'check_frontend_architecture --help',
            [py, '-B', str(fma), '--help'],
        ),
        (
            'check_performance_invariants --help',
            [py, '-B', str(prf), '--help'],
        ),
        (
            'sync_skills dry-run',
            [py, '-B', str(sync), '--target', 'agents', '--json'],
        ),
        (
            'unit and mutation tests',
            [
                py,
                '-B',
                '-m',
                'unittest',
                'discover',
                '-s',
                'tests',
                '-p',
                'test_*.py',
            ],
        ),
    )


def _run_embedded_scripts(
    root: pathlib.Path,
    issues: list[ValidationIssue],
) -> None:
    """Runs script self-tests and CLI smoke probes without repo bytecode."""
    with tempfile.TemporaryDirectory(prefix='validate_pycache_') as tmpdir:
        py_compile_env = os.environ.copy()
        py_compile_env['PYTHONPYCACHEPREFIX'] = tmpdir
        run_env = os.environ.copy()
        run_env.pop('PYTHONPYCACHEPREFIX', None)
        run_env['PYTHONDONTWRITEBYTECODE'] = '1'
        for label, cmd in _embedded_checks(root):
            env = py_compile_env if label == 'py_compile scripts' else run_env
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=300,
                    check=False,
                )
            except subprocess.TimeoutExpired as err:
                issues.append(
                    ValidationIssue(
                        'ERROR',
                        'SCR01',
                        label,
                        f'Timed out after {err.timeout}s.',
                    )
                )
                continue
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
    """Runs repository manifest, link, hygiene, and script validation.

    Args:
        argv: Optional. The argument sequence to parse. Defaults to `sys.argv`
            when `None`.

    Returns:
        The process exit code: `0` if validation passes, or `1` if errors exist
        (or warnings exist when `--strict` is set).
    """
    args = _parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    issues: list[ValidationIssue] = []

    reg_plugins, reg_skills = _validate_manifests(root, issues)
    skill_count = _validate_skills(root, reg_plugins, reg_skills, issues)
    _validate_repo_doc_links(root, issues)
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
