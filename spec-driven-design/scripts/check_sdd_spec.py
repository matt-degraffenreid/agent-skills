#!/usr/bin/env python3
"""Validates Spec-Driven Design (SDD) documents and suites against rules SDD01 through SDD11.

Enforces rules SDD01 through SDD11 across standalone SDD specifications,
variable-topology multi-wave suites, and parallelism and disjoint-slice
execution plans.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

Severity = Literal["ERROR", "WARNING"]
DocType = Literal["spec", "master", "parallel"]

CANONICAL_SECTIONS: tuple[tuple[int, str, re.Pattern[str]], ...] = (
    (1, "Problem Definition", re.compile(r"\bproblem\b", re.IGNORECASE)),
    (2, "Scope", re.compile(r"\bscope\b", re.IGNORECASE)),
    (3, "User Flows", re.compile(r"\b(?:user\s+)?flows?\b", re.IGNORECASE)),
    (
        4,
        "UI / Operator States",
        re.compile(r"\b(?:ui|operator|interface)\b.*\bstates?\b", re.IGNORECASE),
    ),
    (5, "Business Logic", re.compile(r"\bbusiness\s+logic\b|\brules?\s*(?:&|and)\s*logic\b", re.IGNORECASE)),
    (6, "Edge Cases", re.compile(r"\bedge\s+cases?\b", re.IGNORECASE)),
    (7, "Data Structures", re.compile(r"\bdata\s+(?:structures?|models?)\b|\bschemas?\b", re.IGNORECASE)),
    (8, "Permissions & Roles", re.compile(r"\bpermissions?\b|\broles?\b|\baccess\s+control\b", re.IGNORECASE)),
    (9, "Acceptance Criteria", re.compile(r"\bacceptance\s+criteria\b", re.IGNORECASE)),
    (10, "Validation Checklist", re.compile(r"\bvalidation\s+checklist\b", re.IGNORECASE)),
)

REQUIRED_STATES: tuple[str, ...] = ("default", "loading", "error", "empty", "success")

STUB_RE = re.compile(
    r"^\s*(?:n/?a|none|tbd|todo|placeholder|not\s+applicable|no\s+ui(?:\s+changes?)?)\.?\s*$",
    re.IGNORECASE,
)

HARD_WEASEL_RE = re.compile(
    r"\b(?:tbd|todo|to\s+be\s+decided|to\s+be\s+determined|depending\s+on|"
    r"as\s+appropriate|(?:handle[ds]?|handling)\s+gracefully|and\s+so\s+on)\b|(?<!/)\betc\.?(?!/)(?!\w)",
    re.IGNORECASE,
)
SOFT_WEASEL_RE = re.compile(
    r"\b(?:should|might|could|various|properly)\b",
    re.IGNORECASE,
)

IF_THEN_RE = re.compile(
    r"(?:\bIF\b.{1,260}?(?:->|=>|\bTHEN\b)|\bWHEN\b.{1,200}?(?:->|=>|\bTHEN\b))",
    re.IGNORECASE | re.DOTALL,
)
AC_ID_RE = re.compile(r"\bAC-[A-Za-z0-9][A-Za-z0-9._-]*\b")

SCORE_RE = re.compile(r"\b(10(?:\.0{1,2})?|[0-9](?:\.[0-9]{1,2})?)\s*/\s*10\b")
THRESHOLD_SCORE_RE = re.compile(
    r"(?:>=|<=|>|<|≥|≤)\s*`?(?:10(?:\.0{1,2})?|[0-9](?:\.[0-9]{1,2})?)\s*/\s*10`?"
)
VERDICT_GO_RE = re.compile(r"\b(?:GO|PASS)\b")
VERDICT_FAIL_RE = re.compile(r"\b(?:REVISE|FAIL|BLOCKED|NO[- ]GO)\b")

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")

MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")

KNOWN_EXTS = (
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".sh",
    ".tf",
    ".tfvars",
    ".md",
    ".html",
    ".ejs",
    ".scss",
    ".css",
    ".cls",
    ".xml",
    ".sql",
    ".go",
    ".java",
    ".kt",
    ".rs",
    ".lock",
)
KNOWN_BASENAMES = frozenset({"Dockerfile", "Makefile", "BUILD", "BUILD.bazel", "CODEOWNERS"})

NEW_MARKER_RE = re.compile(
    r"\b(?:new|net-new|create|creating|created|add|adding|added|introduce|introduced|"
    r"scaffold|extract|extracted|split|rename|renamed|to\s+be\s+created|proposed|"
    r"missing|absent|does\s+not\s+exist|do\s+not\s+exist|no\s+existing|not\s+yet\s+exist|"
    r"lacks?|wave\s+\d+|upstream\s+spec)\b",
    re.IGNORECASE,
)

PER_TOKEN_NEW_RE = re.compile(
    r"`[^`\n]+`\s*[\[(]\s*(?:new|net-new|created(?:\s+in\s+[^\]\)\n]+)?|proposed|to\s+be\s+created)\s*[\])]",
    re.IGNORECASE,
)
TRACKED_DOT_PREFIXES = (".github/", ".gitlab/", ".circleci/")

GIT_LS_GLOB_RE = re.compile(r"git\s+ls-files[^\n`]*?['\"]([^'\"\n]*?/\*\*/\*\.([A-Za-z0-9]+))['\"]")
UV_NO_WORKSPACE_RE = re.compile(r"\buv\s+run\b[^\n]*--no-workspace\b")
UV_HAS_DIR_RE = re.compile(r"\buv\s+run\b[^\n]*--directory(?:=|\s+)\S+")
UV_EDITABLE_ARG_RE = re.compile(r"--with-editable(?:=|\s+)(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s\"'`]+))")

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GOOGLE_API_KEY", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("GITHUB_PAT", re.compile(r"gh[pousr]_[0-9A-Za-z]{36}")),
    ("OPENAI_STYLE_KEY", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("OAUTH_TOKEN", re.compile(r"ya29\.[0-9A-Za-z_-]{20,}")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

PUBLIC_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("INTERNAL_TRACKER_ID", re.compile(r"\b(?:INTERNAL|BUG|TICKET)-\d{5,}\b")),
    ("INTERNAL_CORP_HOST", re.compile(r"https?://[a-z0-9.-]+\.(?:corp|internal|local)\b")),
    ("GCP_PROJECT_NUMBER", re.compile(r"(?i)(?:\bprojects/|\bproject[_-]?number\s*[:=]\s*[\"']?)\d{12}\b")),
    ("HARDCODED_HOME_PATH", re.compile(r"/(?:home|Users)/[a-zA-Z0-9._-]+/")),
    (
        "CONVERSATION_BRAIN_PATH",
        re.compile(r"\.(?:gemini|agent|claude)/brain/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"),
    ),
)

EMAIL_RE = re.compile(r"(?i)\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b")
ALLOWED_PUBLIC_EMAIL_DOMAINS = frozenset({
    "example.com",
    "example.org",
    "example.net",
    "example.edu",
    "test.invalid",
    "localhost",
})
ALLOWED_PUBLIC_EMAIL_PREFIXES = frozenset({
    "your-email",
    "your-email-address",
    "noreply",
    "support",
})


@dataclass(frozen=True)
class Finding:
    """Represents a single Spec-Driven Design validation finding.

    Attributes:
        severity: The finding severity, either `"ERROR"` or `"WARNING"`.
        code: The rule identifier, such as `"SDD01"`.
        path: The relative display path of the document that triggered the
            finding.
        message: The human-readable description of the validation violation.
    """

    severity: Severity
    code: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Converts the finding into a JSON-serializable dictionary.

        Returns:
            A dictionary mapping `severity`, `code`, `path`, and `message` to
            their string values.
        """
        return {
            "severity": self.severity,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }


@dataclass(frozen=True)
class Section:
    """Represents a parsed Markdown heading section.

    Attributes:
        level: The heading level (2 for H2, 3 for H3).
        title: The heading text with leading hashes stripped.
        start_line: The 1-based line number of the heading in the source
            document.
        body: The section body text between this heading and the next heading
            of equal or higher level.
    """

    level: int
    title: str
    start_line: int
    body: str


def _update_fence_state(line: str, fence_char: str, fence_len: int) -> tuple[bool, str, int]:
    """Track CommonMark backtick/tilde code fences; returns (is_fence_line, char, len)."""
    m = FENCE_OPEN_RE.match(line)
    if not m:
        return False, fence_char, fence_len
    marker = m.group(1)
    rest = line[m.end() :]
    if not fence_char:
        # Backtick info strings cannot contain backticks per CommonMark
        if marker[0] == "`" and "`" in rest:
            return False, fence_char, fence_len
        return True, marker[0], len(marker)
    if marker[0] == fence_char and len(marker) >= fence_len and not rest.strip():
        return True, "", 0
    return False, fence_char, fence_len


def strip_fenced_blocks(text: str) -> str:
    """Strips CommonMark fenced code blocks from Markdown text.

    Args:
        text: The raw Markdown document text.

    Returns:
        The Markdown text with fenced code blocks removed.
    """
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        is_fence, fence_char, fence_len = _update_fence_state(line, fence_char, fence_len)
        if is_fence:
            continue
        if not fence_char:
            out.append(line)
    return "\n".join(out)


def parse_sections(text: str) -> list[Section]:
    """Parses Markdown H2 and H3 sections while ignoring headings inside fenced blocks.

    Args:
        text: The raw Markdown document text.

    Returns:
        A list of parsed sections in document order.
    """
    lines = text.splitlines()
    headings: list[tuple[int, int, str]] = []
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(lines):
        is_fence, fence_char, fence_len = _update_fence_state(line, fence_char, fence_len)
        if is_fence or fence_char:
            continue
        m = re.match(r"^(#{2,3})\s+(.+?)\s*#*\s*$", line)
        if m:
            headings.append((idx, len(m.group(1)), m.group(2).strip()))

    sections: list[Section] = []
    for i, (start_idx, level, title) in enumerate(headings):
        end_idx = len(lines)
        for j in range(i + 1, len(headings)):
            if headings[j][1] <= level:
                end_idx = headings[j][0]
                break
        body = "\n".join(lines[start_idx + 1 : end_idx]).strip()
        sections.append(Section(level=level, title=title, start_line=start_idx + 1, body=body))
    return sections


def classify_doc(path: Path, text: str, override: str) -> DocType:
    """Classifies a Markdown document as a spec, master plan, or parallel execution plan.

    Args:
        path: The path to the Markdown file.
        text: The raw Markdown document text.
        override: The explicit document type override (`"spec"`, `"master"`,
            `"parallel"`, or `"auto"` for automatic detection).

    Returns:
        The resolved document type: `"spec"`, `"master"`, or `"parallel"`.
    """
    if override in ("spec", "master", "parallel"):
        return override  # type: ignore[return-value]
    h2 = [s for s in parse_sections(text) if s.level == 2]
    if len(match_canonical_sections(h2)) >= 5:
        return "spec"
    stem = path.stem.lower()
    first_h1 = ""
    for line in text.splitlines()[:20]:
        if line.startswith("# "):
            first_h1 = line[2:].strip().lower()
            break
    if "parallel" in stem or "disjoint" in stem or "parallel" in first_h1:
        return "parallel"
    if (
        "master" in stem
        or "implementation-plan" in stem
        or "implementation_plan" in stem
        or "master" in first_h1
        or "implementation plan" in first_h1
    ):
        return "master"
    return "spec"


def has_markdown_table(text: str, min_data_rows: int = 1) -> bool:
    """Checks whether the Markdown text contains a table with enough data rows.

    Args:
        text: The Markdown text to inspect.
        min_data_rows: Optional. The minimum number of data rows required below
            the table separator row. Defaults to 1.

    Returns:
        True if a Markdown table with at least `min_data_rows` data rows is
        present; false otherwise.
    """
    lines = [ln.strip() for ln in strip_fenced_blocks(text).splitlines()]
    i = 0
    while i + 2 <= len(lines):
        if (
            "|" in lines[i]
            and i + 1 < len(lines)
            and re.match(r"^\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1])
            and "---" in lines[i + 1]
        ):
            data_rows = 0
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j]:
                data_rows += 1
                j += 1
            if data_rows >= min_data_rows:
                return True
            i = j
            continue
        i += 1
    return False


def match_canonical_sections(h2_sections: list[Section]) -> dict[int, Section]:
    """Matches H2 sections to the ten canonical SDD section numbers.

    Args:
        h2_sections: A list of level-2 Markdown sections.

    Returns:
        A mapping from canonical section numbers (1 through 10) to their
        matched sections.
    """
    matched: dict[int, Section] = {}
    for sec in h2_sections:
        clean_title = re.sub(r"^\d+\.\s*", "", sec.title).strip()
        for num, _, pat in CANONICAL_SECTIONS:
            if num in matched:
                continue
            if pat.search(clean_title):
                matched[num] = sec
                break
    return matched


def check_spec_structure_and_logic(
    rel: str,
    text: str,
    sections: list[Section],
    findings: list[Finding],
) -> None:
    """Validates canonical sections, UI states, logic rules, and blind-critic gates on a spec.

    Appends any SDD01, SDD02, SDD03, SDD04, or SDD06 findings to `findings`.

    Args:
        rel: The relative display path of the specification document.
        text: The raw Markdown text of the specification document.
        sections: A list of parsed H2 and H3 sections from the document.
        findings: A mutable list to which validation findings are appended.
    """
    h2 = [s for s in sections if s.level == 2]
    matched = match_canonical_sections(h2)

    # SDD01: All 10 canonical sections present and substantive
    for num, label, _ in CANONICAL_SECTIONS:
        sec = matched.get(num)
        if sec is None:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD01",
                    rel,
                    f"Missing required canonical Section {num} ({label}).",
                )
            )
            continue
        plain = strip_fenced_blocks(sec.body).strip()
        if len(re.sub(r"\s+", "", plain)) < 25 or STUB_RE.match(plain):
            findings.append(
                Finding(
                    "ERROR",
                    "SDD01",
                    rel,
                    f"Section {num} ({label}) is empty or a placeholder stub.",
                )
            )

    # Check In Scope and Out of Scope inside Section 2
    scope_sec = matched.get(2)
    if scope_sec is not None:
        scope_plain = strip_fenced_blocks(scope_sec.body)
        if not re.search(r"\bin[\s-]+scope\b", scope_plain, re.IGNORECASE):
            findings.append(
                Finding("ERROR", "SDD01", rel, "Section 2 (Scope) is missing explicit 'In Scope' boundary.")
            )
        if not re.search(r"\bout[\s-]+of[\s-]+scope\b", scope_plain, re.IGNORECASE):
            findings.append(
                Finding("ERROR", "SDD01", rel, "Section 2 (Scope) is missing explicit 'Out of Scope' boundary.")
            )

    # SDD02: All 5 UI / Operator states in Section 4
    ui_sec = matched.get(4)
    if ui_sec is not None:
        ui_plain = strip_fenced_blocks(ui_sec.body)
        missing_states = [
            st for st in REQUIRED_STATES if not re.search(rf"\b{st}\b", ui_plain, re.IGNORECASE)
        ]
        if missing_states:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD02",
                    rel,
                    f"Section 4 (UI / Operator States) is missing required states: {', '.join(missing_states)}.",
                )
            )

    # SDD03: Deterministic logic in Section 5 + numbered AC-* in Section 9
    logic_sec = matched.get(5)
    if logic_sec is not None:
        logic_plain = strip_fenced_blocks(logic_sec.body)
        if not IF_THEN_RE.search(logic_plain) and not has_markdown_table(logic_sec.body, min_data_rows=2):
            findings.append(
                Finding(
                    "ERROR",
                    "SDD03",
                    rel,
                    "Section 5 (Business Logic) lacks deterministic 'IF ... -> THEN' rules or a decision table.",
                )
            )

    ac_sec = matched.get(9)
    if ac_sec is not None:
        ac_ids = sorted(set(AC_ID_RE.findall(strip_fenced_blocks(ac_sec.body))))
        if not ac_ids:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD03",
                    rel,
                    "Section 9 (Acceptance Criteria) must include numbered testable AC-* identifiers.",
                )
            )

    # SDD04: Ambiguous / weasel language in normative sections (2, 5, 8, 9)
    for num in (2, 5, 8, 9):
        sec = matched.get(num)
        if sec is None:
            continue
        plain = strip_fenced_blocks(sec.body)
        hard_hits: list[str] = []
        soft_hits: list[str] = []
        for line in plain.splitlines():
            # Strip inline code and quoted literal tokens so rules rejecting literal strings do not false-positive
            cleaned = INLINE_CODE_RE.sub("", line)
            cleaned = re.sub(r'"[^"\n]{1,40}"', "", cleaned)
            cleaned = re.sub(r"'[^'\n]{1,40}'", "", cleaned)
            for m in HARD_WEASEL_RE.finditer(cleaned):
                tok = m.group(0).strip()
                if tok.lower() not in {h.lower() for h in hard_hits}:
                    hard_hits.append(tok)
            for m in SOFT_WEASEL_RE.finditer(cleaned):
                tok = m.group(0).strip()
                if tok.lower() not in {s.lower() for s in soft_hits}:
                    soft_hits.append(tok)
        if hard_hits:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD04",
                    rel,
                    f"Section {num} contains banned ambiguous language: {', '.join(hard_hits[:5])}.",
                )
            )
        if soft_hits:
            findings.append(
                Finding(
                    "WARNING",
                    "SDD04",
                    rel,
                    f"Section {num} contains hedging wording ({', '.join(soft_hits[:5])}); replace with MUST/IF->THEN.",
                )
            )

    # SDD06: Blind-Critic Validation Log & clean Section 10 checklist
    chk_sec = matched.get(10)
    if chk_sec is not None:
        chk_plain = strip_fenced_blocks(chk_sec.body)
        pass_hits = len(re.findall(r"\bPASS\b|\[x\]", chk_plain, re.IGNORECASE))
        unresolved = re.findall(r"\|\s*\*{0,2}(?:FAIL|OPEN|TBD|PENDING)\*{0,2}\s*\|", chk_plain, re.IGNORECASE)
        if unresolved:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD06",
                    rel,
                    f"Section 10 (Validation Checklist) has {len(unresolved)} unresolved FAIL/OPEN/TBD row(s).",
                )
            )
        elif pass_hits < 8:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD06",
                    rel,
                    f"Section 10 (Validation Checklist) has only {pass_hits} verified PASS items (expected >= 8).",
                )
            )

    critic_secs = [s for s in sections if re.search(r"blind[- ]critic", s.title, re.IGNORECASE)]
    if not critic_secs:
        findings.append(
            Finding(
                "ERROR",
                "SDD06",
                rel,
                "Missing 'Blind-Critic Validation Log' section.",
            )
        )
    else:
        critic_body = strip_fenced_blocks(critic_secs[-1].body)
        critic_no_thresholds = THRESHOLD_SCORE_RE.sub("", critic_body)
        scores = [float(m.group(1)) for m in SCORE_RE.finditer(critic_no_thresholds)]
        if not scores:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD06",
                    rel,
                    "Blind-Critic Validation Log must record numeric completeness scores (X/10).",
                )
            )
        else:
            # Prefer explicit final score line (stripping >= X/10 gate hints so thresholds never mask scores)
            final_score: float | None = None
            for line in critic_no_thresholds.splitlines():
                if re.search(r"final.*(?:score|confidence|completeness)", line, re.IGNORECASE):
                    tail_match = re.search(r"final.*$", line, re.IGNORECASE)
                    ms = SCORE_RE.findall(tail_match.group(0) if tail_match else line)
                    if ms:
                        final_score = float(ms[0])
                elif re.search(r"completeness.*score", line, re.IGNORECASE) and not re.search(
                    r"initial|draft", line, re.IGNORECASE
                ):
                    ms = SCORE_RE.findall(line)
                    if ms:
                        final_score = float(ms[0])
            if final_score is None:
                final_score = scores[-1]
            if final_score < 8.0:
                findings.append(
                    Finding(
                        "ERROR",
                        "SDD06",
                        rel,
                        f"Blind-Critic final score {final_score:.1f}/10 is below required 8.0/10 gate.",
                    )
                )
        verdict_lines = [ln for ln in critic_body.splitlines() if re.search(r"verdict", ln, re.IGNORECASE)]
        if not verdict_lines:
            findings.append(
                Finding(
                    "ERROR",
                    "SDD06",
                    rel,
                    "Blind-Critic Validation Log must include an explicit Verdict line (GO, PASS, or REVISE).",
                )
            )
        else:
            vline = verdict_lines[-1]
            if VERDICT_FAIL_RE.search(vline):
                findings.append(
                    Finding(
                        "ERROR",
                        "SDD06",
                        rel,
                        f"Blind-Critic Verdict is blocking ({vline.strip()}).",
                    )
                )
            elif not VERDICT_GO_RE.search(vline):
                findings.append(
                    Finding(
                        "ERROR",
                        "SDD06",
                        rel,
                        "Blind-Critic Verdict line must state explicit GO or PASS.",
                    )
                )


def _looks_like_repo_file_path(token: str) -> str | None:
    tok = token.strip().strip("`'\"()[]").removeprefix("./")
    if not tok or " " in tok or "://" in tok or tok.startswith(("/", "~", "..", "$", "-", "@")):
        return None
    if tok.startswith(".") and not tok.startswith(TRACKED_DOT_PREFIXES):
        return None
    if any(ch in tok for ch in ("*", "?", "<", ">", "{", "}", "|", "=", ":", ",", ";")):
        # Allow file.py:123 line suffix by stripping :L?\d+
        m = re.match(r"^([A-Za-z0-9._/-]+?)(?::L?\d+(?:-L?\d+)?)?$", tok)
        if not m:
            return None
        tok = m.group(1)
    if tok.startswith(("projects/", "locations/", "v1/", "v2/", "v2beta1/", "api/", "http/")):
        return None
    if "/" not in tok:
        return None
    if tok.endswith("/"):
        return None
    base = Path(tok).name
    if base in KNOWN_BASENAMES or any(base.endswith(ext) for ext in KNOWN_EXTS):
        return tok
    return None


def _path_exists_in_repo(repo_root: Path, rel_candidate: str, subroots: list[Path]) -> bool:
    if (repo_root / rel_candidate).exists():
        return True
    for sr in subroots:
        if (sr / rel_candidate).exists():
            return True
    return False


def _collect_repo_subroots(repo_root: Path, preamble: str) -> list[Path]:
    subroots: list[Path] = []
    seen: set[Path] = {repo_root.resolve()}

    def _add(p: Path) -> None:
        rp = p.resolve()
        if rp.is_dir() and rp not in seen:
            seen.add(rp)
            subroots.append(rp)

    # 1. Explicit directory prefixes mentioned in spec header (e.g., Target Codebase)
    for m in INLINE_CODE_RE.finditer(preamble):
        tok = m.group(1).strip().rstrip("/")
        if "/" in tok and not tok.startswith(("/", "~", "http")):
            cand = repo_root / tok
            if cand.is_dir():
                _add(cand)
                src_dir = cand / "src"
                if src_dir.is_dir():
                    _add(src_dir)
                    for pkg in src_dir.iterdir():
                        if pkg.is_dir() and not pkg.name.startswith("."):
                            _add(pkg)

    # 2. Discover service/package roots up to 4 levels deep
    def _walk(cur: Path, depth: int) -> None:
        if depth > 4:
            return
        for child in cur.iterdir():
            if not child.is_dir() or child.name.startswith(".") or child.name in ("node_modules", "__pycache__", "dist", "build"):
                continue
            if (
                depth <= 2
                or child.name == "src"
                or (child / "pyproject.toml").is_file()
                or (child / "package.json").is_file()
                or cur.name == "src"
            ):
                _add(child)
            _walk(child, depth + 1)

    _walk(repo_root, 1)
    return subroots


def check_repo_path_grounding(
    rel: str,
    text: str,
    sections: list[Section],
    repo_root: Path,
    findings: list[Finding],
) -> None:
    """Validates that repository file paths cited in the header and Section 1 exist on disk.

    Appends an SDD05 finding to `findings` for each ungrounded path that is not
    marked as net-new.

    Args:
        rel: The relative display path of the specification document.
        text: The raw Markdown text of the specification document.
        sections: A list of parsed H2 and H3 sections from the document.
        repo_root: The root directory of the target repository used to verify
            cited file paths.
        findings: A mutable list to which validation findings are appended.
    """
    h2 = [s for s in sections if s.level == 2]
    matched = match_canonical_sections(h2)
    sec1 = matched.get(1)

    # Extract document preamble (before first H2) + Section 1 (Problem Definition / current state)
    preamble_lines: list[str] = []
    for line in strip_fenced_blocks(text).splitlines():
        if re.match(r"^##\s+", line):
            break
        preamble_lines.append(line)
    preamble = "\n".join(preamble_lines)
    subroots = _collect_repo_subroots(repo_root, preamble)

    grounding_blocks: list[tuple[str, str]] = [("Header", preamble)]
    if sec1 is not None:
        grounding_blocks.append(("Section 1", strip_fenced_blocks(sec1.body)))

    seen_bad: set[str] = set()
    for block_name, block_text in grounding_blocks:
        for line in block_text.splitlines():
            # Strip explicit per-token net-new annotations BEFORE line-level creation checks
            # so a mixed line like "`existing_typo.py`, `planned.py` [new]" still grounds existing files.
            cleaned_line = PER_TOKEN_NEW_RE.sub("", line)
            prose_only = INLINE_CODE_RE.sub("", cleaned_line)
            if NEW_MARKER_RE.search(prose_only):
                continue
            for m in INLINE_CODE_RE.finditer(cleaned_line):
                cand = _looks_like_repo_file_path(m.group(1))
                if cand and cand not in seen_bad and not _path_exists_in_repo(repo_root, cand, subroots):
                    seen_bad.add(cand)
                    findings.append(
                        Finding(
                            "ERROR",
                            "SDD05",
                            rel,
                            f"{block_name} cites non-existent repo path '{cand}' (verify live path or mark net-new).",
                        )
                    )


def check_command_and_glob_traps(
    rel: str,
    text: str,
    repo_root: Path | None,
    findings: list[Finding],
) -> None:
    """Validates verification commands and Git pathspec globs against known traps (SDD11).

    Appends an SDD11 finding to `findings` for invalid `uv run` flags or
    `git ls-files` globs that skip direct child files.

    Args:
        rel: The relative display path of the document.
        text: The raw Markdown text of the document.
        repo_root: The repository root path used to check for direct child
            files under globbed directories, or `None` to flag ungrounded globs
            unconditionally.
        findings: A mutable list to which validation findings are appended.
    """
    seen: set[str] = set()
    raw_lines = text.splitlines()
    for idx, line in enumerate(raw_lines):
        lineno = idx + 1
        # Skip prose explicitly warning against the broken command
        if re.search(
            r"\b(?:never|avoid|broken|fails?\s+with|bug|instead\s+of|silently\s+skips?|do\s+not\s+use)\b",
            line,
            re.IGNORECASE,
        ):
            continue
        if UV_NO_WORKSPACE_RE.search(line):
            key = f"uv-no-ws:{lineno}"
            if key not in seen:
                seen.add(key)
                findings.append(
                    Finding(
                        "ERROR",
                        "SDD11",
                        rel,
                        f"Line {lineno} uses non-existent 'uv run --no-workspace' flag (use --no-project or workspace excludes).",
                    )
                )
        if UV_HAS_DIR_RE.search(line):
            for em in UV_EDITABLE_ARG_RE.finditer(line):
                ed_arg = next((g for g in em.groups() if g is not None), "")
                if ed_arg and not ed_arg.startswith(("/", "$", "~")) and ("/" in ed_arg or ed_arg in (".", "..")):
                    key = f"uv-dir-ed:{lineno}:{ed_arg}"
                    if key not in seen:
                        seen.add(key)
                        findings.append(
                            Finding(
                                "ERROR",
                                "SDD11",
                                rel,
                                f"Line {lineno} combines 'uv run --directory' with relative '--with-editable' '{ed_arg}' "
                                "(resolves relative to --directory; use absolute path).",
                            )
                        )
        # Build joined shell-continuation window so multi-line `\` git ls-files commands do not false-positive
        cmd_window = line
        prev_idx = idx - 1
        while prev_idx >= 0 and raw_lines[prev_idx].rstrip().endswith("\\"):
            cmd_window = raw_lines[prev_idx] + " " + cmd_window
            prev_idx -= 1
        next_idx = idx
        while next_idx + 1 < len(raw_lines) and raw_lines[next_idx].rstrip().endswith("\\"):
            next_idx += 1
            cmd_window = cmd_window + " " + raw_lines[next_idx]

        for m in GIT_LS_GLOB_RE.finditer(line):
            glob_pat, ext = m.group(1), m.group(2)
            base_dir = glob_pat.split("/**/", 1)[0]
            sibling_pat = f"{base_dir}/*.{ext}"
            if sibling_pat in cmd_window:
                continue
            # Flag if --repo confirms direct top-level files exist in base_dir (or unconditionally when repo_root is absent)
            direct_files_exist = False
            if repo_root is not None:
                dpath = repo_root / base_dir
                if dpath.is_dir() and any(dpath.glob(f"*.{ext}")):
                    direct_files_exist = True
            if direct_files_exist or repo_root is None:
                key = f"git-ls:{glob_pat}"
                if key not in seen:
                    seen.add(key)
                    findings.append(
                        Finding(
                            "ERROR",
                            "SDD11",
                            rel,
                            f"Line {lineno} uses git ls-files '{glob_pat}' without '{sibling_pat}' (Git '**/' skips direct children under '{base_dir}/').",
                        )
                    )


def _strip_dot_slash(path_str: str) -> str:
    return path_str.removeprefix("./")


def _extract_paths_from_cell(cell: str) -> list[str]:
    # Strip parenthesized sub-file lists following an explicit directory prefix:
    # e.g. `services/alpha/**` (`main.py`, `pyproject.toml`, `tests/**`) -> `services/alpha/**`
    cleaned_cell = re.sub(
        r"(`[^`\n]+/(?:\*\*?)?`)\s*\([^()\n]*\)",
        r"\1",
        cell,
    )
    paths: list[str] = []
    # 1. Markdown links inside cell: [label](target)
    for m in MD_LINK_RE.finditer(cleaned_cell):
        target = m.group(1).split("#", 1)[0]
        if target.startswith("file://"):
            # Keep relative portion after /repositories/<repo>/
            idx = target.find("/repositories/")
            if idx != -1:
                tail = target[idx + len("/repositories/") :]
                parts = tail.split("/", 1)
                if len(parts) == 2:
                    paths.append(parts[1])
            continue
        if "://" not in target and target:
            paths.append(_strip_dot_slash(target))
    # 2. Inline code spans
    for m in INLINE_CODE_RE.finditer(cleaned_cell):
        tok = m.group(1).strip()
        # Expand simple brace notation like a/{b,c}.py
        bm = re.match(r"^(.*)\{([^}]+)\}(.*)$", tok)
        if bm:
            prefix, inner, suffix = bm.groups()
            for item in inner.split(","):
                cand = f"{prefix}{item.strip()}{suffix}"
                if "/" in cand or any(cand.endswith(ext) for ext in KNOWN_EXTS) or Path(cand).name in KNOWN_BASENAMES:
                    paths.append(_strip_dot_slash(cand))
            continue
        tok_clean = re.sub(r":L?\d+(?:-L?\d+)?$", "", tok)
        if (
            tok_clean
            and " " not in tok_clean
            and "://" not in tok_clean
            and (
                "/" in tok_clean
                or any(tok_clean.endswith(ext) for ext in KNOWN_EXTS)
                or Path(tok_clean).name in KNOWN_BASENAMES
            )
        ):
            paths.append(_strip_dot_slash(tok_clean))
    # Deduplicate while preserving order
    seen: set[str] = set()
    uniq: list[str] = []
    for p in paths:
        norm = p.rstrip("/")
        if norm and norm not in seen:
            seen.add(norm)
            uniq.append(norm)
    return uniq


def _glob_to_path_regex(pattern: str) -> re.Pattern[str]:
    """Compile a POSIX-style path glob where '**' crosses '/' and '*' stays within one segment."""
    out: list[str] = ["^"]
    i = 0
    n = len(pattern)
    while i < n:
        if pattern[i : i + 3] == "**/":
            out.append("(?:.+/)?")
            i += 3
        elif pattern[i : i + 2] == "**":
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def _paths_overlap(a: str, b: str) -> bool:
    na = a.rstrip("/")
    nb = b.rstrip("/")
    if na == nb:
        return True
    # Recursive directory prefix (`dir/**` or plain directory `dir`) collides with any descendant `dir/...`
    pa = re.sub(r"/\*\*$", "", na)
    pb = re.sub(r"/\*\*$", "", nb)
    if "*" not in pa and "?" not in pa and (nb == pa or nb.startswith(pa + "/")):
        return True
    if "*" not in pb and "?" not in pb and (na == pb or na.startswith(pb + "/")):
        return True
    if ("*" in na or "?" in na) and _glob_to_path_regex(na).match(nb):
        return True
    return bool(("*" in nb or "?" in nb) and _glob_to_path_regex(nb).match(na))


GENERIC_LANE_WORDS = frozenset({
    "lane",
    "track",
    "phase",
    "wave",
    "pr",
    "slice",
    "worker",
    "spec",
    "sync",
    "gate",
    "step",
    "stage",
    "burst",
})


def _prereq_references_lane(prereq: str, lane_label: str, spec_cell: str = "") -> bool:
    """Return True only when prereq explicitly names the other lane or its spec ID (not generic words like 'Lane')."""
    if not prereq.strip():
        return False
    prereq_norm = re.sub(r"[*`]", " ", prereq).lower()
    # Extract primary lane label before parenthetical or em-dash description (e.g. "Lane A (Auth)" -> "lane a")
    clean_lane = re.sub(r"[*`]", "", lane_label).strip()
    primary = re.split(r"\s*(?:\(|—|--|\s-\s|:)", clean_lane, maxsplit=1)[0].strip().lower()
    candidates: list[str] = []
    if primary and primary not in GENERIC_LANE_WORDS:
        candidates.append(primary)
    # Also include explicit compound identifiers like W1-S1, PR-2A, L1A from lane_label or spec_cell
    for src in (clean_lane, re.sub(r"[*`]", "", spec_cell)):
        for tok in re.findall(r"\b(?:W\d+-S\d+|PR[- ]?\d+[A-Za-z]?|Lane\s+[A-Za-z0-9_-]+|Track\s+[A-Za-z0-9_-]+)\b", src, re.IGNORECASE):
            norm_tok = re.sub(r"\s+", " ", tok.strip().lower())
            if norm_tok not in candidates:
                candidates.append(norm_tok)
    for cand in candidates:
        pat = r"(?<![a-z0-9_-])" + r"\s+".join(re.escape(part) for part in cand.split()) + r"(?![a-z0-9_-])"
        if re.search(pat, prereq_norm):
            return True
    return False


def check_parallel_plan(
    rel: str,
    text: str,
    sections: list[Section],
    findings: list[Finding],
) -> None:
    """Validates concurrent write-lane disjointness and hot-file serialization in a parallel plan.

    Appends SDD07 findings for overlapping concurrent write paths or missing
    multi-lane tables, and SDD08 findings for a missing hot-file serialization
    section.

    Args:
        rel: The relative display path of the parallel execution plan.
        text: The raw Markdown text of the parallel execution plan.
        sections: A list of parsed H2 and H3 sections from the document.
        findings: A mutable list to which validation findings are appended.
    """
    # SDD07: Disjoint write-lane overlap detection per concurrent leaf phase
    has_h3_phases = any(
        s.level == 3 and re.search(r"\b(?:phase|burst|wave|track|lane)\b", s.title, re.IGNORECASE)
        for s in sections
    )
    phase_sections = [
        s
        for s in sections
        if (not has_h3_phases or s.level == 3)
        and re.search(r"\b(?:phase|burst|wave|track|lane)\b", s.title, re.IGNORECASE)
        and not re.search(r"\b(?:serial|sequential|convergence|hot[- ]?file|sync\s+barrier)\b", s.title, re.IGNORECASE)
    ]
    checked_any_phase = False
    for psec in phase_sections:
        lines = [ln.strip() for ln in strip_fenced_blocks(psec.body).splitlines()]
        i = 0
        while i + 2 <= len(lines):
            if (
                "|" in lines[i]
                and i + 1 < len(lines)
                and re.match(r"^\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1])
                and "---" in lines[i + 1]
            ):
                headers = [c.strip().lower() for c in lines[i].strip("|").split("|")]
                lane_col = next(
                    (idx for idx, h in enumerate(headers) if re.search(r"\b(?:lane|track|pr|slice|worker)\b", h)),
                    -1,
                )
                path_col = next(
                    (
                        idx
                        for idx, h in enumerate(headers)
                        if re.search(r"write|ownership|files?\s+touched|paths?|scope", h)
                    ),
                    -1,
                )
                spec_col = next(
                    (idx for idx, h in enumerate(headers) if re.search(r"\bspecs?\b", h)),
                    -1,
                )
                prereq_col = next(
                    (idx for idx, h in enumerate(headers) if re.search(r"prereq|waits?\s+for|depends?", h)),
                    -1,
                )
                rows: list[tuple[str, list[str], str, str]] = []
                j = i + 2
                while j < len(lines) and "|" in lines[j] and lines[j]:
                    cells = [c.strip() for c in lines[j].strip("|").split("|")]
                    if lane_col >= 0 and path_col >= 0 and max(lane_col, path_col) < len(cells):
                        lane_name = re.sub(r"[*`]", "", cells[lane_col]).strip()
                        owned = _extract_paths_from_cell(cells[path_col])
                        prereq = cells[prereq_col] if (prereq_col >= 0 and prereq_col < len(cells)) else ""
                        spec_val = cells[spec_col] if (spec_col >= 0 and spec_col < len(cells)) else ""
                        rows.append((lane_name, owned, prereq, spec_val))
                    j += 1
                if len(rows) >= 2:
                    checked_any_phase = True
                    for idx_a in range(len(rows)):
                        for idx_b in range(idx_a + 1, len(rows)):
                            lane_a, paths_a, prereq_a, spec_a = rows[idx_a]
                            lane_b, paths_b, prereq_b, spec_b = rows[idx_b]
                            # Skip serialized barrier rows that explicitly wait for the other lane
                            if re.search(r"\bbarrier\b|\bserial\b", lane_a, re.IGNORECASE) or re.search(
                                r"\bbarrier\b|\bserial\b", lane_b, re.IGNORECASE
                            ):
                                continue
                            if _prereq_references_lane(prereq_b, lane_a, spec_a) or _prereq_references_lane(
                                prereq_a, lane_b, spec_b
                            ):
                                continue
                            for pa in paths_a:
                                for pb in paths_b:
                                    if _paths_overlap(pa, pb):
                                        findings.append(
                                            Finding(
                                                "ERROR",
                                                "SDD07",
                                                rel,
                                                f"Overlapping concurrent write paths in '{psec.title}': "
                                                f"'{lane_a}' ({pa}) collides with '{lane_b}' ({pb}).",
                                            )
                                        )
                i = j
                continue
            i += 1

    if not checked_any_phase:
        findings.append(
            Finding(
                "WARNING",
                "SDD07",
                rel,
                "Parallel plan has no concurrent multi-lane table with explicit Exclusive Write Paths.",
            )
        )

    # SDD08: Shared hot-file serialization section required
    hot_secs = [
        s
        for s in sections
        if re.search(r"hot[- ]?file|hotspot|contention|serialization", s.title, re.IGNORECASE)
    ]
    if not hot_secs or len(re.sub(r"\s+", "", strip_fenced_blocks(hot_secs[0].body))) < 30:
        findings.append(
            Finding(
                "ERROR",
                "SDD08",
                rel,
                "Parallel plan is missing a substantive Shared Hot-File Serialization section.",
            )
        )


def check_links_and_suite_index(
    files: list[tuple[Path, str, DocType, str]],
    findings: list[Finding],
) -> None:
    """Validates relative Markdown links and master-plan coverage of sibling specs (SDD09).

    Appends SDD09 findings to `findings` for broken relative links and for
    specification files not linked from a suite's master plan.

    Args:
        files: A list of `(path, relative_path, doc_type, text)` tuples for all
            documents in the target suite.
        findings: A mutable list to which validation findings are appended.
    """
    # SDD09: Relative Markdown link integrity across all documents
    linked_from_master: set[Path] = set()
    master_docs: list[tuple[Path, str]] = []
    spec_docs: list[tuple[Path, str]] = []

    for fp, rel, dtype, text in files:
        if dtype == "master":
            master_docs.append((fp, rel))
        elif dtype == "spec":
            spec_docs.append((fp, rel))

        plain = INLINE_CODE_RE.sub("", strip_fenced_blocks(text))
        for m in MD_LINK_RE.finditer(plain):
            target = m.group(1).strip().strip("<>")
            if not target or target.startswith(("#", "go/")):
                continue
            if "://" in target or target.startswith("mailto:"):
                continue
            target_no_frag = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not target_no_frag:
                continue
            resolved = (fp.parent / target_no_frag).resolve()
            if not resolved.exists():
                findings.append(
                    Finding(
                        "ERROR",
                        "SDD09",
                        rel,
                        f"Broken relative Markdown link: '{target}'.",
                    )
                )
            elif dtype == "master":
                linked_from_master.add(resolved)

    # In multi-spec suites with a Master Plan, check every sibling spec is linked
    if master_docs and spec_docs:
        master_rel = master_docs[0][1]
        for sfp, srel in spec_docs:
            if sfp.resolve() not in linked_from_master:
                findings.append(
                    Finding(
                        "WARNING",
                        "SDD09",
                        master_rel,
                        f"Spec '{srel}' is not linked from the Master Plan (orphan spec in suite).",
                    )
                )


def check_hygiene_and_public_leaks(
    rel: str,
    text: str,
    *,
    public_repo: bool,
    findings: list[Finding],
) -> None:
    """Validates document text for hardcoded secrets and public-repository leaks (SDD10).

    Appends SDD10 findings to `findings` when credential patterns or restricted
    public-repository identifiers are detected.

    Args:
        rel: The relative display path of the document.
        text: The raw Markdown text of the document.
        public_repo: If true, checks for internal tracker IDs, private
            hostnames, hardcoded home paths, and non-example emails in addition
            to secrets. If false, checks only credential and secret patterns.
        findings: A mutable list to which validation findings are appended.
    """
    # SDD10: Secrets always blocked; internal IDs/links/hosts/home paths blocked under --public-repo
    for name, pat in SECRET_PATTERNS:
        if pat.search(text):
            findings.append(
                Finding("ERROR", "SDD10", rel, f"Detected credential/secret pattern ({name}).")
            )
    if not public_repo:
        return
    for name, pat in PUBLIC_LEAK_PATTERNS:
        if pat.search(text):
            findings.append(
                Finding("ERROR", "SDD10", rel, f"Public-repo hygiene violation ({name}).")
            )
    for m in EMAIL_RE.finditer(text):
        email = m.group(0)
        local, domain = email.rsplit("@", 1)
        if domain.lower() in ALLOWED_PUBLIC_EMAIL_DOMAINS:
            continue
        if local.lower() in ALLOWED_PUBLIC_EMAIL_PREFIXES or local.lower().endswith("-support"):
            continue
        findings.append(
            Finding("ERROR", "SDD10", rel, f"Public-repo non-example email leak: '{email}'.")
        )
        break


def collect_markdown_files(target: Path, doc_type_override: str) -> list[tuple[Path, str, DocType, str]]:
    """Collects and classifies Markdown files from a target file or directory.

    Skips hidden subdirectories when scanning a directory recursively.

    Args:
        target: The path to a single Markdown file or a suite directory.
        doc_type_override: The explicit document type override (`"spec"`,
            `"master"`, `"parallel"`, or `"auto"` for automatic detection).

    Returns:
        A list of tuples containing each file's path, relative display path,
        classified document type, and UTF-8 text content.
    """
    out: list[tuple[Path, str, DocType, str]] = []
    if target.is_file():
        text = target.read_text(encoding="utf-8", errors="replace")
        dtype = classify_doc(target, text, doc_type_override)
        out.append((target, target.name, dtype, text))
        return out
    for fp in sorted(target.rglob("*.md")):
        if any(part.startswith(".") for part in fp.relative_to(target).parts):
            continue
        text = fp.read_text(encoding="utf-8", errors="replace")
        rel = fp.relative_to(target).as_posix()
        dtype = classify_doc(fp, text, doc_type_override)
        out.append((fp, rel, dtype, text))
    return out


def validate_target(
    target_path: Path,
    *,
    repo_root: Path | None = None,
    doc_type: str = "auto",
    strict: bool = False,
    public_repo: bool = False,
) -> dict[str, object]:
    """Validates a single SDD document or suite directory and aggregates all findings.

    Args:
        target_path: The path to a single SDD Markdown file or a suite
            directory.
        repo_root: Optional. The target repository root path used for file-path
            and glob grounding checks. Defaults to None.
        doc_type: Optional. The document type override (`"auto"`, `"spec"`,
            `"master"`, or `"parallel"`). Defaults to `"auto"`.
        strict: Optional. If true, treats warning findings as gate failures. If
            false, fails the gate only on error findings. Defaults to False.
        public_repo: Optional. If true, enforces public-repository leak hygiene
            checks. If false, checks only secret patterns. Defaults to False.

    Returns:
        A report dictionary containing validation settings, checked documents,
        pass status, error and warning counts, and serialized findings.
    """
    files = collect_markdown_files(target_path, doc_type)
    findings: list[Finding] = []
    doc_summary: list[dict[str, str]] = []

    if not files:
        findings.append(
            Finding("ERROR", "SDD01", str(target_path), "No Markdown (.md) files found at target path.")
        )

    for fp, rel, dtype, text in files:
        doc_summary.append({"path": rel, "doc_type": dtype})
        sections = parse_sections(text)
        if dtype == "spec":
            check_spec_structure_and_logic(rel, text, sections, findings)
            if repo_root is not None:
                check_repo_path_grounding(rel, text, sections, repo_root, findings)
        elif dtype == "parallel":
            check_parallel_plan(rel, text, sections, findings)
        check_command_and_glob_traps(rel, text, repo_root, findings)
        check_hygiene_and_public_leaks(rel, text, public_repo=public_repo, findings=findings)

    check_links_and_suite_index(files, findings)

    errors = sum(1 for f in findings if f.severity == "ERROR")
    warnings = sum(1 for f in findings if f.severity == "WARNING")
    passed = errors == 0 and (not strict or warnings == 0)
    return {
        "target": str(target_path),
        "strict": strict,
        "public_repo": public_repo,
        "repo_grounded": str(repo_root) if repo_root else "",
        "documents": doc_summary,
        "passed": passed,
        "error_count": errors,
        "warning_count": warnings,
        "findings": [f.to_dict() for f in findings],
    }


def main(argv: list[str] | None = None) -> int:
    """Runs the SDD specification validator CLI and prints the report.

    Args:
        argv: Optional. A list of command-line arguments to parse. Defaults to
            None, which reads arguments from `sys.argv`.

    Returns:
        The process exit code: 0 when validation passes, 1 when findings fail
        the gate, or 2 when the target path or repository directory does not
        exist.
    """
    parser = argparse.ArgumentParser(
        prog="check_sdd_spec.py",
        description="Read-only pre-development mechanical validator for SDD specs and multi-spec suites.",
    )
    parser.add_argument("target", help="Path to a single SDD Markdown file or a suite directory.")
    parser.add_argument(
        "--repo",
        default="",
        help="Optional target repository root for primary-source path & glob grounding (SDD05, SDD11).",
    )
    parser.add_argument(
        "--doc-type",
        choices=("auto", "spec", "master", "parallel"),
        default="auto",
        help="Override document type detection (default: auto).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (exit 1).",
    )
    parser.add_argument(
        "--public-repo",
        action="store_true",
        help="Enforce public-repo hygiene checks (block internal IDs, shortlinks, corp hosts, home paths, emails).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")

    args = parser.parse_args(argv)
    target = Path(args.target).expanduser().resolve()
    if not target.exists():
        print(f"ERROR: target path does not exist: {args.target}", file=sys.stderr)
        return 2
    repo_root: Path | None = None
    if args.repo:
        repo_root = Path(args.repo).expanduser().resolve()
        if not repo_root.is_dir():
            print(f"ERROR: --repo directory does not exist: {args.repo}", file=sys.stderr)
            return 2

    report = validate_target(
        target,
        repo_root=repo_root,
        doc_type=args.doc_type,
        strict=args.strict,
        public_repo=args.public_repo,
    )
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["passed"] else "FAIL"
        docs = report["documents"]
        doc_count = len(docs) if isinstance(docs, list) else 0
        print(
            f"{status} docs={doc_count} errors={report['error_count']} warnings={report['warning_count']}"
        )
        raw_findings = report["findings"]
        if isinstance(raw_findings, list):
            for item in raw_findings:
                if isinstance(item, dict):
                    print(
                        f"  [{item['severity']}] {item['code']} {item['path']}: {item['message']}"
                    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
