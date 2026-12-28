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
"""Validates Markdown and HTML developer documentation against style rules DOC01 through DOC20.

Supports `--diff-only` hunk scoping and code-token parity for brownfield
repositories, as well as `--public-repo` leak hygiene for open-source
repositories.

Typical usage:
    python3 -B scripts/check_doc_style.py docs/ --strict
    python3 -B scripts/check_doc_style.py --diff-only --strict --public-repo
    python3 -B scripts/check_doc_style.py README.md --format json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from collections.abc import Sequence
import dataclasses
import json
import os
import pathlib
import re
import subprocess


DOC_EXTENSIONS: frozenset[str] = frozenset({
    '.md',
    '.markdown',
    '.mdx',
    '.html',
    '.htm',
})

SKIP_DIRS: frozenset[str] = frozenset({
    '.git',
    '.venv',
    '__pycache__',
    '.pytest_cache',
    '.ruff_cache',
    'node_modules',
    'dist',
    'build',
})


@dataclasses.dataclass(frozen=True)
class RuleSpec:
    """Holds declarative metadata for a single documentation style rule.

    Attributes:
        code: The rule identifier, such as `"DOC01"`.
        wall: The governance wall category that owns the rule.
        severity: The default severity level, either `"ERROR"` or `"WARNING"`.
        summary: A one-sentence description of what the rule enforces.
        default_instruction: The default remediation instruction shown when a
            finding does not supply a custom one.
    """

    code: str
    wall: str
    severity: str
    summary: str
    default_instruction: str


RULE_SPECS: dict[str, RuleSpec] = {
    'DOC01': RuleSpec(
        'DOC01',
        'W1-Contract',
        'ERROR',
        'Avoid Latin and informal abbreviations in prose.',
        'Replace Latin or slang abbreviations with plain English equivalents.',
    ),
    'DOC02': RuleSpec(
        'DOC02',
        'W1-Contract',
        'ERROR',
        'Avoid non-inclusive, ableist, violent, or gendered terms in prose.',
        'Replace with precise, inclusive engineering terminology.',
    ),
    'DOC03': RuleSpec(
        'DOC03',
        'W1-Contract',
        'WARNING',
        'Avoid subjective or condescending qualifiers.',
        'Remove subjective adverbs or state concrete prerequisites instead.',
    ),
    'DOC04': RuleSpec(
        'DOC04',
        'W1-Contract',
        'WARNING',
        'Avoid bloated phrases, expletive openers, and dangling This/That.',
        'Tighten phrasing or name the concrete noun acting as subject.',
    ),
    'DOC05': RuleSpec(
        'DOC05',
        'W1-Contract',
        'WARNING',
        'Avoid temporal anchors, first-person let\'s, and excessive claims.',
        'Write timeless, verifiable prose in second person and present tense.',
    ),
    'DOC06': RuleSpec(
        'DOC06',
        'W2-Parity',
        'ERROR',
        'Use descriptive link text; never use vague labels or raw URLs.',
        'Replace the link text with a short phrase naming the destination.',
    ),
    'DOC07': RuleSpec(
        'DOC07',
        'W2-Parity',
        'ERROR',
        'Provide meaningful alt text for images.',
        'Add concise alt text describing the image takeaway.',
    ),
    'DOC08': RuleSpec(
        'DOC08',
        'W2-Parity',
        'ERROR',
        'Use descriptive UPPER_SNAKE_CASE placeholders without YOUR_/MY_/foo.',
        'Replace with a descriptive UPPER_SNAKE_CASE placeholder name.',
    ),
    'DOC09': RuleSpec(
        'DOC09',
        'W2-Parity',
        'WARNING',
        'Use standard UI interaction verbs and bold UI labels (not quotes).',
        'Use bold for UI labels and precise verbs (click, select, clear, enter, press).',
    ),
    'DOC10': RuleSpec(
        'DOC10',
        'W2-Parity',
        'ERROR',
        'Use RFC 2606 reserved domains for example email addresses.',
        'Replace example email domains with example.com, example.org, or example.net.',
    ),
    'DOC11': RuleSpec(
        'DOC11',
        'W2-Parity',
        'ERROR',
        'Block internal hosts, trackers, template macros, and secrets in public repos.',
        'Remove internal hostnames, private tracker IDs, CMS macros, or secrets.',
    ),
    'DOC12': RuleSpec(
        'DOC12',
        'W3-MonolithLifecycle',
        'ERROR',
        'Use straight ASCII quotes and apostrophes.',
        'Replace curly quotation marks and typographic apostrophes with ASCII quotes.',
    ),
    'DOC13': RuleSpec(
        'DOC13',
        'W3-MonolithLifecycle',
        'WARNING',
        'Maintain valid sentence-case heading hierarchy, prefixes, and phrasing.',
        'Use one H1, sequential levels, sentence case, Optional: prefix, non--ing openers, and intro text.',
    ),
    'DOC14': RuleSpec(
        'DOC14',
        'W3-MonolithLifecycle',
        'WARNING',
        'Avoid exclamation marks, and/or, ellipses, double spaces, numeric dates, and color-only cues.',
        'Use periods, ISO/spelled-out dates, accessible cues, and single spaces.',
    ),
    'DOC15': RuleSpec(
        'DOC15',
        'W3-MonolithLifecycle',
        'WARNING',
        'Break up long sentences (>45w), walls of text (>7s), and dense table cells.',
        'Split dense prose into shorter sentences, paragraphs, or lists.',
    ),
    'DOC16': RuleSpec(
        'DOC16',
        'W3-MonolithLifecycle',
        'ERROR',
        'Avoid semantic HTML misuse (<u>, __bold__, UI <strong>, <br><br>).',
        'Use **bold** or <b> for UI labels and semantic tags for structure.',
    ),
    'DOC17': RuleSpec(
        'DOC17',
        'W4-SpecPolyglot',
        'WARNING',
        'Tag code fences and keep click-to-copy code/CLI blocks runnable.',
        'Add a language tag, remove ... omissions, avoid BNF brackets, and omit $ prompts in command-only blocks.',
    ),
    'DOC18': RuleSpec(
        'DOC18',
        'W4-SpecPolyglot',
        'WARNING',
        'Do not inflect code tokens; introduce lists completely; avoid single-item lists or 1-row tables.',
        'Add a noun after code tokens, write complete lead-in sentences, and avoid 1-item lists or 1-row tables.',
    ),
    'DOC19': RuleSpec(
        'DOC19',
        'W1-Contract',
        'WARNING',
        'Enforce present tense, direct imperatives, and API boolean/Default: formatting.',
        'Use present tense for steady-state behavior, drop imperative Please, avoid quoted booleans, and italicize *Default:*.',
    ),
    'DOC20': RuleSpec(
        'DOC20',
        'W2-Parity',
        'WARNING',
        'Preserve literal backticked code tokens during targeted brownfield edits (--diff-only).',
        'Preserve existing literal code identifiers/commands or confirm intentional replacement.',
    ),
}


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single documentation style violation.

    Attributes:
        rule: The style rule identifier, such as `"DOC01"`.
        wall: The governance wall category for the rule.
        severity: The finding severity, either `"ERROR"` or `"WARNING"`.
        file: The relative display path of the documentation file.
        line: The 1-based line number where the violation occurred.
        snippet: The matched text or token snippet from the source line.
        message: The human-readable description of the style violation.
        instruction: The actionable remediation guidance for fixing the issue.
    """

    rule: str
    wall: str
    severity: str
    file: str
    line: int
    snippet: str
    message: str
    instruction: str

    def to_dict(self) -> dict[str, object]:
        """Converts the finding into a JSON-serializable dictionary.

        Returns:
            A dictionary mapping each finding attribute to its value.
        """
        return {
            'rule': self.rule,
            'wall': self.wall,
            'severity': self.severity,
            'file': self.file,
            'line': self.line,
            'snippet': self.snippet,
            'message': self.message,
            'instruction': self.instruction,
        }


@dataclasses.dataclass
class DiffFileInfo:
    """Holds Git diff hunk metadata for a file checked in diff-only mode.

    Attributes:
        touched_lines: The set of 1-based line numbers added or modified in the
            diff.
        removed_lines: A list of raw line strings removed in the diff.
        added_lines: A list of raw line strings added in the diff.
        first_added_line: The 1-based line number of the first added line in
            the file.
    """

    touched_lines: set[int]
    removed_lines: list[str]
    added_lines: list[str]
    first_added_line: int


# --- Pattern Catalogs ---

LATIN_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)(?<!\w)e\.g\.(?!\w)'), 'e.g.', 'for example'),
    (re.compile(r'(?i)(?<!\w)i\.e\.(?!\w)'), 'i.e.', 'that is'),
    (re.compile(r'(?i)(?<!\w)etc\.(?!\w)'), 'etc.', 'and so on (or omit after "such as")'),
    (re.compile(r'(?i)\bvs\.?(?=\s)'), 'vs.', 'versus'),
    (re.compile(r'(?i)\ba\.k\.a\.|\baka\b'), 'aka', 'also known as'),
    (re.compile(r'(?i)\bvice\s+versa\b'), 'vice versa', 'an explicit restatement'),
    (re.compile(r'(?i)(?<!\w)viz\.(?!\w)'), 'viz.', 'namely'),
    (re.compile(r'(?i)(?<!\w)cf\.(?!\w)'), 'cf.', 'compare'),
)

INCLUSIVE_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)\bwhite[- ]?list(?:ed|ing|s)?\b'), 'whitelist', 'allowlist'),
    (re.compile(r'(?i)\bblack[- ]?list(?:ed|ing|s)?\b'), 'blacklist', 'denylist or blocklist'),
    (re.compile(r'(?i)\bmaster\b'), 'master', 'primary, main, or controller'),
    (re.compile(r'(?i)\bslave(?:s)?\b'), 'slave', 'replica, secondary, or worker'),
    (re.compile(r'(?i)\bsanity[- ]?check(?:s)?\b'), 'sanity check', 'quick check, coherence check, or smoke test'),
    (re.compile(r'(?i)\bdummy\b'), 'dummy', 'placeholder, sample, or synthetic'),
    (re.compile(r'(?i)\bman[- ]?hours?\b'), 'man-hours', 'person-hours'),
    (re.compile(r'(?i)\bmanpower\b'), 'manpower', 'staffing or workforce'),
    (re.compile(r'(?i)\bmankind\b'), 'mankind', 'humanity'),
    (re.compile(r'(?i)\bguys\b'), 'guys', 'everyone or team'),
    (re.compile(r'(?i)\b(?:he/she|his/her|him/her|s/he)\b'), 'he/she', 'singular they/their or you'),
    (re.compile(r'(?i)\bgrandfather(?:ed|ing)?\b'), 'grandfathered', 'legacy or exempt'),
    (re.compile(r'(?i)\b(?:cripple[ds]?|crippling|handicap(?:ped|s)?)\b'), 'ableist term', 'degrade or limit'),
    (re.compile(r'(?i)\b(?:crazy|insane|lame)\b'), 'ableist/subjective term', 'unexpected, extreme, or limited'),
    (re.compile(r'(?i)\b(?:blind|deaf)\s+to\b'), 'ableist metaphor', 'unaware of or ignoring'),
    (re.compile(r'(?i)\bkill(?:s|ed|ing)?\b'), 'kill', 'stop, end, or terminate (or format literal `kill` in code font)'),
    (re.compile(r'(?i)\babort(?:s|ed|ing)?\b'), 'abort', 'stop, cancel, or end'),
    (re.compile(r'(?i)\bnuke[ds]?\b'), 'nuke', 'delete or remove'),
)

SUBJECTIVE_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)\bsimply\b'), 'simply', 'Remove "simply" and state the step directly.'),
    (re.compile(r'(?i)\beasily\b'), 'easily', 'Remove "easily" and describe the concrete capability.'),
    (re.compile(r'(?i)\beffortless(?:ly)?\b'), 'effortless(ly)', 'Remove "effortless(ly)" and describe the concrete behavior.'),
    (re.compile(r'(?i)\bobviously\b'), 'obviously', 'Remove "obviously" and state the fact plainly.'),
    (re.compile(r'(?i)\bof\s+course\b'), 'of course', 'Remove "of course".'),
    (re.compile(r'(?i)\btrivial(?:ly)?\b'), 'trivial(ly)', 'Remove "trivial(ly)" and describe the scope objectively.'),
    (re.compile(r'(?i)\bstraightforward\b'), 'straightforward', 'Remove "straightforward" and let clear steps speak for themselves.'),
    (re.compile(r'(?i)\bcarefully\b'), 'carefully', 'Remove "carefully" and state the exact precaution or risk.'),
    (re.compile(r'(?i)\bproperly\b'), 'properly', 'Replace "properly" with the exact success criterion.'),
    (
        re.compile(r'(?i)\bjust\s+(?:click|run|add|use|open|select|type|enter|press|copy|paste|install|set|edit)\b'),
        'just <verb>',
        'Remove "just" before imperative verbs.',
    ),
    (
        re.compile(r'(?i)\bquickly\s+(?:create|deploy|build|install|configure|set up|start|get started|run)\b'),
        'quickly <verb>',
        'Remove "quickly" or cite measurable timing.',
    ),
)

BLOAT_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)\bin\s+order\s+to\b'), 'in order to', 'Replace "in order to" with "to".'),
    (re.compile(r'(?i)\b(?:is|are)\s+able\s+to\b'), 'is/are able to', 'Replace with "can".'),
    (re.compile(r'(?i)\bat\s+this\s+point\s+in\s+time\b'), 'at this point in time', 'Omit or replace with "now" if time-bound.'),
    (re.compile(r'(?i)\butiliz(?:e|es|ed|ing)\b'), 'utilize', 'Replace with "use".'),
    (re.compile(r'(?i)\bin\s+the\s+event\s+that\b'), 'in the event that', 'Replace with "if".'),
    (re.compile(r'(?i)\bprior\s+to\b'), 'prior to', 'Replace with "before".'),
    (re.compile(r'(?i)\bsubsequent\s+to\b'), 'subsequent to', 'Replace with "after".'),
    (re.compile(r'(?i)\bdue\s+to\s+the\s+fact\s+that\b'), 'due to the fact that', 'Replace with "because".'),
    (re.compile(r'(?i)\bfor\s+the\s+purpose\s+of\b'), 'for the purpose of', 'Replace with "to" or "for".'),
    (re.compile(r'(?i)\bwith\s+regard\s+to\b'), 'with regard to', 'Replace with "about" or "for".'),
)

THERE_OPENER_RE = re.compile(r'(?:^|[.!?]\s+)There\s+(?:is|are)\b')
DANGLING_THIS_RE = re.compile(
    r'(?:^|[.!?]\s+)(?:This|That)\s+'
    r'(?:is|was|will|can|may|might|allows|enables|lets|makes|prevents|ensures|'
    r'causes|creates|means|helps|provides|requires|gives|breaks|fails)\b'
)

TIMELESS_AND_CLAIMS_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)\bas\s+of\s+this\s+writing\b'), 'as of this writing', 'Remove temporal anchor; document current behavior directly.'),
    (re.compile(r'(?i)\bcurrently\b'), 'currently', 'Remove "currently" in product/reference docs; documentation implies current state.'),
    (re.compile(r'(?i)\b(?:does|do)\s+not\s+yet\b|\b(?:doesn\'t|don\'t)\s+yet\b'), 'does not yet', 'State current limitation without implying a future release commitment.'),
    (re.compile(r'(?i)\b(?:at\s+present|presently)\b'), 'at present/presently', 'Remove temporal anchor and use present tense.'),
    (re.compile(r'(?i)\bin\s+the\s+future\b'), 'in the future', 'Avoid speculating about future features.'),
    (re.compile(r'(?i)\b(?:coming\s+soon|will\s+soon)\b'), 'coming soon', 'Do not pre-announce future features.'),
    (re.compile(r'(?i)\blet\'s\b'), "let's", 'Address the reader directly in second person ("you" or imperative).'),
    (re.compile(r'(?i)\b(?:100%\s+secure|completely\s+secure|totally\s+secure)\b'), 'absolute security claim', 'Describe concrete security controls instead of absolute security promises.'),
    (re.compile(r'(?i)\bguaranteed\s+to\b'), 'guaranteed to', 'Avoid unqualified guarantees unless referencing an explicit SLA.'),
    (re.compile(r'(?i)\b(?:bulletproof|foolproof|best-in-class|world-class)\b'), 'excessive claim', 'Replace marketing superlatives with verifiable technical facts.'),
)

VAGUE_LINK_LABELS: frozenset[str] = frozenset({
    'click here',
    'here',
    'this page',
    'this link',
    'this document',
    'this doc',
    'this article',
    'this guide',
    'read more',
    'learn more',
    'more info',
    'more information',
    'link',
    'url',
    'website',
})

GENERIC_ALT_LABELS: frozenset[str] = frozenset({
    'image',
    'img',
    'screenshot',
    'diagram',
    'picture',
    'photo',
    'figure',
    'graphic',
    'icon',
    'placeholder',
})

MD_LINK_RE = re.compile(r'(?<!!)\[([^\]]+)\]\(([^)\s]+(?:\s+"[^"]*")?)\)')
HTML_LINK_RE = re.compile(r'(?i)<a\b[^>]*>(.*?)</a>')
MD_IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(([^)\s]+(?:\s+"[^"]*")?)\)')
MD_REF_IMAGE_RE = re.compile(r'!\[([^\]]*)\]\[[^\]]*\]')
HTML_IMG_RE = re.compile(r'(?i)<img\b[^>]*>')
HTML_ALT_RE = re.compile(r'(?i)\balt\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')

BAD_PLACEHOLDER_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'\b(?:YOUR|MY)_[A-Z0-9_]+\b'), 'Remove YOUR_/MY_ prefix (for example, use PROJECT_ID instead of YOUR_PROJECT_ID).'),
    (re.compile(r'(?i)<(?:your|my)[-_][a-z0-9_-]+>'), 'Remove your-/my- prefix and use UPPER_SNAKE_CASE placeholders.'),
    (re.compile(r'<var>([a-z][a-z0-9_-]*)</var>'), 'Use UPPER_SNAKE_CASE inside <var> placeholder tags.'),
    (re.compile(r'(?i)\b(?:foo|baz|qux|foobar)\b'), 'Replace metasyntactic placeholder (foo/baz/qux) with a meaningful domain name.'),
)
FOO_BAR_PAIR_RE = re.compile(r'(?i)\bfoo\b.*\bbar\b|\bbar\b.*\bfoo\b|(?:/|\b)bar\.(?:txt|json|yaml|yml|py|js|ts|go|md)\b')

UI_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r'(?i)\bclick\s+on\b'), 'click on', 'Use "click" (desktop) or "select" (device-agnostic) without "on".'),
    (re.compile(r'(?i)\buncheck\b'), 'uncheck', 'Use "clear" for checkboxes instead of "uncheck".'),
    (re.compile(r'(?i)\bcheck\s+the\b[^.\n]{0,40}\bcheckbox\b'), 'check the ... checkbox', 'Use "select" for checkboxes instead of "check".'),
    (re.compile(r'(?i)\bpress\s+the\b[^.\n]{0,40}\bbutton\b'), 'press the ... button', 'Use "click" for buttons; reserve "press" for keyboard keys.'),
    (re.compile(r'(?i)\bhit\s+(?:the\s+)?(?:enter|return|tab|esc|escape|key|button)\b'), 'hit the ...', 'Use "press" for keyboard keys or "click" for buttons.'),
    (re.compile(r'(?i)\btype\s+in\b'), 'type in', 'Use "enter" or "type" without "in".'),
    (
        re.compile(r'(?i)\b(?:click|select|press|open|choose)\s+(?:the\s+)?"([^"\n]{1,40})"'),
        'quoted UI label',
        'Format UI element labels in bold (**Label** or <b>Label</b>), not quotation marks.',
    ),
)

EMAIL_RE = re.compile(
    r'(?<![A-Za-z0-9._%+-/])([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b(?![:/][A-Za-z0-9_./~-])'
)
RFC2606_DOMAINS: frozenset[str] = frozenset({
    'example.com',
    'example.org',
    'example.net',
})
RFC2606_TLDS: tuple[str, ...] = ('.example', '.test', '.invalid')

PUBLIC_LEAK_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'(?i)https?://[a-z0-9.-]+\.(?:internal|corp|local)(?:/[^\s]*)?'), 'Remove internal .internal/.corp/.local URL before publishing.'),
    (re.compile(r'(?i)\b[a-z0-9-]+\.(?:internal|corp|local)\b'), 'Remove internal hostname before publishing.'),
    (re.compile(r'(?<![A-Za-z0-9_])(?:INTERNAL|BUG|TICKET)-\d{5,}\b'), 'Remove internal tracker identifier before publishing.'),
    (re.compile(r'(?<![A-Za-z0-9_])(?:CR|CL|REV)-\d{6,}\b'), 'Remove internal change/review identifier before publishing.'),
    (re.compile(r'(?i)\{%\s*if\b[^%]*\b(?:internal|employee|staff)[-_]?only\b'), 'Strip internal conditional template block before publishing.'),
    (re.compile(r'(?i)class\s*=\s*["\'][^"\']*\b(?:internal-only|confidential)\b[^"\']*["\']'), 'Strip internal-only or confidential section markup before publishing.'),
    (re.compile(r'<!--\s*(?:INTERNAL|CONFIDENTIAL)\b'), 'Strip internal editorial comment before publishing.'),
    (re.compile(r'AIza[0-9A-Za-z_-]{35}'), 'Remove API key secret immediately.'),
    (re.compile(r'gh[pousr]_[0-9A-Za-z]{36}'), 'Remove GitHub personal access token immediately.'),
    (re.compile(r'ya29\.[0-9A-Za-z_-]{20,}'), 'Remove OAuth bearer token immediately.'),
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'), 'Remove private key material immediately.'),
)

CURLY_QUOTE_RE = re.compile(r'[\u2018\u2019\u201C\u201D]')
ATX_HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*#*$')
TRAILING_OPTIONAL_RE = re.compile(r'(?i)\(optional\)\s*$')

ALLOWED_GERUND_HEADINGS: frozenset[str] = frozenset({
    'auditing',
    'authoring',
    'benchmarking',
    'billing',
    'bring',
    'caching',
    'ceiling',
    'debugging',
    'decoding',
    'during',
    'editing',
    'encoding',
    'evening',
    'everything',
    'existing',
    'feeling',
    'formatting',
    'heading',
    'headings',
    'hosting',
    'incoming',
    'indexing',
    'licensing',
    'logging',
    'meaning',
    'missing',
    'monitoring',
    'morning',
    'naming',
    'networking',
    'nothing',
    'onboarding',
    'outgoing',
    'packaging',
    'paging',
    'pending',
    'polling',
    'pricing',
    'profiling',
    'publishing',
    'queuing',
    'routing',
    'scaling',
    'setting',
    'settings',
    'sharding',
    'sibling',
    'sizing',
    'something',
    'spring',
    'staging',
    'streaming',
    'string',
    'strings',
    'styling',
    'testing',
    'thing',
    'things',
    'throttling',
    'timing',
    'tooling',
    'tracing',
    'troubleshooting',
    'typing',
    'versioning',
    'warning',
    'warnings',
    'writing',
})

PROPER_NOUN_ALLOWLIST: frozenset[str] = frozenset({
    'Android', 'Apache', 'Apple', 'Ascii', 'Aws', 'Azure', 'Bash', 'Before',
    'After', 'Boolean', 'Chrome', 'Claude', 'Cloud', 'Codex', 'Cursor',
    'Debian', 'Docker', 'English', 'Firefox', 'Gemini', 'Git', 'GitHub',
    'GitLab', 'Google', 'GraphQL', 'Homebrew', 'Java', 'JavaScript', 'Jinja',
    'Kubernetes', 'Latin', 'Linux', 'MacOS', 'Markdown', 'Material', 'Mermaid',
    'Microsoft', 'MongoDB', 'MySQL', 'Node', 'OAuth', 'OpenAI', 'OpenAPI',
    'OpenTelemetry', 'Optional', 'Oracle', 'Oxford', 'Postgres', 'PostgreSQL',
    'Python', 'React', 'Redis', 'Rust', 'Safari', 'Scala', 'Swagger', 'Swift',
    'Terraform', 'TypeScript', 'Ubuntu', 'Unicode', 'Unix', 'Visual', 'WebAssembly',
    'WebSocket', 'Windows', 'Xcode',
})

EXCLAMATION_RE = re.compile(r'(?<![<!])!(?!=)')
HTML_DOCTYPE_RE = re.compile(r'(?i)<!DOCTYPE\b[^>]*>')
AND_OR_RE = re.compile(r'(?i)\band/or\b')
ELLIPSIS_RE = re.compile(r'(?:\.{3}|…)')
DOUBLE_SPACE_RE = re.compile(r'(?<!\.)\.  [A-Z]')
NUMERIC_DATE_RE = re.compile(
    r'(?<![0-9/])\b(?:(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])|'
    r'(?:1[3-9]|2\d|3[01])/(?:0?[1-9]|1[0-2]))/(?:\d{2}|\d{4})\b(?![0-9/])'
)
COLOR_DIRECTION_CUE_RE = re.compile(
    r'(?i)\b(?:(?:green|red|blue|yellow|orange)\s+(?:icon|button|dot|badge)\s+on\s+the\s+(?:left|right)|'
    r'(?:click|select|check)\s+the\s+(?:green|red|blue|yellow|orange)\s+(?:icon|button|dot|badge))\b'
)

HTML_U_TAG_RE = re.compile(r'(?i)</?u\b[^>]*>')
MD_DUNDER_BOLD_RE = re.compile(r'(?<![A-Za-z0-9_])__([^_\n]{2,}?)__(?![A-Za-z0-9_])')
PYTHON_DUNDERS: frozenset[str] = frozenset({
    'init', 'main', 'name', 'file', 'doc', 'pycache', 'all', 'version',
    'repr', 'str', 'eq', 'lt', 'le', 'gt', 'ge', 'hash', 'len', 'iter',
    'next', 'enter', 'exit', 'call', 'slots', 'dict', 'class', 'bases',
})
UI_STRONG_RE = re.compile(r'(?i)\b(?:click|select|press|open|choose)\s+(?:the\s+)?<strong>[^<]{1,40}</strong>')
DOUBLE_BR_RE = re.compile(r'(?i)<br\s*/?>\s*<br\s*/?>')

FENCE_RE = re.compile(r'^(\s*)(`{3,}|~{3,})(.*)$')
CODE_ELLIPSIS_LINE_RE = re.compile(r'^\s*(?://\s*|#\s*|/\*\s*)?\.{3}\s*(?:\*/)?\s*$')
SHELL_LANGS: frozenset[str] = frozenset({'bash', 'sh', 'shell', 'zsh', 'console'})
CLI_BNF_BRACKET_RE = re.compile(r'(?<!\[)\[(?!\[)(?:--[a-zA-Z0-9_-]+[^\]\n]*|[^\]\n]*\|[^\]\n]*)\](?!\])')
SHELL_PROMPT_LINE_RE = re.compile(r'^\s*\$\s+\S')

VERBIFIED_SSH_RE = re.compile(r'(?i)\bssh\s+into\b')

BULLET_ITEM_RE = re.compile(r'^(\s*)[-*+]\s+\S')
ORDERED_ITEM_RE = re.compile(r'^(\s*)\d+[.)]\s+\S')
PROCEDURAL_LEADIN_RE = re.compile(
    r'(?i)(?:do\s+the\s+following|follow\s+these\s+steps|run\s+the\s+following|'
    r'complete\s+the\s+following|use\s+the\s+following\s+step|single-step|to\s+\w+.*:)\s*$'
)
FRAGMENT_PROC_LEADIN_RE = re.compile(r'^To\s+[A-Za-z0-9\s\-`_*]{2,45}:\s*$')
COMPLETE_PROC_CLAUSE_RE = re.compile(
    r'(?i)(?:follow\s+these\s+steps|do\s+the\s+following|complete\s+these\s+steps|'
    r'run\s+the\s+following|use\s+the\s+following|complete\s+the\s+following)'
)

# DOC19: Steady-state future tense, imperative Please, quoted booleans, un-italicized Default:
STEADY_STATE_WILL_RE = re.compile(
    r'(?i)\bwill\s+(?:return|send|allow|deduct|throttle|generate|output|display|fail|throw|raise)\b'
)
GENUINE_FUTURE_CTX_RE = re.compile(
    r'(?i)\b(?:next\s+time|nightly|scheduled|later|deprecated|after\s+the\s+\w+\s+runs)\b'
)
IMPERATIVE_PLEASE_RE = re.compile(
    r'(?:^|[.!?]\s+)Please\s+(?:use|run|click|select|enter|see|refer|note|ensure|make|install|configure|update|delete|check)\b'
)
QUOTED_BOOL_API_RE = re.compile(
    r'(?i)\b(?:if|returns?|whether)\b[^.\n]{0,30}(?:"(?:true|false)"|`(?:true|false)`)'
)
UNITALIC_DEFAULT_RE = re.compile(r'(?<![*_<>])\bDefault:\s+\S')

DIRECTIVE_RE = re.compile(
    r'<!--\s*doc-style:\s*(disable-line|disable-next-line|disable-file|disable|enable)\b([^>]*)-->',
    re.IGNORECASE,
)

HTML_CODE_INLINE_RE = re.compile(r'(?i)<code\b[^>]*>.*?</code>')
MD_LINK_TARGET_RE = re.compile(r'(\[[^\]]+\])\(([^)\n]+)\)')
RAW_URL_RE = re.compile(r'https?://[^\s<>)\]]+')
HTML_COMMENT_RE = re.compile(r'<!--.*?-->')
SENTENCE_SPLIT_RE = re.compile(r'[.!?]+(?:\s+|$)')
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*")


def _iter_inline_code_spans(line: str) -> list[tuple[int, int, str]]:
    """Finds CommonMark inline code spans (supporting multi-backtick delimiters) in O(n) time."""
    spans: list[tuple[int, int, str]] = []
    n = len(line)
    i = 0
    while i < n:
        if line[i] != '`':
            i += 1
            continue
        start = i
        while i < n and line[i] == '`':
            i += 1
        tick_len = i - start
        content_start = i
        j = i
        matched = False
        while j < n:
            if line[j] != '`':
                j += 1
                continue
            close_start = j
            while j < n and line[j] == '`':
                j += 1
            if (j - close_start) == tick_len:
                content = line[content_start:close_start]
                if len(content) >= 2 and content.startswith(' ') and content.endswith(' ') and content.strip():
                    content = content[1:-1]
                spans.append((start, j, content))
                i = j
                matched = True
                break
        if not matched:
            # Unmatched opening backticks are literal characters; keep scanning past them.
            continue
    return spans


def _replace_inline_code(line: str, repl: str) -> str:
    """Replaces all CommonMark inline code spans in `line` with `repl`."""
    spans = _iter_inline_code_spans(line)
    if not spans:
        return line
    out: list[str] = []
    pos = 0
    for start, end, _ in spans:
        out.append(line[pos:start])
        out.append(repl)
        pos = end
    out.append(line[pos:])
    return ''.join(out)


def _mask_prose(line: str) -> str:
    """Masks inline code spans, URLs, and HTML comments before prose rules run."""
    masked = HTML_COMMENT_RE.sub('', line)
    masked = _replace_inline_code(masked, 'CODETOKEN')
    masked = HTML_CODE_INLINE_RE.sub('CODETOKEN', masked)
    masked = MD_LINK_TARGET_RE.sub(r'\1(URL)', masked)
    masked = RAW_URL_RE.sub('URL', masked)
    return masked


def _strip_markdown_for_words(text: str) -> str:
    """Strips link targets and inline markup so word counts reflect visible prose."""
    cleaned = HTML_COMMENT_RE.sub(' ', text)
    cleaned = MD_LINK_TARGET_RE.sub(r'\1', cleaned)
    cleaned = RAW_URL_RE.sub('URL', cleaned)
    cleaned = re.sub(r'<[^>]+>', ' ', cleaned)
    cleaned = re.sub(r'[*_`~[\]]', '', cleaned)
    return cleaned


def _count_sentences(text: str) -> int:
    """Counts non-trivial sentences in a prose block or table cell."""
    cleaned = _strip_markdown_for_words(text).strip()
    if not cleaned:
        return 0
    cleaned = re.sub(r'\b\d+\.\d+(?:\.\d+)*\b', 'NUM', cleaned)
    cleaned = re.sub(r'(?i)\b(?:e\.g|i\.e|vs|etc|dr|mr|ms|u\.s)\.', 'ABBR', cleaned)
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(cleaned) if WORD_RE.search(p)]
    return len(parts)


def _extract_sentences(text: str) -> list[str]:
    """Splits a prose paragraph into sentences for per-sentence word checks."""
    cleaned = _strip_markdown_for_words(text).strip()
    if not cleaned:
        return []
    cleaned = re.sub(r'\b\d+\.\d+(?:\.\d+)*\b', 'NUM', cleaned)
    cleaned = re.sub(r'(?i)\b(?:e\.g|i\.e|vs|etc|dr|mr|ms|u\.s)\.', 'ABBR', cleaned)
    return [p.strip() for p in SENTENCE_SPLIT_RE.split(cleaned) if WORD_RE.search(p)]


def _parse_directive_rules(raw: str) -> set[str]:
    """Parses optional comma/space-separated rule codes from an inline directive."""
    tokens = re.findall(r'\bDOC\d{2}\b', raw.upper())
    return set(tokens)


def _is_suppressed(
    rule: str,
    disabled_all: bool,
    disabled_rules: set[str],
    next_line_all: bool,
    next_line_rules: set[str],
    file_disabled_rules: set[str],
    ignored_rules: set[str],
) -> bool:
    """Returns True if a finding for `rule` is suppressed on the current line."""
    if rule in ignored_rules or rule in file_disabled_rules:
        return True
    if disabled_all or rule in disabled_rules:
        return True
    if next_line_all or rule in next_line_rules:
        return True
    return False


def _is_title_case_heading(heading_text: str) -> bool:
    """Detects Title Case headings while allowing acronyms and proper nouns."""
    text = _replace_inline_code(heading_text, '')
    text = re.sub(r'^Optional:\s*', '', text)
    raw_words = re.findall(r"[A-Za-z][A-Za-z0-9'-]*", text)
    if len(raw_words) < 3:
        return False
    candidates = 0
    title_hits = 0
    for word in raw_words[1:]:
        if word.isupper() or any(ch.isupper() for ch in word[1:]):
            continue
        if word in PROPER_NOUN_ALLOWLIST:
            continue
        low = word.lower()
        if low in {'a', 'an', 'the', 'and', 'or', 'for', 'of', 'in', 'on', 'to', 'by', 'at', 'as', 'is', 'vs'}:
            continue
        candidates += 1
        if word[0].isupper() and word[1:].islower():
            title_hits += 1
    if candidates >= 2 and title_hits >= 2 and (title_hits / candidates) >= 0.6:
        return True
    return False


def _is_disposable_code_token(token: str) -> bool:
    """Returns True if a removed inline code token was itself a bad placeholder or leak."""
    if not token or len(token) < 2:
        return True
    if re.search(r'(?i)(?:YOUR_|MY_|foo|bar|baz|qux|\.(?:internal|corp|local)|TICKET-\d|INTERNAL-\d)', token):
        return True
    if token.startswith(('http://', 'https://', '<!--', '{%', '<')):
        return True
    if token.lower() in {'true', 'false'}:
        return True
    return False


def _check_diff_code_token_parity(
    diff_info: DiffFileInfo,
    display_path: str,
    ignored_rules: set[str],
    file_disabled: set[str],
) -> list[Finding]:
    """DOC20: Checks whether literal backticked code tokens vanished during a targeted diff."""
    if 'DOC20' in ignored_rules or 'DOC20' in file_disabled:
        return []
    added_blob = '\n'.join(diff_info.added_lines)
    removed_tokens: list[str] = []
    seen: set[str] = set()
    for rline in diff_info.removed_lines:
        for _, _, content in _iter_inline_code_spans(rline):
            tok = content.strip()
            if tok in seen or _is_disposable_code_token(tok):
                continue
            seen.add(tok)
            removed_tokens.append(tok)

    findings: list[Finding] = []
    spec = RULE_SPECS['DOC20']
    for tok in removed_tokens:
        # Preserved if exact token text still appears in added lines (inline or fenced).
        if tok in added_blob:
            continue
        findings.append(
            Finding(
                rule='DOC20',
                wall=spec.wall,
                severity=spec.severity,
                file=display_path,
                line=diff_info.first_added_line,
                snippet=f'`{tok}`',
                message=f'Literal backticked code token `{tok}` disappeared during targeted edit.',
                instruction=(
                    f'Preserve literal code token `{tok}` unless the underlying symbol/API changed '
                    '(or pass --ignore-rule DOC20 if intentionally deleted).'
                ),
            )
        )
    return findings


def _check_file(
    path: pathlib.Path,
    display_path: str,
    *,
    public_repo: bool,
    block_domains: frozenset[str],
    ignored_rules: set[str],
    touched_lines: set[int] | None,
    diff_info: DiffFileInfo | None = None,
) -> list[Finding]:
    """Analyzes one documentation file and returns structured findings."""
    raw_text = path.read_text(encoding='utf-8', errors='replace')
    lines = raw_text.splitlines()
    findings: list[Finding] = []

    def emit(
        rule: str,
        lineno: int,
        snippet: str,
        message: str,
        instruction: str | None = None,
        severity_override: str | None = None,
        *,
        suppressed_all: bool = False,
        suppressed_rules: set[str] | None = None,
        next_all: bool = False,
        next_rules: set[str] | None = None,
        file_disabled: set[str] | None = None,
    ) -> None:
        if touched_lines is not None and lineno not in touched_lines:
            return
        if _is_suppressed(
            rule,
            suppressed_all,
            suppressed_rules or set(),
            next_all,
            next_rules or set(),
            file_disabled or set(),
            ignored_rules,
        ):
            return
        spec = RULE_SPECS[rule]
        findings.append(
            Finding(
                rule=rule,
                wall=spec.wall,
                severity=severity_override or spec.severity,
                file=display_path,
                line=lineno,
                snippet=snippet.strip()[:120],
                message=message,
                instruction=instruction or spec.default_instruction,
            )
        )

    # State tracking
    in_frontmatter = False
    in_fence = False
    fence_char = ''
    fence_len = 0
    fence_lang = ''
    fence_body_lines: list[tuple[int, str]] = []
    fence_suppressed_all = False
    fence_suppressed_rules: set[str] = set()
    in_html_pre = False
    in_html_comment = False

    disabled_all = False
    disabled_rules: set[str] = set()
    file_disabled_rules: set[str] = set()
    pending_next_all = False
    pending_next_rules: set[str] = set()

    h1_count = 0
    prev_heading_level = 0
    prev_nonblank_kind = 'start'
    prev_nonblank_line = ''
    prev_nonblank_lineno = 0
    prev_nonblank_heading_level = 0

    # Paragraph accumulator for DOC15
    para_lines: list[tuple[int, str]] = []
    para_suppressed_all = False
    para_suppressed_rules: set[str] = set()

    # List accumulator for DOC18
    list_active = False
    list_start_line = 0
    list_lines: list[int] = []
    list_base_indent = 0
    list_top_items = 0
    list_preceded_by_heading = False
    list_preceded_by_procedural = False
    list_preceded_by_fragment_leadin = False
    list_leadin_lineno = 0
    list_leadin_text = ''
    list_suppressed_all = False
    list_suppressed_rules: set[str] = set()
    list_first_snippet = ''

    # Table accumulator for DOC18 (single-row table check)
    table_active = False
    table_start_line = 0
    table_lines: list[int] = []
    table_header_line = ''
    table_data_rows = 0
    table_has_separator = False
    table_suppressed_all = False
    table_suppressed_rules: set[str] = set()

    def _block_emit_line(block_lines: Sequence[int], default_line: int) -> int:
        if touched_lines is None:
            return default_line
        for ln in block_lines:
            if ln in touched_lines:
                return ln
        return default_line

    def flush_paragraph() -> None:
        nonlocal para_lines, para_suppressed_all, para_suppressed_rules
        if not para_lines:
            return
        block_lns = [ln for ln, _ in para_lines]
        emit_ln = _block_emit_line(block_lns, para_lines[0][0])
        joined = ' '.join(txt.strip() for _, txt in para_lines)
        sentences = _extract_sentences(joined)
        if len(sentences) > 7:
            emit(
                'DOC15',
                emit_ln,
                para_lines[0][1],
                f'Paragraph contains {len(sentences)} sentences (recommended max 7).',
                'Break this wall of text into 3-5 sentence paragraphs or a structured list.',
                suppressed_all=para_suppressed_all,
                suppressed_rules=para_suppressed_rules,
                file_disabled=file_disabled_rules,
            )
        for sent in sentences:
            words = WORD_RE.findall(sent)
            if len(words) > 45:
                emit(
                    'DOC15',
                    emit_ln,
                    sent[:120],
                    f'Sentence contains {len(words)} words (recommended max 45).',
                    'Split this sentence so each sentence focuses on one idea.',
                    suppressed_all=para_suppressed_all,
                    suppressed_rules=para_suppressed_rules,
                    file_disabled=file_disabled_rules,
                )
        para_lines = []
        para_suppressed_all = False
        para_suppressed_rules = set()

    def flush_list() -> None:
        nonlocal list_active, list_top_items, list_lines
        if not list_active:
            return
        if list_preceded_by_heading:
            emit(
                'DOC18',
                list_start_line,
                list_first_snippet,
                'List starts immediately after a heading without introductory text.',
                'Add a brief introductory sentence between the heading and the list.',
                suppressed_all=list_suppressed_all,
                suppressed_rules=list_suppressed_rules,
                file_disabled=file_disabled_rules,
            )
        if list_preceded_by_fragment_leadin:
            leadin_emit_ln = _block_emit_line([list_leadin_lineno, list_start_line], list_leadin_lineno)
            emit(
                'DOC18',
                leadin_emit_ln,
                list_leadin_text,
                f'Procedure or list opens with incomplete sentence fragment "{list_leadin_text.strip()}".',
                'Use a complete lead-in sentence (for example, "To configure alerts, follow these steps:").',
                suppressed_all=list_suppressed_all,
                suppressed_rules=list_suppressed_rules,
                file_disabled=file_disabled_rules,
            )
        if list_top_items == 1 and not list_preceded_by_procedural:
            list_emit_ln = _block_emit_line(list_lines, list_start_line)
            emit(
                'DOC18',
                list_emit_ln,
                list_first_snippet,
                'Single-item list detected outside a single-step procedure.',
                'Convert a single non-procedural item into regular prose or add missing items.',
                suppressed_all=list_suppressed_all,
                suppressed_rules=list_suppressed_rules,
                file_disabled=file_disabled_rules,
            )
        list_active = False
        list_top_items = 0
        list_lines = []

    def flush_table() -> None:
        nonlocal table_active, table_data_rows, table_has_separator, table_lines
        if not table_active:
            return
        if table_has_separator and table_data_rows == 1:
            table_emit_ln = _block_emit_line(table_lines, table_start_line)
            emit(
                'DOC18',
                table_emit_ln,
                table_header_line,
                'Single-row Markdown table detected.',
                'Convert a single-row table into concise prose or a description list unless matching a uniform schema.',
                suppressed_all=table_suppressed_all,
                suppressed_rules=table_suppressed_rules,
                file_disabled=file_disabled_rules,
            )
        table_active = False
        table_data_rows = 0
        table_has_separator = False
        table_lines = []

    for idx, line in enumerate(lines, start=1):
        cur_next_all = pending_next_all
        cur_next_rules = set(pending_next_rules)
        pending_next_all = False
        pending_next_rules = set()

        stripped = line.strip()

        if idx == 1 and stripped == '---':
            in_frontmatter = True
            continue
        if in_frontmatter:
            if stripped in ('---', '...'):
                in_frontmatter = False
            continue

        if not in_fence and not in_html_pre:
            if in_html_comment:
                if public_repo:
                    _check_public_leaks(
                        line,
                        idx,
                        emit,
                        block_domains=block_domains,
                        suppressed_all=disabled_all,
                        suppressed_rules=disabled_rules,
                        next_all=cur_next_all,
                        next_rules=cur_next_rules,
                        file_disabled=file_disabled_rules,
                    )
                if '-->' in line:
                    in_html_comment = False
                continue

            line_no_code = _replace_inline_code(line, '')
            dir_match = DIRECTIVE_RE.search(line_no_code)
            if dir_match:
                action = dir_match.group(1).lower()
                rules = _parse_directive_rules(dir_match.group(2))
                if action == 'disable':
                    if rules:
                        disabled_rules.update(rules)
                    else:
                        disabled_all = True
                elif action == 'enable':
                    if rules:
                        disabled_rules.difference_update(rules)
                    else:
                        disabled_all = False
                        disabled_rules.clear()
                elif action == 'disable-line':
                    if rules:
                        cur_next_rules.update(rules)
                    else:
                        cur_next_all = True
                elif action == 'disable-next-line':
                    if rules:
                        pending_next_rules.update(rules)
                    else:
                        pending_next_all = True
                elif action == 'disable-file':
                    if rules:
                        file_disabled_rules.update(rules)
                    else:
                        file_disabled_rules.update(RULE_SPECS.keys())
                if re.fullmatch(r'\s*<!--.*-->\s*', line):
                    continue
            elif re.fullmatch(r'\s*<!--.*-->\s*', line):
                if public_repo:
                    _check_public_leaks(
                        line,
                        idx,
                        emit,
                        block_domains=block_domains,
                        suppressed_all=disabled_all,
                        suppressed_rules=disabled_rules,
                        next_all=cur_next_all,
                        next_rules=cur_next_rules,
                        file_disabled=file_disabled_rules,
                    )
                continue
            elif '<!--' in line_no_code:
                open_pos = line_no_code.find('<!--')
                if '-->' not in line_no_code[open_pos + 4:]:
                    if public_repo:
                        _check_public_leaks(
                            line,
                            idx,
                            emit,
                            block_domains=block_domains,
                            suppressed_all=disabled_all,
                            suppressed_rules=disabled_rules,
                            next_all=cur_next_all,
                            next_rules=cur_next_rules,
                            file_disabled=file_disabled_rules,
                        )
                    in_html_comment = True
                    continue

        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(2)
            rest = fence_match.group(3).strip()
            if not in_fence:
                flush_paragraph()
                flush_table()
                if not fence_match.group(1):
                    flush_list()
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                fence_lang = rest.split()[0].lower() if rest else ''
                fence_body_lines = []
                fence_suppressed_all = disabled_all or cur_next_all
                fence_suppressed_rules = set(disabled_rules) | cur_next_rules
                if not fence_lang:
                    emit(
                        'DOC17',
                        idx,
                        line,
                        'Fenced code block is missing a language tag.',
                        'Add a language identifier after the opening fence (for example, ```bash or ```python).',
                        suppressed_all=disabled_all,
                        suppressed_rules=disabled_rules,
                        next_all=cur_next_all,
                        next_rules=cur_next_rules,
                        file_disabled=file_disabled_rules,
                    )
                prev_nonblank_kind = 'fence'
                prev_nonblank_line = line
                prev_nonblank_lineno = idx
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not rest:
                # Check if shell fence is command-only with leading `$ ` prompts (breaks click-to-copy).
                if fence_lang in SHELL_LANGS or not fence_lang:
                    cmd_lines: list[tuple[int, str]] = []
                    prev_continued = False
                    for ln_no, ln_txt in fence_body_lines:
                        s_txt = ln_txt.strip()
                        if not s_txt or s_txt.startswith('#'):
                            if not s_txt:
                                prev_continued = False
                            continue
                        if not prev_continued:
                            cmd_lines.append((ln_no, ln_txt))
                        prev_continued = ln_txt.rstrip().endswith('\\')
                    if cmd_lines and all(SHELL_PROMPT_LINE_RE.match(t) for _, t in cmd_lines):
                        first_ln, first_txt = cmd_lines[0]
                        emit(
                            'DOC17',
                            first_ln,
                            first_txt,
                            'Leading "$" shell prompt in command-only code block breaks click-to-copy.',
                            'Omit leading "$" prompts unless the block mixes command input with terminal output.',
                            suppressed_all=fence_suppressed_all,
                            suppressed_rules=fence_suppressed_rules,
                            file_disabled=file_disabled_rules,
                        )
                in_fence = False
                fence_char = ''
                fence_len = 0
                fence_lang = ''
                fence_body_lines = []
                prev_nonblank_kind = 'fence'
                prev_nonblank_line = line
                prev_nonblank_lineno = idx
                continue

        if in_fence:
            fence_body_lines.append((idx, line))
            if CODE_ELLIPSIS_LINE_RE.match(line):
                emit(
                    'DOC17',
                    idx,
                    line,
                    'Ellipsis omission ("...") inside code block breaks copy-paste execution.',
                    'Provide a minimal runnable sample or explain omitted setup in prose.',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            if (fence_lang in SHELL_LANGS or not fence_lang) and CLI_BNF_BRACKET_RE.search(line):
                emit(
                    'DOC17',
                    idx,
                    line,
                    'Square-bracketed BNF flag syntax breaks click-to-copy CLI commands.',
                    'Show a runnable command with concrete placeholders and document optional flags in prose.',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            _check_universal_line_rules(
                line,
                idx,
                emit,
                public_repo=public_repo,
                block_domains=block_domains,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
            )
            continue

        if not in_html_pre and re.search(r'(?i)<(?:pre|script|style)\b', line):
            flush_paragraph()
            flush_list()
            flush_table()
            if not re.search(r'(?i)</(?:pre|script|style)>', line):
                in_html_pre = True
            _check_universal_line_rules(
                line,
                idx,
                emit,
                public_repo=public_repo,
                block_domains=block_domains,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
            )
            continue
        if in_html_pre:
            _check_universal_line_rules(
                line,
                idx,
                emit,
                public_repo=public_repo,
                block_domains=block_domains,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
            )
            if re.search(r'(?i)</(?:pre|script|style)>', line):
                in_html_pre = False
            continue

        if not stripped:
            flush_paragraph()
            flush_table()
            continue

        _check_universal_line_rules(
            line,
            idx,
            emit,
            public_repo=public_repo,
            block_domains=block_domains,
            suppressed_all=disabled_all,
            suppressed_rules=disabled_rules,
            next_all=cur_next_all,
            next_rules=cur_next_rules,
            file_disabled=file_disabled_rules,
        )

        if re.fullmatch(r'[-*_]{3,}', stripped):
            flush_paragraph()
            flush_list()
            flush_table()
            prev_nonblank_kind = 'other'
            prev_nonblank_line = line
            prev_nonblank_lineno = idx
            continue

        heading_match = ATX_HEADING_RE.match(line)
        if heading_match:
            flush_paragraph()
            flush_list()
            flush_table()
            level = len(heading_match.group(1))
            h_text = heading_match.group(2).strip()
            if level == 1:
                h1_count += 1
                if h1_count > 1:
                    emit(
                        'DOC13',
                        idx,
                        line,
                        'Multiple H1 headings found in one document.',
                        'Use exactly one H1 (#) title per document and H2 (##) for top-level sections.',
                        severity_override='ERROR',
                        suppressed_all=disabled_all,
                        suppressed_rules=disabled_rules,
                        next_all=cur_next_all,
                        next_rules=cur_next_rules,
                        file_disabled=file_disabled_rules,
                    )
            if prev_heading_level > 0 and level > prev_heading_level + 1:
                emit(
                    'DOC13',
                    idx,
                    line,
                    f'Skipped heading level: H{prev_heading_level} directly to H{level}.',
                    f'Use H{prev_heading_level + 1} so heading hierarchy stays sequential.',
                    severity_override='ERROR',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            if h_text.endswith(('.', ':')):
                emit(
                    'DOC13',
                    idx,
                    line,
                    'Heading ends with trailing period or colon.',
                    'Remove trailing punctuation from headings.',
                    severity_override='ERROR',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            if TRAILING_OPTIONAL_RE.search(h_text):
                emit(
                    'DOC13',
                    idx,
                    line,
                    'Heading uses trailing "(optional)" suffix.',
                    'Prefix optional headings with "Optional:" (for example, "## Optional: Create a policy").',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            h_no_code = _replace_inline_code(h_text, '')
            if '&' in h_no_code and not re.search(r'\b(?:Q&A|R&D|AT&T)\b', h_no_code):
                emit(
                    'DOC13',
                    idx,
                    line,
                    'Ampersand (&) used in heading.',
                    'Spell out "and" instead of "&" in headings.',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            if prev_nonblank_kind == 'heading' and prev_nonblank_heading_level < level:
                emit(
                    'DOC13',
                    idx,
                    line,
                    'Stacked headings with no introductory text between them.',
                    'Add a brief framing sentence after the parent heading before starting this subsection.',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            first_word_match = re.match(r'^(?:Optional:\s*)?([A-Za-z]+)', h_no_code.strip())
            if first_word_match:
                fw = first_word_match.group(1)
                fw_low = fw.lower()
                if len(fw_low) >= 5 and fw_low.endswith('ing') and fw_low not in ALLOWED_GERUND_HEADINGS:
                    emit(
                        'DOC13',
                        idx,
                        line,
                        f'Heading opens with -ing verb form ("{fw}").',
                        'Start task headings with a bare infinitive verb or conceptual headings with a non--ing noun phrase.',
                        suppressed_all=disabled_all,
                        suppressed_rules=disabled_rules,
                        next_all=cur_next_all,
                        next_rules=cur_next_rules,
                        file_disabled=file_disabled_rules,
                    )
            if _is_title_case_heading(h_text):
                emit(
                    'DOC13',
                    idx,
                    line,
                    'Heading appears to use Title Case instead of sentence case.',
                    'Use sentence case (capitalize only the first word, proper nouns, and acronyms).',
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            _check_prose_line_rules(
                h_text,
                idx,
                emit,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
                in_heading=True,
            )
            prev_heading_level = level
            prev_nonblank_heading_level = level
            prev_nonblank_kind = 'heading'
            prev_nonblank_line = line
            prev_nonblank_lineno = idx
            continue

        is_table_row = stripped.startswith('|') and stripped.endswith('|') and stripped.count('|') >= 2
        if is_table_row:
            flush_paragraph()
            flush_list()
            is_separator = bool(re.fullmatch(r'\|[\s:-]+(?:\|[\s:-]+)*\|', stripped))
            if not table_active:
                table_active = True
                table_start_line = idx
                table_lines = [idx]
                table_header_line = line
                table_data_rows = 0
                table_has_separator = False
                table_suppressed_all = disabled_all or cur_next_all
                table_suppressed_rules = set(disabled_rules) | cur_next_rules
            else:
                table_lines.append(idx)
                if is_separator:
                    table_has_separator = True
                elif table_has_separator:
                    table_data_rows += 1

            if not is_separator:
                cells = [c.strip() for c in stripped.strip('|').split('|')]
                for cell in cells:
                    cell_sents = _count_sentences(cell)
                    cell_words = len(WORD_RE.findall(_strip_markdown_for_words(cell)))
                    if cell_sents > 2 or cell_words > 45:
                        emit(
                            'DOC15',
                            idx,
                            cell[:120],
                            f'Table cell is overly dense ({cell_sents} sentences, {cell_words} words).',
                            'Keep table cells to 1-2 short sentences or move lengthy prose outside the table.',
                            suppressed_all=disabled_all,
                            suppressed_rules=disabled_rules,
                            next_all=cur_next_all,
                            next_rules=cur_next_rules,
                            file_disabled=file_disabled_rules,
                        )
                        break
                _check_prose_line_rules(
                    line,
                    idx,
                    emit,
                    suppressed_all=disabled_all,
                    suppressed_rules=disabled_rules,
                    next_all=cur_next_all,
                    next_rules=cur_next_rules,
                    file_disabled=file_disabled_rules,
                )
            prev_nonblank_kind = 'table'
            prev_nonblank_line = line
            prev_nonblank_lineno = idx
            continue

        flush_table()

        b_match = BULLET_ITEM_RE.match(line)
        o_match = ORDERED_ITEM_RE.match(line)
        if b_match or o_match:
            flush_paragraph()
            indent = len((b_match or o_match).group(1))
            if not list_active:
                list_active = True
                list_start_line = idx
                list_lines = [idx]
                list_base_indent = indent
                list_top_items = 1
                list_preceded_by_heading = prev_nonblank_kind == 'heading'
                list_preceded_by_procedural = bool(PROCEDURAL_LEADIN_RE.search(prev_nonblank_line))
                lead_clean = prev_nonblank_line.strip()
                list_preceded_by_fragment_leadin = bool(
                    FRAGMENT_PROC_LEADIN_RE.match(lead_clean)
                    and not COMPLETE_PROC_CLAUSE_RE.search(lead_clean)
                )
                list_leadin_lineno = prev_nonblank_lineno
                list_leadin_text = prev_nonblank_line
                list_suppressed_all = disabled_all or cur_next_all
                list_suppressed_rules = set(disabled_rules) | cur_next_rules
                list_first_snippet = line
            else:
                list_lines.append(idx)
                if indent <= list_base_indent:
                    list_top_items += 1
            _check_prose_line_rules(
                line,
                idx,
                emit,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
            )
            prev_nonblank_kind = 'list'
            prev_nonblank_line = line
            prev_nonblank_lineno = idx
            continue

        if list_active and line.startswith('  '):
            list_lines.append(idx)
            _check_prose_line_rules(
                line,
                idx,
                emit,
                suppressed_all=disabled_all,
                suppressed_rules=disabled_rules,
                next_all=cur_next_all,
                next_rules=cur_next_rules,
                file_disabled=file_disabled_rules,
            )
            continue

        flush_list()

        _check_prose_line_rules(
            line,
            idx,
            emit,
            suppressed_all=disabled_all,
            suppressed_rules=disabled_rules,
            next_all=cur_next_all,
            next_rules=cur_next_rules,
            file_disabled=file_disabled_rules,
        )

        is_plain_prose = (
            not stripped.startswith(('>', '<', '![', '<!--'))
            and not re.match(r'^\[[^\]]+\]:\s+', stripped)
        )
        if is_plain_prose:
            if not para_lines:
                para_suppressed_all = disabled_all or cur_next_all
                para_suppressed_rules = set(disabled_rules) | cur_next_rules
            else:
                para_suppressed_all = para_suppressed_all or disabled_all
                para_suppressed_rules |= disabled_rules
            para_lines.append((idx, line))
            prev_nonblank_kind = 'prose'
        else:
            flush_paragraph()
            prev_nonblank_kind = 'other'
        prev_nonblank_line = line
        prev_nonblank_lineno = idx

    flush_paragraph()
    flush_list()
    flush_table()

    if diff_info is not None:
        findings.extend(
            _check_diff_code_token_parity(
                diff_info,
                display_path,
                ignored_rules,
                file_disabled_rules,
            )
        )
    return findings


def _check_public_leaks(
    line: str,
    lineno: int,
    emit,
    *,
    block_domains: frozenset[str],
    suppressed_all: bool,
    suppressed_rules: set[str],
    next_all: bool,
    next_rules: set[str],
    file_disabled: set[str],
) -> None:
    """Runs DOC11 public-repository internal host, tracker, macro, and secret checks."""
    kw = dict(
        suppressed_all=suppressed_all,
        suppressed_rules=suppressed_rules,
        next_all=next_all,
        next_rules=next_rules,
        file_disabled=file_disabled,
    )
    for pat, instr in PUBLIC_LEAK_PATTERNS:
        m = pat.search(line)
        if m:
            emit(
                'DOC11',
                lineno,
                line,
                f'Potential internal or secret leak matched "{m.group(0)[:40]}".',
                instr,
                **kw,
            )
            break
    if block_domains:
        low = line.lower()
        for dom in sorted(block_domains):
            if re.search(rf'(?<![a-z0-9-]){re.escape(dom)}(?![a-z0-9-])', low):
                emit(
                    'DOC11',
                    lineno,
                    line,
                    f'Blocked internal domain "{dom}" found in public-repo mode.',
                    'Remove or replace the blocked domain with an RFC 2606 example domain.',
                    **kw,
                )
                break


def _check_universal_line_rules(
    line: str,
    lineno: int,
    emit,
    *,
    public_repo: bool,
    block_domains: frozenset[str],
    suppressed_all: bool,
    suppressed_rules: set[str],
    next_all: bool,
    next_rules: set[str],
    file_disabled: set[str],
) -> None:
    """Runs rules valid across both prose and code blocks (DOC08, DOC10, DOC11, DOC12)."""
    kw = dict(
        suppressed_all=suppressed_all,
        suppressed_rules=suppressed_rules,
        next_all=next_all,
        next_rules=next_rules,
        file_disabled=file_disabled,
    )
    no_comments = HTML_COMMENT_RE.sub('', line)

    if CURLY_QUOTE_RE.search(no_comments):
        emit(
            'DOC12',
            lineno,
            line,
            'Curly/smart quotation mark or typographic apostrophe found.',
            'Replace curly quotes (\u2018 \u2019 \u201c \u201d) with straight ASCII quotes.',
            **kw,
        )

    no_urls = RAW_URL_RE.sub('', no_comments)
    for pat, instr in BAD_PLACEHOLDER_PATTERNS:
        m = pat.search(no_urls)
        if m:
            emit(
                'DOC08',
                lineno,
                line,
                f'Non-standard placeholder "{m.group(0)}" found.',
                instr,
                **kw,
            )
            break
    else:
        if FOO_BAR_PAIR_RE.search(no_urls):
            emit(
                'DOC08',
                lineno,
                line,
                'Metasyntactic placeholder ("foo"/"bar") found.',
                'Replace foo/bar with descriptive domain-relevant example names.',
                **kw,
            )

    for m in EMAIL_RE.finditer(no_urls):
        domain = m.group(2).lower()
        if domain in RFC2606_DOMAINS or domain.endswith(RFC2606_TLDS):
            continue
        emit(
            'DOC10',
            lineno,
            line,
            f'Example email "{m.group(0)}" uses non-RFC-2606 domain "{domain}".',
            'Use an IANA-reserved domain such as example.com, example.org, or example.net.',
            **kw,
        )
        break

    if public_repo:
        _check_public_leaks(
            line,
            lineno,
            emit,
            block_domains=block_domains,
            **kw,
        )


def _check_prose_line_rules(
    line: str,
    lineno: int,
    emit,
    *,
    suppressed_all: bool,
    suppressed_rules: set[str],
    next_all: bool,
    next_rules: set[str],
    file_disabled: set[str],
    in_heading: bool = False,
) -> None:
    """Runs prose, link, image, UI, punctuation, HTML, code-inflection, and API checks."""
    kw = dict(
        suppressed_all=suppressed_all,
        suppressed_rules=suppressed_rules,
        next_all=next_all,
        next_rules=next_rules,
        file_disabled=file_disabled,
    )
    masked = _mask_prose(line)

    # DOC01: Latin & informal abbreviations
    for pat, token, repl in LATIN_PATTERNS:
        if pat.search(masked):
            emit(
                'DOC01',
                lineno,
                line,
                f'Avoid Latin or informal abbreviation "{token}".',
                f'Replace "{token}" with "{repl}".',
                **kw,
            )
            break

    # DOC02: Non-inclusive, ableist, violent, gendered terms
    for pat, token, repl in INCLUSIVE_PATTERNS:
        m = pat.search(masked)
        if m:
            emit(
                'DOC02',
                lineno,
                line,
                f'Avoid non-inclusive or imprecise prose term "{m.group(0)}".',
                f'Replace "{m.group(0)}" with {repl}.',
                **kw,
            )
            break

    # DOC03: Subjective qualifiers
    for pat, token, instr in SUBJECTIVE_PATTERNS:
        if pat.search(masked):
            emit(
                'DOC03',
                lineno,
                line,
                f'Avoid subjective or condescending qualifier "{token}".',
                instr,
                **kw,
            )
            break

    # DOC04: Bloated phrases & weak openers
    opener_text = re.sub(r'^\s*(?:[-*+]|\d+[.)]|>)\s+', '', masked)
    for pat, token, instr in BLOAT_PATTERNS:
        if pat.search(masked):
            emit(
                'DOC04',
                lineno,
                line,
                f'Replace wordy phrase "{token}".',
                instr,
                **kw,
            )
            break
    if THERE_OPENER_RE.search(opener_text):
        emit(
            'DOC04',
            lineno,
            line,
            'Sentence opens with expletive "There is" / "There are".',
            'Rewrite so the concrete subject performs an active verb.',
            **kw,
        )
    if DANGLING_THIS_RE.search(opener_text):
        emit(
            'DOC04',
            lineno,
            line,
            'Sentence opens with dangling "This" or "That" without a noun.',
            'Add a concrete noun right after "This"/"That" (for example, "This flag enables...").',
            **kw,
        )

    # DOC05: Timelessness, let's drift, excessive claims
    for pat, token, instr in TIMELESS_AND_CLAIMS_PATTERNS:
        if pat.search(masked):
            emit(
                'DOC05',
                lineno,
                line,
                f'Avoid temporal anchor, "let\'s", or excessive claim ("{token}").',
                instr,
                **kw,
            )
            break

    # DOC06: Vague link text or raw URL as link text
    no_comments = HTML_COMMENT_RE.sub('', line)
    no_inline_code = _replace_inline_code(no_comments, ' ')
    for m in MD_LINK_RE.finditer(no_inline_code):
        label = re.sub(r'[*_`]+', '', m.group(1)).strip()
        norm = label.rstrip('.:!?').lower()
        if norm in VAGUE_LINK_LABELS:
            emit(
                'DOC06',
                lineno,
                line,
                f'Vague link text "{label}".',
                'Replace with descriptive link text naming the destination document or topic.',
                **kw,
            )
            break
        if label.lower().startswith(('http://', 'https://')):
            emit(
                'DOC06',
                lineno,
                line,
                f'Raw URL used as link text ("{label[:50]}").',
                'Replace the raw URL label with a descriptive phrase.',
                **kw,
            )
            break
    else:
        for m in HTML_LINK_RE.finditer(no_inline_code):
            label = re.sub(r'<[^>]+>', '', m.group(1)).strip()
            norm = label.rstrip('.:!?').lower()
            if norm in VAGUE_LINK_LABELS or label.lower().startswith(('http://', 'https://')):
                emit(
                    'DOC06',
                    lineno,
                    line,
                    f'Non-descriptive HTML link text "{label[:50]}".',
                    'Replace with descriptive link text naming the destination.',
                    **kw,
                )
                break

    # DOC07: Missing or generic image alt text
    md_img_hit = False
    for img_re in (MD_IMAGE_RE, MD_REF_IMAGE_RE):
        for m in img_re.finditer(no_inline_code):
            alt = m.group(1).strip()
            if not alt or alt.lower() in GENERIC_ALT_LABELS:
                emit(
                    'DOC07',
                    lineno,
                    line,
                    f'Image has missing or generic alt text ("{alt}").',
                    'Add concise alt text describing the image takeaway (or use <img alt=""> for decorative images).',
                    **kw,
                )
                md_img_hit = True
                break
        if md_img_hit:
            break
    if not md_img_hit:
        for m in HTML_IMG_RE.finditer(no_inline_code):
            tag = m.group(0)
            alt_m = HTML_ALT_RE.search(tag)
            if not alt_m:
                emit(
                    'DOC07',
                    lineno,
                    line,
                    'HTML <img> element is missing an alt attribute.',
                    'Add a descriptive alt="..." attribute (or alt="" if strictly decorative).',
                    **kw,
                )
                break
            alt_val = (alt_m.group(1) if alt_m.group(1) is not None else alt_m.group(2) or '').strip()
            if alt_val.lower() in GENERIC_ALT_LABELS:
                emit(
                    'DOC07',
                    lineno,
                    line,
                    f'HTML <img> has generic placeholder alt text ("{alt_val}").',
                    'Replace with concise alt text stating what the image shows.',
                    **kw,
                )
                break

    # DOC09: UI interaction verbs & quoted UI labels
    for pat, token, instr in UI_PATTERNS:
        if pat.search(masked):
            emit(
                'DOC09',
                lineno,
                line,
                f'Non-standard UI interaction phrasing ("{token}").',
                instr,
                **kw,
            )
            break

    # DOC14: Punctuation, numeric dates, and color/direction-only cues
    excl_text = MD_IMAGE_RE.sub(' ', masked)
    excl_text = MD_REF_IMAGE_RE.sub(' ', excl_text)
    excl_text = HTML_DOCTYPE_RE.sub(' ', excl_text)
    excl_text = HTML_COMMENT_RE.sub(' ', excl_text)
    if EXCLAMATION_RE.search(excl_text):
        emit(
            'DOC14',
            lineno,
            line,
            'Exclamation mark found in technical prose.',
            'Replace exclamation marks with periods to keep tone calm and objective.',
            **kw,
        )
    if AND_OR_RE.search(masked):
        emit(
            'DOC14',
            lineno,
            line,
            'Avoid "and/or" in technical documentation.',
            'Rewrite as "A, B, or both" (or pick either "and" or "or").',
            **kw,
        )
    if ELLIPSIS_RE.search(masked):
        emit(
            'DOC14',
            lineno,
            line,
            'Literal ellipsis ("...") found in prose.',
            'Spell out the complete thought or omit trailing ellipses.',
            **kw,
        )
    if DOUBLE_SPACE_RE.search(masked):
        emit(
            'DOC14',
            lineno,
            line,
            'Double space after a period detected.',
            'Use a single space after sentence-ending punctuation.',
            **kw,
        )
    date_m = NUMERIC_DATE_RE.search(masked)
    if date_m:
        emit(
            'DOC14',
            lineno,
            line,
            f'Ambiguous numeric date "{date_m.group(0)}" found.',
            'Use ISO 8601 (YYYY-MM-DD) or a spelled-out month name (for example, March 4, 2026).',
            **kw,
        )
    cue_m = COLOR_DIRECTION_CUE_RE.search(masked)
    if cue_m:
        emit(
            'DOC14',
            lineno,
            line,
            f'Color- or direction-only UI reference ("{cue_m.group(0)}") reduces accessibility.',
            'Name the UI element label or accessible role instead of relying on color or position.',
            **kw,
        )

    # DOC16: Semantic HTML & Markdown emphasis misuse
    if HTML_U_TAG_RE.search(no_inline_code):
        emit(
            'DOC16',
            lineno,
            line,
            'HTML <u> underline tag found (resembles a broken hyperlink).',
            'Remove <u>; use **bold** or *italics* where appropriate.',
            **kw,
        )
    if UI_STRONG_RE.search(no_inline_code):
        emit(
            'DOC16',
            lineno,
            line,
            'Semantic <strong> tag used for a UI element label.',
            'Use <b>Label</b> (HTML) or **Label** (Markdown) for visual UI bolding.',
            **kw,
        )
    if DOUBLE_BR_RE.search(no_inline_code):
        emit(
            'DOC16',
            lineno,
            line,
            'Repeated <br> tags used for vertical spacing.',
            'Use semantic <p> blocks or Markdown blank lines instead of <br><br>.',
            **kw,
        )
    for m in MD_DUNDER_BOLD_RE.finditer(no_inline_code):
        inner = m.group(1)
        if inner.lower() in PYTHON_DUNDERS:
            continue
        emit(
            'DOC16',
            lineno,
            line,
            f'Double-underscore bold ("__{inner}__") used in Markdown.',
            f'Replace "__{inner}__" with "**{inner}**" for readability in editors.',
            **kw,
        )
        break

    # DOC18: Inflected code tokens & verbified CLI commands
    inflected_hit: str | None = None
    for span_start, span_end, _ in _iter_inline_code_spans(no_comments):
        after = no_comments[span_end:]
        suffix_m = re.match(r"(?:'s|s|ed|ing)\b", after)
        if suffix_m:
            inflected_hit = no_comments[span_start:span_end] + suffix_m.group(0)
            break
    if inflected_hit:
        emit(
            'DOC18',
            lineno,
            line,
            f'Inflected code identifier "{inflected_hit}" found.',
            'Keep code tokens unchanged and add a noun (for example, "`Intent` objects" or "`POST` request").',
            **kw,
        )
    if VERBIFIED_SSH_RE.search(masked):
        emit(
            'DOC18',
            lineno,
            line,
            'Command/protocol "SSH" used as a verb ("ssh into").',
            'Write "connect to ... by using SSH" instead of "ssh into".',
            **kw,
        )

    # DOC19: Steady-state future tense, imperative Please, quoted booleans, un-italicized Default:
    will_m = STEADY_STATE_WILL_RE.search(masked)
    if will_m and not GENUINE_FUTURE_CTX_RE.search(masked):
        emit(
            'DOC19',
            lineno,
            line,
            f'Unnecessary future tense "{will_m.group(0)}" for steady-state behavior.',
            'Use present tense unless describing an event that genuinely occurs later.',
            **kw,
        )
    if IMPERATIVE_PLEASE_RE.search(opener_text):
        emit(
            'DOC19',
            lineno,
            line,
            'Avoid "Please" before routine imperative instructions.',
            'State the imperative instruction directly without "Please".',
            **kw,
        )
    if QUOTED_BOOL_API_RE.search(no_comments):
        emit(
            'DOC19',
            lineno,
            line,
            'Boolean literal "true"/"false" formatted with quotes or backticks in API prose.',
            'Write true and false in plain text inside API parameter and return descriptions.',
            **kw,
        )
    if not in_heading and UNITALIC_DEFAULT_RE.search(masked):
        emit(
            'DOC19',
            lineno,
            line,
            'Un-italicized "Default:" label in parameter description.',
            'Format parameter defaults as "*Default:* value" (Markdown) or "<i>Default:</i> value" (HTML).',
            **kw,
        )


def _git_root(cwd: pathlib.Path) -> pathlib.Path:
    """Resolves the top-level Git repository directory."""
    proc = subprocess.run(
        ['git', '-C', str(cwd), 'rev-parse', '--show-toplevel'],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or 'Not inside a Git repository.')
    return pathlib.Path(proc.stdout.strip()).resolve()


def _parse_unified_diff(diff_text: str) -> dict[str, DiffFileInfo]:
    """Extracts touched line numbers and removed/added lines per file from git diff -U0."""
    info_map: dict[str, DiffFileInfo] = {}
    current_file: str | None = None
    hunk_re = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')
    for line in diff_text.splitlines():
        if line.startswith('+++ '):
            raw_path = line[4:].strip()
            if raw_path == '/dev/null':
                current_file = None
                continue
            if raw_path.startswith('"') and raw_path.endswith('"') and len(raw_path) >= 2:
                raw_path = raw_path[1:-1]
            if raw_path.startswith('b/'):
                raw_path = raw_path[2:]
            current_file = raw_path
            info_map.setdefault(current_file, DiffFileInfo(set(), [], [], 1))
        elif current_file is not None:
            m = hunk_re.match(line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                info = info_map[current_file]
                if count > 0:
                    if not info.touched_lines:
                        info.first_added_line = start
                    info.touched_lines.update(range(start, start + count))
            elif line.startswith('-') and not line.startswith('--- '):
                info_map[current_file].removed_lines.append(line[1:])
            elif line.startswith('+') and not line.startswith('+++ '):
                info_map[current_file].added_lines.append(line[1:])
    return {k: v for k, v in info_map.items() if v.touched_lines}


def _collect_diff_targets(
    repo_root: pathlib.Path,
    *,
    staged: bool,
    base_ref: str | None,
) -> dict[pathlib.Path, DiffFileInfo | None]:
    """Collects changed documentation files and their diff metadata via Git."""
    base_git = [
        'git',
        '-C',
        str(repo_root),
        '-c',
        'core.quotepath=false',
        'diff',
        '--no-ext-diff',
        '--src-prefix=a/',
        '--dst-prefix=b/',
    ]
    if staged:
        cmd = [*base_git, '--cached', '-U0', '--diff-filter=ACMR']
    elif base_ref:
        cmd = [*base_git, f'{base_ref}...HEAD', '-U0', '--diff-filter=ACMR']
    else:
        has_head = subprocess.run(
            ['git', '-C', str(repo_root), 'rev-parse', '--verify', 'HEAD'],
            capture_output=True,
            check=False,
        ).returncode == 0
        if has_head:
            cmd = [*base_git, 'HEAD', '-U0', '--diff-filter=ACMR']
        else:
            cmd = [*base_git, '--cached', '-U0', '--diff-filter=ACMR']

    proc = subprocess.run(cmd, capture_output=True, text=True, errors='replace', check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or 'git diff failed.')

    rel_map = _parse_unified_diff(proc.stdout)
    targets: dict[pathlib.Path, DiffFileInfo | None] = {}
    for rel, info in rel_map.items():
        fp = (repo_root / rel).resolve()
        if fp.is_file() and fp.suffix.lower() in DOC_EXTENSIONS:
            targets[fp] = info

    if not staged and not base_ref:
        untracked = subprocess.run(
            ['git', '-C', str(repo_root), '-c', 'core.quotepath=false', 'ls-files', '--others', '--exclude-standard'],
            capture_output=True,
            text=True,
            errors='replace',
            check=False,
        )
        if untracked.returncode == 0:
            for rel in untracked.stdout.splitlines():
                rel = rel.strip()
                if not rel:
                    continue
                fp = (repo_root / rel).resolve()
                if fp.is_file() and fp.suffix.lower() in DOC_EXTENSIONS:
                    targets.setdefault(fp, None)
    return targets


def _collect_path_targets(raw_paths: Sequence[str]) -> list[pathlib.Path]:
    """Expands file and directory paths into a sorted list of documentation files."""
    files: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for raw in raw_paths:
        p = pathlib.Path(raw).resolve()
        if not p.exists():
            raise FileNotFoundError(f'Path does not exist: {raw}')
        if p.is_file():
            if p not in seen:
                seen.add(p)
                files.append(p)
            continue
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            base = pathlib.Path(dirpath)
            for fname in sorted(filenames):
                fp = (base / fname).resolve()
                if fp.suffix.lower() in DOC_EXTENSIONS and fp not in seen:
                    seen.add(fp)
                    files.append(fp)
    return sorted(files)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses strict typed CLI arguments."""
    parser = argparse.ArgumentParser(
        description='Read-only mechanical style gate for developer documentation (DOC01-DOC20).'
    )
    parser.add_argument(
        'paths',
        nargs='*',
        help='Documentation files or directories to check (optional with --diff-only/--staged/--base).',
    )
    parser.add_argument(
        '--diff-only',
        action='store_true',
        help='Check only lines added or modified in the current Git working tree (or --staged/--base).',
    )
    parser.add_argument(
        '--staged',
        action='store_true',
        help='Check only staged Git diff hunks (implies --diff-only).',
    )
    parser.add_argument(
        '--base',
        default=None,
        help='Check only Git diff hunks from <base>...HEAD (implies --diff-only).',
    )
    parser.add_argument(
        '--repo',
        default='.',
        help='Repository path for Git diff modes (default: current directory).',
    )
    parser.add_argument(
        '--format',
        choices=('text', 'json'),
        default='text',
        dest='output_format',
        help='Output format: human-readable text or structured JSON.',
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='Treat WARNING findings as failures (non-zero exit code).',
    )
    parser.add_argument(
        '--public-repo',
        action='store_true',
        help='Enable DOC11 public-repository leak hygiene checks.',
    )
    parser.add_argument(
        '--block-domain',
        action='append',
        default=[],
        help='Additional internal domain to block under --public-repo (repeatable).',
    )
    parser.add_argument(
        '--ignore-rule',
        action='append',
        default=[],
        choices=sorted(RULE_SPECS.keys()),
        help='Rule code to suppress globally for this invocation (repeatable).',
    )
    parser.add_argument(
        '--list-rules',
        action='store_true',
        help='Print the declarative DOC01-DOC20 rule catalog and exit.',
    )
    return parser.parse_args(argv)


def _render_rules(output_format: str) -> None:
    """Prints the declarative rule specification catalog."""
    if output_format == 'json':
        payload = [dataclasses.asdict(RULE_SPECS[k]) for k in sorted(RULE_SPECS)]
        sys.stdout.write(json.dumps({'rules': payload}, indent=2) + '\n')
        return
    for code in sorted(RULE_SPECS):
        spec = RULE_SPECS[code]
        sys.stdout.write(f'{spec.code} [{spec.severity}] ({spec.wall}): {spec.summary}\n')


def _render_output(
    findings: Sequence[Finding],
    checked_files: int,
    diff_only: bool,
    failed: bool,
    output_format: str,
) -> None:
    """Emits structured JSON or concise human-readable text report."""
    errors = sum(1 for f in findings if f.severity == 'ERROR')
    warnings = len(findings) - errors
    if output_format == 'json':
        payload = {
            'ok': not failed,
            'mode': 'diff-only' if diff_only else 'full',
            'checked_files': checked_files,
            'errors': errors,
            'warnings': warnings,
            'findings': [f.to_dict() for f in findings],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + '\n')
        return
    for item in findings:
        sys.stdout.write(
            f'[{item.severity}] {item.rule} ({item.wall}) {item.file}:{item.line}: '
            f'{item.message} -> {item.instruction}\n'
        )
    status = 'FAILED' if failed else 'PASSED'
    mode_lbl = 'diff-only' if diff_only else 'full'
    sys.stdout.write(
        f'Doc style check {status} ({mode_lbl}): files={checked_files} '
        f'errors={errors} warnings={warnings}\n'
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the developer documentation style gate CLI and prints the report.

    Args:
        argv: Optional. A sequence of command-line arguments to parse. Defaults
            to None, which reads arguments from `sys.argv`.

    Returns:
        The process exit code: 0 when all checks pass or `--list-rules` is
        requested, 1 when style findings fail the gate, or 2 when targets are
        missing or cannot be resolved.
    """
    args = _parse_args(argv)
    if args.list_rules:
        _render_rules(args.output_format)
        return 0

    diff_only = bool(args.diff_only or args.staged or args.base)
    if not diff_only and not args.paths:
        err_payload = {
            'ok': False,
            'error': 'NO_TARGETS',
            'instruction': 'Pass one or more documentation file/directory paths, or pass --diff-only / --staged / --base.',
        }
        if args.output_format == 'json':
            sys.stdout.write(json.dumps(err_payload, indent=2) + '\n')
        else:
            sys.stderr.write(f"ERROR [NO_TARGETS]: {err_payload['instruction']}\n")
        return 2

    env_domains = [
        d.strip().lower()
        for d in os.environ.get('PUBLIC_REPO_BLOCK_DOMAINS', '').split(',')
        if d.strip()
    ]
    block_domains = frozenset(env_domains + [d.strip().lower() for d in args.block_domain if d.strip()])
    ignored_rules = set(args.ignore_rule)

    try:
        target_map: dict[pathlib.Path, DiffFileInfo | None] = {}
        display_base = pathlib.Path.cwd().resolve()
        if diff_only:
            repo_root = _git_root(pathlib.Path(args.repo).resolve())
            display_base = repo_root
            diff_targets = _collect_diff_targets(repo_root, staged=args.staged, base_ref=args.base)
            if args.paths:
                allowed = set(_collect_path_targets(args.paths))
                target_map = {fp: info for fp, info in diff_targets.items() if fp in allowed}
            else:
                target_map = diff_targets
        else:
            for fp in _collect_path_targets(args.paths):
                target_map[fp] = None
    except (FileNotFoundError, RuntimeError) as err:
        err_payload = {
            'ok': False,
            'error': 'TARGET_RESOLUTION_FAILED',
            'message': str(err),
            'instruction': 'Verify target file paths or run inside a valid Git repository when using --diff-only.',
        }
        if args.output_format == 'json':
            sys.stdout.write(json.dumps(err_payload, indent=2) + '\n')
        else:
            sys.stderr.write(f"ERROR [TARGET_RESOLUTION_FAILED]: {err}\n")
        return 2

    all_findings: list[Finding] = []
    for fp in sorted(target_map):
        try:
            disp = fp.relative_to(display_base).as_posix()
        except ValueError:
            disp = fp.as_posix()
        info = target_map[fp]
        all_findings.extend(
            _check_file(
                fp,
                disp,
                public_repo=args.public_repo,
                block_domains=block_domains,
                ignored_rules=ignored_rules,
                touched_lines=info.touched_lines if info is not None else None,
                diff_info=info,
            )
        )

    errors = sum(1 for f in all_findings if f.severity == 'ERROR')
    warnings = len(all_findings) - errors
    failed = errors > 0 or (args.strict and warnings > 0)
    try:
        _render_output(all_findings, len(target_map), diff_only, failed, args.output_format)
    except BrokenPipeError:
        return 0
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
