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
"""Unit and regression tests for scripts/validate_skills.py."""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_VALIDATOR = _REPO_ROOT / 'scripts' / 'validate_skills.py'
_COLLECTIONS: tuple[str, ...] = (
    'engineering-skills',
    'agent-architecture-skills',
    'autonomous-sdlc-skills',
    'product-and-craft-skills',
)


def _create_minimal_repo(repo: pathlib.Path) -> pathlib.Path:
    """Creates a minimal valid repository tree with all 4 collections."""
    (repo / '.claude-plugin').mkdir(parents=True, exist_ok=True)
    plugins = []
    for idx, col in enumerate(_COLLECTIONS):
        pdir = repo / 'plugins' / col
        (pdir / '.claude-plugin').mkdir(parents=True, exist_ok=True)
        (pdir / '.codex-plugin').mkdir(parents=True, exist_ok=True)
        (pdir / 'skills').mkdir(parents=True, exist_ok=True)
        manifest = {
            'name': col,
            'version': '1.0.0',
            'description': f'Skills for {col}.',
        }
        (pdir / 'plugin.json').write_text(
            json.dumps(manifest), encoding='utf-8'
        )
        (pdir / '.claude-plugin' / 'plugin.json').write_text(
            json.dumps(manifest), encoding='utf-8'
        )
        (pdir / '.codex-plugin' / 'plugin.json').write_text(
            json.dumps({**manifest, 'skills': './skills/'}), encoding='utf-8'
        )
        (pdir / 'README.md').write_text(
            f'# {col}\n\nValid plugin readme.\n',
            encoding='utf-8',
        )
        skills = ['./demo-skill'] if idx == 0 else []
        plugins.append({
            'name': col,
            'source': './',
            'strict': False,
            'skills': skills,
        })

    (repo / '.claude-plugin' / 'marketplace.json').write_text(
        json.dumps(
            {
                'name': 'agent-skills',
                'metadata': {'version': '1.0.0'},
                'plugins': plugins,
            }
        ),
        encoding='utf-8',
    )
    (repo / 'docs').mkdir(parents=True, exist_ok=True)
    (repo / 'docs' / 'guide.md').write_text(
        '# Guide\n\nSee [root](../README.md).\n',
        encoding='utf-8',
    )
    (repo / 'README.md').write_text(
        '# Agent Skills\n\nSee [guide](./docs/guide.md).\n',
        encoding='utf-8',
    )
    skill_dir = repo / 'demo-skill'
    (skill_dir / 'references').mkdir(parents=True, exist_ok=True)
    (skill_dir / 'references' / 'notes.md').write_text(
        '# Notes\n',
        encoding='utf-8',
    )
    (skill_dir / 'SKILL.md').write_text(
        '---\n'
        'name: demo-skill\n'
        'description: Minimal valid demo skill.\n'
        '---\n\n'
        '# Demo Skill\n\n'
        'Read [notes](references/notes.md).\n',
        encoding='utf-8',
    )
    return skill_dir


def _run_git(repo: pathlib.Path, *args: str) -> None:
    """Runs git inside an isolated temporary repository."""
    env = {
        **os.environ,
        'GIT_AUTHOR_NAME': 'Validator Tester',
        'GIT_AUTHOR_EMAIL': 'tester@example.com',
        'GIT_COMMITTER_NAME': 'Validator Tester',
        'GIT_COMMITTER_EMAIL': 'tester@example.com',
    }
    proc = subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): "
            f'{proc.stderr or proc.stdout}'
        )


def _init_git_repo(repo: pathlib.Path) -> None:
    """Initializes a fresh temporary git repository with example identity."""
    _run_git(repo, 'init')
    _run_git(repo, 'config', 'user.name', 'Validator Tester')
    _run_git(repo, 'config', 'user.email', 'tester@example.com')
    _run_git(repo, 'config', 'commit.gpgsign', 'false')


def _load_validator_module():
    """Loads scripts/validate_skills.py without writing bytecode."""
    spec = importlib.util.spec_from_file_location(
        'validate_skills_under_test', _VALIDATOR
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_validator(
    repo: pathlib.Path,
    *,
    as_json: bool = True,
    strict: bool = True,
) -> tuple[subprocess.CompletedProcess[str], dict[str, object] | None]:
    """Executes validate_skills.py against an isolated fixture repository."""
    cmd = [sys.executable, '-B', str(_VALIDATOR), '--root', str(repo)]
    if strict:
        cmd.append('--strict')
    if as_json:
        cmd.append('--json')
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    payload: dict[str, object] | None = None
    if as_json and proc.stdout.strip():
        payload = json.loads(proc.stdout)
    return proc, payload


class ValidateSkillsRegressionTest(unittest.TestCase):
    """Red->Green regression proofs for VAL-B1, VAL-B2, VAL-B3 & git rules."""

    def test_val_b1_non_utf8_and_nonfinite_manifests_fail_closed(self) -> None:
        """Non-UTF-8 or NaN/Infinity manifests record structured errors."""
        with tempfile.TemporaryDirectory(prefix='val_b1_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            mkt = repo / '.claude-plugin' / 'marketplace.json'
            valid_mkt = mkt.read_text(encoding='utf-8')
            plg = (
                repo
                / 'plugins'
                / 'engineering-skills'
                / '.claude-plugin'
                / 'plugin.json'
            )
            valid_plg = plg.read_text(encoding='utf-8')

            # Red 1: non-UTF-8 marketplace.json (JSON + text modes)
            mkt.write_bytes(b'\xff\xfe\x00')
            proc_json, data = _run_validator(repo, as_json=True)
            self.assertEqual(proc_json.returncode, 1)
            self.assertNotIn('Traceback', proc_json.stderr)
            assert data is not None
            self.assertFalse(data['ok'])
            codes = {i['code'] for i in data['issues']}
            self.assertIn('MKT02', codes)

            proc_txt, _ = _run_validator(repo, as_json=False)
            self.assertEqual(proc_txt.returncode, 1)
            self.assertNotIn('Traceback', proc_txt.stderr)
            self.assertIn('MKT02', proc_txt.stdout)

            # Red 2: non-RFC-8259 NaN in marketplace.json
            mkt.write_text(
                '{"name": "m", "version": "1", "plugins": [], "x": NaN}',
                encoding='utf-8',
            )
            proc_nan, data_nan = _run_validator(repo, as_json=True)
            self.assertEqual(proc_nan.returncode, 1)
            self.assertNotIn('Traceback', proc_nan.stderr)
            assert data_nan is not None
            self.assertIn('MKT02', {i['code'] for i in data_nan['issues']})

            # Restore marketplace.json; Red 3: non-UTF-8 plugin.json
            mkt.write_text(valid_mkt, encoding='utf-8')
            plg.write_bytes(b'\x80\x81\x82')
            proc_plg, data_plg = _run_validator(repo, as_json=True)
            self.assertEqual(proc_plg.returncode, 1)
            self.assertNotIn('Traceback', proc_plg.stderr)
            assert data_plg is not None
            self.assertIn('PLG02', {i['code'] for i in data_plg['issues']})

            # Red 4: Infinity in plugin.json
            plg.write_text(
                '{"name": "e", "version": "1", "description": "d", '
                '"limit": Infinity}',
                encoding='utf-8',
            )
            proc_inf, data_inf = _run_validator(repo, as_json=True)
            self.assertEqual(proc_inf.returncode, 1)
            self.assertNotIn('Traceback', proc_inf.stderr)
            assert data_inf is not None
            self.assertIn('PLG02', {i['code'] for i in data_inf['issues']})

            # Green: valid UTF-8 RFC-8259 manifests pass
            plg.write_text(valid_plg, encoding='utf-8')
            proc_ok, data_ok = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ok.returncode, 0)
            assert data_ok is not None
            self.assertTrue(data_ok['ok'])
            self.assertEqual(data_ok['errors'], 0)
            self.assertEqual(data_ok['warnings'], 0)

    def test_val_b2_dangling_symlink_fails_closed(self) -> None:
        """Dangling symlinks emit structured FS01 errors with no traceback."""
        with tempfile.TemporaryDirectory(prefix='val_b2_') as td:
            repo = pathlib.Path(td) / 'repo'
            skill_dir = _create_minimal_repo(repo)
            root_link = repo / 'dangling.md'
            bin_link = repo / 'broken.png'
            skill_link = skill_dir / 'orphan_link.md'
            os.symlink('/nonexistent/val_b2_target', root_link)
            os.symlink('/nonexistent/val_b2_img', bin_link)
            os.symlink('/nonexistent/val_b2_skill', skill_link)

            # Red: dangling symlinks return FS01 without crashing
            proc, data = _run_validator(repo, as_json=True)
            self.assertEqual(proc.returncode, 1)
            self.assertNotIn('Traceback', proc.stderr)
            assert data is not None
            fs_paths = {
                i['path'] for i in data['issues'] if i['code'] == 'FS01'
            }
            self.assertIn('dangling.md', fs_paths)
            self.assertIn('broken.png', fs_paths)
            self.assertIn(
                'demo-skill/orphan_link.md',
                fs_paths,
            )

            # Green: removing dangling symlinks restores exit 0
            root_link.unlink()
            bin_link.unlink()
            skill_link.unlink()
            proc_ok, data_ok = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ok.returncode, 0)
            assert data_ok is not None
            self.assertTrue(data_ok['ok'])
            self.assertEqual(data_ok['errors'], 0)

    def test_val_b3_relative_markdown_link_escapes_caught(self) -> None:
        """Links escaping repo root or skill dir fail LNK01; valid pass."""
        with tempfile.TemporaryDirectory(prefix='val_b3_') as td:
            base = pathlib.Path(td)
            outside = base / 'outside.txt'
            outside.write_text('external content\n', encoding='utf-8')
            repo = base / 'repo'
            skill_dir = _create_minimal_repo(repo)

            skill_md = skill_dir / 'SKILL.md'
            orig_skill = skill_md.read_text(encoding='utf-8')
            readme = repo / 'README.md'
            orig_readme = readme.read_text(encoding='utf-8')
            guide = repo / 'docs' / 'guide.md'
            orig_guide = guide.read_text(encoding='utf-8')

            # Red 1: SKILL.md link escaping repo root
            rel_escape = os.path.relpath(outside, skill_dir)
            skill_md.write_text(
                orig_skill + f'\n[escape]({rel_escape})\n',
                encoding='utf-8',
            )
            proc, data = _run_validator(repo, as_json=True)
            self.assertEqual(proc.returncode, 1)
            assert data is not None
            self.assertTrue(
                any(
                    i['code'] == 'LNK01'
                    and 'escapes repository root' in i['message']
                    for i in data['issues']
                ),
                data['issues'],
            )

            # Red 2: SKILL.md link staying in repo but escaping skill dir
            skill_md.write_text(
                orig_skill + '\n[root](../README.md)\n',
                encoding='utf-8',
            )
            proc_sk, data_sk = _run_validator(repo, as_json=True)
            self.assertEqual(proc_sk.returncode, 1)
            assert data_sk is not None
            self.assertTrue(
                any(
                    i['code'] == 'LNK01'
                    and 'escapes skill directory' in i['message']
                    for i in data_sk['issues']
                ),
                data_sk['issues'],
            )
            skill_md.write_text(orig_skill, encoding='utf-8')

            # Red 3: README.md and docs/guide.md links escaping repo root
            readme.write_text(
                orig_readme + '\n[ext](../outside.txt)\n',
                encoding='utf-8',
            )
            guide.write_text(
                orig_guide + '\n[ext](../../outside.txt)\n',
                encoding='utf-8',
            )
            proc_doc, data_doc = _run_validator(repo, as_json=True)
            self.assertEqual(proc_doc.returncode, 1)
            assert data_doc is not None
            escape_paths = {
                i['path']
                for i in data_doc['issues']
                if i['code'] == 'LNK01'
                and 'escapes repository root' in i['message']
            }
            self.assertEqual(escape_paths, {'README.md', 'docs/guide.md'})

            # Red 4: marketplace.json source escaping repo root
            readme.write_text(orig_readme, encoding='utf-8')
            guide.write_text(orig_guide, encoding='utf-8')
            mkt = repo / '.claude-plugin' / 'marketplace.json'
            orig_mkt = mkt.read_text(encoding='utf-8')
            mkt_obj = json.loads(orig_mkt)
            mkt_obj['plugins'].append(
                {'name': 'escape-plugin', 'source': '../outside'}
            )
            mkt.write_text(json.dumps(mkt_obj), encoding='utf-8')
            proc_mkt, data_mkt = _run_validator(repo, as_json=True)
            self.assertEqual(proc_mkt.returncode, 1)
            assert data_mkt is not None
            self.assertTrue(
                any(
                    i['code'] == 'PLG02'
                    and 'escapes repository root' in i['message']
                    for i in data_mkt['issues']
                ),
                data_mkt['issues'],
            )

            # Green: restored valid links and manifests pass
            mkt.write_text(orig_mkt, encoding='utf-8')
            proc_ok, data_ok = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ok.returncode, 0)
            assert data_ok is not None
            self.assertTrue(data_ok['ok'])
            self.assertEqual(data_ok['errors'], 0)

    def test_worktree_root_git_skipped_and_nested_git_caught(self) -> None:
        """Root worktree .git file is skipped; nested docs/.git fails leak."""
        with tempfile.TemporaryDirectory(prefix='val_git_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            synthetic_path = ''.join(
                ('gitdir: /usr/', 'local/', 'goo', 'gle/worktree/wt\n')
            )

            # Green: root worktree .git file is skipped cleanly
            (repo / '.git').write_text(synthetic_path, encoding='utf-8')
            proc_ok, data_ok = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ok.returncode, 0)
            assert data_ok is not None
            self.assertTrue(data_ok['ok'])
            self.assertEqual(data_ok['errors'], 0)

            # Red: nested docs/.git file is NOT skipped (fail-closed)
            nested_git = repo / 'docs' / '.git'
            nested_git.write_text(synthetic_path, encoding='utf-8')
            proc_bad, data_bad = _run_validator(repo, as_json=True)
            self.assertEqual(proc_bad.returncode, 1)
            assert data_bad is not None
            self.assertTrue(
                any(
                    i['code'] == 'LEAK_CORP_HOME'
                    and i['path'].startswith('docs/.git:')
                    for i in data_bad['issues']
                ),
                data_bad['issues'],
            )

    def test_root_agents_teamwork_git_gated_and_fail_closed(self) -> None:
        """Git-gated .agents/teamwork skip passes only untracked real dirs."""
        synthetic_leak = ''.join(
            ('workspace: /usr/', 'local/', 'goo', 'gle/home/demo\n')
        )

        # (a) Untracked .agents/teamwork/ORIGINAL_REQUEST.md in git repo -> PASS
        with tempfile.TemporaryDirectory(prefix='val_tw_a_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            _init_git_repo(repo)
            tw_file = repo / '.agents' / 'teamwork' / 'ORIGINAL_REQUEST.md'
            tw_file.parent.mkdir(parents=True, exist_ok=True)
            tw_file.write_text(synthetic_leak, encoding='utf-8')

            proc_ok, data_ok = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout + proc_ok.stderr)
            assert data_ok is not None
            self.assertTrue(data_ok['ok'])
            self.assertEqual(data_ok['errors'], 0)
            self.assertEqual(data_ok['warnings'], 0)

            # (b) Tracked/staged .agents/teamwork/ORIGINAL_REQUEST.md -> FAIL
            _run_git(repo, 'add', '.agents/teamwork/ORIGINAL_REQUEST.md')
            proc_staged, data_staged = _run_validator(repo, as_json=True)
            self.assertEqual(proc_staged.returncode, 1)
            assert data_staged is not None
            self.assertTrue(
                any(
                    i['code'] == 'LEAK_CORP_HOME'
                    and i['path'].startswith(
                        '.agents/teamwork/ORIGINAL_REQUEST.md:'
                    )
                    for i in data_staged['issues']
                ),
                data_staged['issues'],
            )

        # (c) .agents/teamwork/ORIGINAL_REQUEST.md in non-git dir -> FAIL
        with tempfile.TemporaryDirectory(prefix='val_tw_c_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            tw_file = repo / '.agents' / 'teamwork' / 'ORIGINAL_REQUEST.md'
            tw_file.parent.mkdir(parents=True, exist_ok=True)
            tw_file.write_text(synthetic_leak, encoding='utf-8')

            proc_ng, data_ng = _run_validator(repo, as_json=True)
            self.assertEqual(proc_ng.returncode, 1)
            assert data_ng is not None
            self.assertTrue(
                any(
                    i['code'] == 'LEAK_CORP_HOME'
                    and i['path'].startswith(
                        '.agents/teamwork/ORIGINAL_REQUEST.md:'
                    )
                    for i in data_ng['issues']
                ),
                data_ng['issues'],
            )

        # (d) .agents/skills/leak.md in git repo -> FAIL
        with tempfile.TemporaryDirectory(prefix='val_tw_d_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            _init_git_repo(repo)
            skills_leak = repo / '.agents' / 'skills' / 'leak.md'
            skills_leak.parent.mkdir(parents=True, exist_ok=True)
            skills_leak.write_text(synthetic_leak, encoding='utf-8')

            proc_sk, data_sk = _run_validator(repo, as_json=True)
            self.assertEqual(proc_sk.returncode, 1)
            assert data_sk is not None
            self.assertTrue(
                any(
                    i['code'] == 'LEAK_CORP_HOME'
                    and i['path'].startswith('.agents/skills/leak.md:')
                    for i in data_sk['issues']
                ),
                data_sk['issues'],
            )

        # (e) Nested docs/.agents/teamwork/leak.md in git repo -> FAIL
        with tempfile.TemporaryDirectory(prefix='val_tw_e_') as td:
            repo = pathlib.Path(td) / 'repo'
            _create_minimal_repo(repo)
            _init_git_repo(repo)
            nested_tw = repo / 'docs' / '.agents' / 'teamwork' / 'leak.md'
            nested_tw.parent.mkdir(parents=True, exist_ok=True)
            nested_tw.write_text(synthetic_leak, encoding='utf-8')

            proc_nest, data_nest = _run_validator(repo, as_json=True)
            self.assertEqual(proc_nest.returncode, 1)
            assert data_nest is not None
            self.assertTrue(
                any(
                    i['code'] == 'LEAK_CORP_HOME'
                    and i['path'].startswith('docs/.agents/teamwork/leak.md:')
                    for i in data_nest['issues']
                ),
                data_nest['issues'],
            )

        # (f) Symlink .agents/teamwork pointing outside repo -> FAIL (FS01)
        with tempfile.TemporaryDirectory(prefix='val_tw_f_') as td:
            base = pathlib.Path(td)
            outside_dir = base / 'outside_teamwork'
            outside_dir.mkdir(parents=True, exist_ok=True)
            (outside_dir / 'ORIGINAL_REQUEST.md').write_text(
                synthetic_leak, encoding='utf-8'
            )
            repo = base / 'repo'
            _create_minimal_repo(repo)
            _init_git_repo(repo)
            (repo / '.agents').mkdir(parents=True, exist_ok=True)
            os.symlink(outside_dir, repo / '.agents' / 'teamwork')

            proc_sym, data_sym = _run_validator(repo, as_json=True)
            self.assertEqual(proc_sym.returncode, 1)
            self.assertNotIn('Traceback', proc_sym.stderr)
            assert data_sym is not None
            self.assertTrue(
                any(
                    i['code'] == 'FS01' and i['path'] == '.agents/teamwork'
                    for i in data_sym['issues']
                ),
                data_sym['issues'],
            )

    def test_embedded_script_timeout_emits_structured_scr01(self) -> None:
        """_run_embedded_scripts records TimeoutExpired as structured SCR01."""
        vs = _load_validator_module()
        with tempfile.TemporaryDirectory(prefix='val_timeout_') as td:
            repo = pathlib.Path(td)
            issues: list[object] = []
            fake_checks = (
                ('slow script probe', [sys.executable, '-B', '-c', 'pass']),
            )
            with (
                mock.patch.object(
                    vs, '_embedded_checks', return_value=fake_checks
                ),
                mock.patch.object(
                    vs.subprocess,
                    'run',
                    side_effect=subprocess.TimeoutExpired(
                        cmd=fake_checks[0][1], timeout=300
                    ),
                ) as run_mock,
            ):
                vs._run_embedded_scripts(repo, issues)

            self.assertEqual(run_mock.call_count, 1)
            self.assertEqual(run_mock.call_args.kwargs.get('timeout'), 300)
            self.assertEqual(len(issues), 1)
            issue = issues[0]
            self.assertEqual(issue.severity, 'ERROR')
            self.assertEqual(issue.code, 'SCR01')
            self.assertEqual(issue.path, 'slow script probe')
            self.assertIn('Timed out', issue.message)


if __name__ == '__main__':
    unittest.main()
