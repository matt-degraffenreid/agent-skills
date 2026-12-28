#!/usr/bin/env python3
"""Inspects SDD suites for execution readiness and validates kickoff briefs against rules KOF01 through KOF13.

Provides two read-only CLI subcommands:
  preflight: Inspects an SDD file or multi-wave suite plus an optional live Git
      repository baseline for readiness blockers, baseline SHA drift, dirty
      working-tree files, external prerequisites, and legacy retirement scope.
  validate: Validates a kickoff brief against contract rules KOF01 through
      KOF13 and emits structured findings with remediation instructions.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Literal, TypeAlias

JsonScalar: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonScalar | Sequence["JsonValue"] | Mapping[str, "JsonValue"]


class ExecutionMode(str, Enum):
    """Defines the authorized repository mutation posture for an execution run."""

    LIVE_EXECUTION_AUTHORIZED = "LIVE_EXECUTION_AUTHORIZED"
    READ_ONLY_AUDIT = "READ_ONLY_AUDIT"


class AutonomyPolicy(str, Enum):
    """Defines wave progression autonomy across serial synchronization gates."""

    CONTINUOUS_END_TO_END = "CONTINUOUS_END_TO_END"
    CHECKPOINT_AFTER_WAVE = "CHECKPOINT_AFTER_WAVE"


class ExternalFallbackPolicy(str, Enum):
    """Defines fallback behavior when cloud, remote CI, soak, or admin gates are required."""

    LOCAL_OFFLINE_ONLY = "LOCAL_OFFLINE_ONLY"
    LIVE_WITH_LOCAL_FALLBACK = "LIVE_WITH_LOCAL_FALLBACK"
    FAIL_CLOSED_AT_EXTERNAL_GATE = "FAIL_CLOSED_AT_EXTERNAL_GATE"


class VcsMutationPolicy(str, Enum):
    """Defines the allowed local and remote version-control mutation boundary during execution.

    Valid values:
      - LOCAL_ATOMIC_COMMITS_NO_PUSH: Allows incremental local atomic commits
        while forbidding remote pushes and remote PR auto-submission.
      - LOCAL_UNCOMMITTED_DIFF: Applies edits locally without committing or
        pushing.
      - AUTHORIZED_REMOTE_SUBMIT: Authorizes remote PR or change submission for
        named targets while preserving local-only repository guardrails.
    """

    LOCAL_ATOMIC_COMMITS_NO_PUSH = "LOCAL_ATOMIC_COMMITS_NO_PUSH"
    LOCAL_UNCOMMITTED_DIFF = "LOCAL_UNCOMMITTED_DIFF"
    AUTHORIZED_REMOTE_SUBMIT = "AUTHORIZED_REMOTE_SUBMIT"


class DocsDisposition(str, Enum):
    """Defines how post-implementation documentation and repository guides are handled."""

    UPDATE_AS_SPECIFIED = "UPDATE_AS_SPECIFIED"
    GENERATE_POST_CUTOVER = "GENERATE_POST_CUTOVER"
    KEEP_READ_ONLY = "KEEP_READ_ONLY"


class Severity(str, Enum):
    """Defines the severity level of a kickoff validation finding."""

    ERROR = "ERROR"
    WARNING = "WARNING"


WallId: TypeAlias = Literal[
    "W1-Contract",
    "W2-Parity",
    "W3-MonolithLifecycle",
    "W4-SpecPolyglot",
    "W5-AgentHarness",
]


@dataclass(frozen=True)
class Finding:
    """Represents a single kickoff brief validation finding.

    Attributes:
        severity: The finding severity level.
        code: The kickoff rule identifier, such as `"KOF01"`.
        wall: The architecture governance wall category for the rule.
        message: The human-readable description of the violation.
        instruction: The actionable remediation guidance for resolving the
            finding.
    """

    severity: Severity
    code: str
    wall: WallId
    message: str
    instruction: str

    def to_dict(self) -> dict[str, JsonValue]:
        """Converts the finding into a JSON-serializable dictionary.

        Returns:
            A dictionary mapping `severity`, `code`, `wall`, `message`, and
            `instruction` to their string values.
        """
        return {
            "severity": self.severity.value,
            "code": self.code,
            "wall": self.wall,
            "message": self.message,
            "instruction": self.instruction,
        }


# ---------------------------------------------------------------------------
# Compiled Patterns
# ---------------------------------------------------------------------------

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")

MAX_POINTER_FIRST_LINE_CHARS = 550
MAX_POINTER_FIRST_LINES = 100
MAX_POINTER_FIRST_WORDS = 1600

CHAT_OUTPUT_VERB_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "output_diffs_or_code_blocks",
        re.compile(
            r"\b(?:output|print|generate|provide|produce)\s+(?:the\s+)?(?:exact\s+)?"
            r"(?:file\s+diffs?|complete\s+code(?:\s+blocks?)?|code\s+blocks?|"
            r"production-ready[^\n.]{0,40}code\s+blocks?|"
            r"(?:python|typescript|yaml|hcl|terraform|configuration)\s+(?:and\s+\w+\s+)?snippets?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "generate_subagent_prompts",
        re.compile(
            r"\b(?:output|generate|produce|provide)\s*:?\s*(?:\n\s*|\s+)"
            r"(?:1\.\s*)?(?:the\s+)?(?:structured|parallel)\s+prompts?\s+for\b",
            re.IGNORECASE,
        ),
    ),
    (
        "detail_and_research_blueprint",
        re.compile(
            r"\btask\s*:\s*detail\s+and\s+research\b|"
            r"\bplease\s+provide\s*:\s*(?:\n\s*)*1\.\s*the\s+complete\s+code\b",
            re.IGNORECASE,
        ),
    ),
    (
        "first_task_status_map_only",
        re.compile(
            r"\byour\s+first\s+task\b[^\n]{0,160}\b(?:present\s+a\s+status\s+map|provide\s+the\s+exact\s+\w+[^\n]{0,40}snippets?)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
)

PRECODE_HOLD_POSTURE_RE = re.compile(
    r"(?:target\s+architecture\s+posture\s*:\s*[^\n]*(?:zero\s+production\s+code|execution\s+held))|"
    r"(?:^|\n)\s*(?:[-*]\s*)?(?:\*\*)?(?:status|posture|gate)\s*:\s*(?:\*\*)?\s*"
    r"(?:execution\s+held|strict\s+pre-code|zero\s+production\s+code\s+modifications?)",
    re.IGNORECASE,
)

OVERRIDE_HOLD_RE = re.compile(
    r"\b(?:not\s+read-?only|override(?:s|ing)?\s+(?:any\s+|the\s+)?(?:sdd\s+)?pre-?code|"
    r"(?:apply|execute|implement)\s+(?:all\s+)?(?:changes|waves|specs|edits)\s+directly\s+in\s+(?:the\s+)?(?:target\s+)?repo|"
    r"direct\s+repository\s+(?:edits?|implementation|mutations?))\b",
    re.IGNORECASE,
)

AMBIGUOUS_WAVE_SCOPE_RE = re.compile(
    r"\bfor\s+the\s+wave\s*,\s*lane\s*,\s*or\s+spec\s+i\s+specify\b|"
    r"\bbegin\s+executing\s+(?:phase|wave)\s+0\s+now\b",
    re.IGNORECASE,
)

WAVE_SCOPE_DECL_RE = re.compile(
    r"(?:wave\s+scope|execution\s+scope)\s*\*{0,2}\s*:\s*\*{0,2}\s*`?"
    r"(?:all\s+waves|single\s+wave|waves?\s+[0-9]|phase\s+[0-9]|focused\s+standalone)",
    re.IGNORECASE,
)

BRIEF_PLACEHOLDER_RE = re.compile(
    r"\b(?:tbd|todo|to\s+be\s+determined|to\s+be\s+decided)\b|"
    r"\[(?:insert|fill\s+in|your\s+[^\]]+)\]|"
    r"<(?:tbd|todo|repo_path|branch_name|commit_sha|"
    r"initiative\s+name|workspace-relative\s+[^>]+|live\s+(?:branch|short\s+sha)|"
    r"choose\s+one:[^>]+|signed-off\s+[^>]+|authoritative\s+[^>]+|protected\s+paths)>",
    re.IGNORECASE,
)

MODEL_NAME_LEAK_RE = re.compile(
    r"\b(?:"
    r"gemini[- ]\d+(?:\.\d+)?(?:[- ](?:pro|flash|ultra|high|extra[- ]high|lite))?|"
    r"gemini[- ](?:pro|flash|ultra)\b|"
    r"claude[- ](?:\d+(?:\.\d+)?|opus|sonnet|haiku)\b|"
    r"gpt-\d+(?:\.\d+)?(?:o|-turbo|-mini)?\b|"
    r"o[134]-?(?:mini|pro|high)\b|"
    r"deepseek[- ]?(?:r\d|v\d|coder)?\b|"
    r"llama[- ]\d+(?:\.\d+)?\b|"
    r"codex[- ]?\d*\b|"
    r"extra\s+high\s*\))\b",
    re.IGNORECASE,
)

META_CHATTER_RE = re.compile(
    r"(?:^|\n)\s*(?:"
    r"here\s+is\s+(?:an?|the)\s+(?:optimized|complete|structured|ready-to-paste)\s+(?:system\s+|orchestration\s+)?prompt|"
    r"an\s+optimized\s*,\s*highly\s+structured\s+orchestration\s+prompt|"
    r"below\s+is\s+(?:an?|the)\s+(?:optimized|ready-to-paste)\s+prompt|"
    r"to\s+implement\s+[^\n]{0,100}\befficiently\s+using\s+(?:gemini|claude|gpt)|"
    r"let\s+me\s+know\s+if\s+you\s+(?:would\s+like|want)\s+me\s+to\s+(?:refine|adjust|execute)"
    r")",
    re.IGNORECASE,
)

HARNESS_TOOL_NAME_RE = re.compile(
    r"\b(?:invoke_subagent|define_subagent|read_file|edit_file|write_file|"
    r"run_command|call_mcp_tool|grep_search|find_by_name|list_dir|view_file|"
    r"replace_file_content|multi_replace_file_content|list_resources|read_resource|"
    r"send_message|ask_question|manage_task)\b"
)

TEAMWORK_CMD_RE = re.compile(r"/teamwork\b", re.IGNORECASE)
MALFORMED_SKIP_RE = re.compile(
    r"(?<!\[)\bno-interview\b|"
    r"\[(?:no-interview|No-interview|NO-INTERVIEW|skip-interview|Skip-interview)\]"
)
CANONICAL_SKIP_RE = re.compile(r"\[SKIP-INTERVIEW\]")

REMOTE_SUBMIT_DIRECTIVE_RE = re.compile(
    r"\b(?:git\s+p" + r"ush|gh\s+pr\s+(?:create|merge)|auto[- ]?sub" + r"mit)\b",
    re.IGNORECASE,
)

NEGATION_PREFIX_RE = re.compile(
    r"\b(?:never|do\s+not|don't|no|zero|forbid(?:s|den|ding)?|without|not\s+run|"
    r"skip(?:ping)?|prohibit(?:s|ed)?|avoid(?:ing)?|ban(?:s|ned|ning)?|disable(?:d|s)?)\b",
    re.IGNORECASE,
)

EXTERNAL_CUE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "gcp_cloud_infra",
        re.compile(
            r"\b(?:terraform\s+(?:plan|apply)|gcs\s+(?:state\s+)?bucket|"
            r"cloud\s+build\s+triggers?|gcloud\s+(?:builds|run|iam|artifacts)|staging\s+gcp\s+project|"
            r"artifact\s+registry|cloud\s+armor|workload\s+identity\s+federation|wif)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "remote_ci_and_release",
        re.compile(
            r"\b(?:github\s+actions|remote\s+ci|release\s+pipeline|bazel\s+(?:build|test)|"
            r"docker\s+push|package\s+publish)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "live_soak_or_canary",
        re.compile(
            r"\b(?:soak\s+(?:window|period|test)|live\s+staging|canary\s+(?:rollout|deployment|verify)|"
            r"github\s+org(?:anization)?\s+(?:ruleset|admin|teamsync)|container\s+registry|trivy\s+image)\b",
            re.IGNORECASE,
        ),
    ),
)

RETIREMENT_CUE_RE = re.compile(
    r"\b(?:retire(?:s|d|ment)?|decommission(?:s|ed|ing)?|deletions?\b|"
    r"delete(?:s|d)?\s+(?:(?:all|only|nested|tracked)\s+){0,2}(?:\d+\s+)?(?:legacy|deprecated|orphan|obsolete|unused|dead)|"
    r"remove(?:s|d)?\s+(?:(?:all|only|nested|tracked)\s+){0,2}(?:\d+\s+)?(?:legacy|deprecated|unsupported|obsolete|orphan|unused|dead)|"
    r"cutover\s+and\s+retirement|prun(?:e|ed|ing)\s+(?:legacy|unused|dead|retired)|"
    r"sunset(?:ting)?|obsolete\s+(?:files?|scripts?|modules?|paths?)|"
    r"legacy\s+(?:flat|scripts?|folders?|directories?|modules?)\s+(?:are\s+)?(?:deleted|removed|retired))\b",
    re.IGNORECASE,
)

RETIREMENT_FILENAME_RE = re.compile(
    r"(?:retire|retirement|deletions?|removal|decommission|sunset|cleanup)",
    re.IGNORECASE,
)

PUBLIC_REPO_CUE_RE = re.compile(
    r"\b(?:sanitize-check\.sh|public\s+(?:open-source|oss|github)\s+repo|"
    r"clean-room\s+export|zero-leak\s+sanitiz|ospo\s+governance)\b",
    re.IGNORECASE,
)

COMMIT_SHA_RE = re.compile(r"\b([0-9a-f]{7,40})\b")
BASELINE_LINE_RE = re.compile(
    r"(?:baseline|head|commit|branch|repo(?:sitory)?\s+state|verified\s+at)",
    re.IGNORECASE,
)
DECISION_ID_RE = re.compile(r"\bD[0-9]{1,2}\b")
SPEC_ID_RE = re.compile(r"\bW[0-9]+-S[0-9]+\b")
WAVE_NUM_RE = re.compile(r"\b(?:Wave|Phase)\s+([0-9]+)\b", re.IGNORECASE)
LANE_ID_RE = re.compile(r"\bLane\s+([0-9]+[A-Za-z]?|[A-Z])\b")
SCORE_RE = re.compile(r"\b(10(?:\.0{1,2})?|[0-9](?:\.[0-9]{1,2})?)\s*/\s*10\b")

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GOOGLE_API_KEY", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("GITHUB_PAT", re.compile(r"gh[pousr]_[0-9A-Za-z]{36}")),
    ("OPENAI_STYLE_KEY", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("OAUTH_TOKEN", re.compile(r"ya29\.[0-9A-Za-z_-]{20,}")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

HARDCODED_HOME_PATH_RE = re.compile(r"/" + r"(?:home|Users)/[a-zA-Z0-9._-]+/")
CONVERSATION_BRAIN_PATH_RE = re.compile(
    r"\.(?:gemini|agent|claude)/brain/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)

PUBLIC_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("INTERNAL_TRACKER_ID", re.compile(r"\b(?:INTERNAL|BUG|TICKET)-\d{5,}\b")),
    ("INTERNAL_CORP_HOST", re.compile(r"https?://[a-z0-9.-]+\.(?:corp|internal|local)\b")),
    ("GCP_PROJECT_NUMBER", re.compile(r"(?i)(?:\bprojects/|\bproject[_-]?number\s*[:=]\s*[\"']?)\d{12}\b")),
    ("HARDCODED_HOME_PATH", HARDCODED_HOME_PATH_RE),
    ("CONVERSATION_BRAIN_PATH", CONVERSATION_BRAIN_PATH_RE),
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _update_fence_state(line: str, fence_char: str, fence_len: int) -> tuple[bool, str, int]:
    m = FENCE_OPEN_RE.match(line)
    if not m:
        return False, fence_char, fence_len
    marker = m.group(1)
    rest = line[m.end() :]
    if not fence_char:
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


def _is_git_sha_token(token: str) -> bool:
    if len(token) < 7 or len(token) > 40:
        return False
    return any(c.isdigit() for c in token) and any(c.isalpha() for c in token)


def _run_git(repo: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip()


def _classify_suite_doc(path: Path, text: str) -> Literal["master", "parallel", "spec", "other"]:
    name = path.name.lower()
    head = "\n".join(text.splitlines()[:25]).lower()
    if "master" in name or "implementation_plan" in name:
        return "master"
    if "parallel" in name or "disjoint" in name:
        return "parallel"
    if "master sdd" in head or "master plan" in head:
        return "master"
    if "parallelism" in head or "fan-out matrix" in head:
        return "parallel"
    if (
        name.startswith(("spec-", "wave_", "sdd-wave"))
        or "sdd specification" in head
        or ("## 1. problem definition" in text.lower() and "## 9. acceptance criteria" in text.lower())
        or ("acceptance criteria" in text.lower() and "wave" in name)
    ):
        return "spec"
    return "other"


def _extract_shas_from_baseline(text: str) -> list[str]:
    shas: list[str] = []
    for line in text.splitlines():
        if not BASELINE_LINE_RE.search(line):
            continue
        cleaned = re.sub(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            " ",
            line,
            flags=re.IGNORECASE,
        )
        for m in COMMIT_SHA_RE.finditer(cleaned):
            tok = m.group(1)
            if _is_git_sha_token(tok) and tok not in shas:
                shas.append(tok)
    return shas


def _detect_unresolved_in_sdd(doc_name: str, text: str) -> list[str]:
    issues: list[str] = []
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(text.splitlines(), start=1):
        is_fence, fence_char, fence_len = _update_fence_state(line, fence_char, fence_len)
        if is_fence or fence_char:
            continue
        low = line.lower()
        if "0 unresolved" in low or "zero unresolved" in low:
            continue
        stripped = line.strip()
        matched_table = False
        if stripped.startswith("|") and stripped.count("|") >= 2:
            cells = [c.strip().strip("*`") for c in stripped.strip("|").split("|")]
            for cell in cells:
                cu = cell.upper()
                if cu in ("OPEN", "TBD", "PENDING", "REVISE", "FAIL", "BLOCKED", "NO-GO", "NO GO"):
                    issues.append(f"{doc_name}:{idx}: unresolved status cell `{cell}`")
                    matched_table = True
                    break
        if not matched_table and re.search(
            r"(?:verdict|status|decision)\s*\*{0,2}\s*:\s*\*{0,2}\s*`?(?:OPEN|TBD|PENDING|REVISE|FAIL|BLOCKED|NO[- ]GO)\b",
            line,
            re.IGNORECASE,
        ):
            issues.append(f"{doc_name}:{idx}: non-GO or unresolved status line")
    return issues


def _detect_doc_verdict(text: str) -> str:
    prose = strip_fenced_blocks(text)
    prose_lines = prose.splitlines()
    head_and_tail = "\n".join(prose_lines[:30] + prose_lines[-80:])
    tail = "\n".join(prose_lines[-80:])
    if re.search(
        r"(?:verdict|status)\s*\*{0,2}\s*[:|]\s*\*{0,2}\s*`?(?:REVISE|NO[- ]GO|BLOCKED)\b",
        head_and_tail,
        re.IGNORECASE,
    ) and not re.search(
        r"(?:0|zero)\s+(?:unresolved\s+)?(?:REVISE|FAIL|BLOCKED|OPEN)", head_and_tail, re.IGNORECASE
    ):
        return "NON_GO"
    if re.search(r"\b(?:GO|PASS|LOCKED|SIGNED\s+OFF)\b", tail, re.IGNORECASE):
        return "GO"
    if SCORE_RE.search(prose):
        return "SCORED"
    return "UNSPECIFIED"


def _probe_repo(repo: Path) -> dict[str, JsonValue]:
    if not repo.is_dir():
        return {
            "exists": False,
            "is_git_repo": False,
            "error": "REPO_NOT_FOUND",
            "instruction": (
                f"Target repository path '{repo}' does not exist. Pass an existing repository "
                "root directory via --repo."
            ),
        }

    rc_top, top_out = _run_git(repo, ["rev-parse", "--show-toplevel"])
    is_git = rc_top == 0 and bool(top_out)
    branch = ""
    head_short = ""
    head_full = ""
    dirty_files: list[str] = []
    if is_git:
        _, branch = _run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
        _, head_short = _run_git(repo, ["rev-parse", "--short", "HEAD"])
        _, head_full = _run_git(repo, ["rev-parse", "HEAD"])
        _, status_out = _run_git(repo, ["status", "--porcelain"])
        if status_out:
            dirty_files = [ln.strip() for ln in status_out.splitlines() if ln.strip()]

    surfaces: list[str] = []
    probes: tuple[tuple[str, str], ...] = (
        ("pyproject.toml", "python_uv_or_pep621"),
        ("uv.lock", "uv_lockfile"),
        ("package.json", "node_js"),
        ("pnpm-workspace.yaml", "pnpm_workspace"),
        ("Makefile", "makefile"),
        ("terraform", "terraform"),
        (".github/workflows", "github_actions"),
        ("scripts/sanitize-check.sh", "oss_sanitizer_script"),
        ("AGENTS.md", "agents_md_router"),
        ("BUILD.bazel", "bazel_build"),
        ("WORKSPACE", "bazel_workspace"),
    )
    for rel, label in probes:
        if (repo / rel).exists():
            surfaces.append(label)

    return {
        "exists": True,
        "path": str(repo.resolve()),
        "is_git_repo": is_git,
        "branch": branch,
        "head_short": head_short,
        "head_full": head_full,
        "clean_working_tree": len(dirty_files) == 0,
        "dirty_file_count": len(dirty_files),
        "dirty_files": dirty_files[:20],
        "detected_toolchain_surfaces": surfaces,
    }


def run_preflight(sdd_path: Path, repo: Path | None) -> dict[str, JsonValue]:
    """Inspects an SDD file or suite directory and optional repository baseline for execution readiness.

    Args:
        sdd_path: The path to a standalone SDD Markdown file or a suite
            directory.
        repo: The target repository root path for live Git baseline probing, or
            `None` to skip repository inspection.

    Returns:
        A structured preflight report dictionary describing suite topology,
        document inventory, readiness blockers, execution structure, external
        dependencies, Git baseline status, and valid policy enum values.
    """
    if not sdd_path.exists():
        return {
            "ok": False,
            "error": "SDD_PATH_NOT_FOUND",
            "path": str(sdd_path),
            "instruction": (
                f"SDD source path '{sdd_path}' does not exist. Supply a valid SDD markdown file "
                "or suite directory path."
            ),
        }

    if sdd_path.is_file():
        md_files = [sdd_path]
        suite_root = sdd_path.parent
    else:
        md_files = sorted(p for p in sdd_path.glob("*.md") if p.is_file())
        suite_root = sdd_path

    if not md_files:
        return {
            "ok": False,
            "error": "NO_SDD_MARKDOWN_FILES",
            "path": str(sdd_path),
            "instruction": (
                f"No .md specification files found at '{sdd_path}'. Point to the directory "
                "containing master-plan.md and wave spec-*.md files."
            ),
        }

    master_files: list[str] = []
    parallel_files: list[str] = []
    spec_files: list[str] = []
    other_files: list[str] = []

    verdicts: dict[str, JsonValue] = {}
    non_go_docs: list[str] = []
    unresolved_items: list[str] = []
    locked_decisions: set[str] = set()
    spec_ids: set[str] = set()
    wave_nums: set[int] = set()
    lanes: set[str] = set()
    cited_shas: list[str] = []
    external_cats: dict[str, list[str]] = {}
    retirement_cues: list[str] = []
    public_repo_detected = False

    for fp in md_files:
        text = fp.read_text(encoding="utf-8", errors="replace")
        kind = _classify_suite_doc(fp, text)
        rel_name = fp.name
        if kind == "master":
            master_files.append(rel_name)
        elif kind == "parallel":
            parallel_files.append(rel_name)
        elif kind == "spec":
            spec_files.append(rel_name)
        else:
            other_files.append(rel_name)

        verdict = _detect_doc_verdict(text)
        verdicts[rel_name] = verdict
        if verdict == "NON_GO":
            non_go_docs.append(rel_name)
        unresolved_items.extend(_detect_unresolved_in_sdd(rel_name, text))

        prose = strip_fenced_blocks(text)
        for d in DECISION_ID_RE.findall(prose):
            locked_decisions.add(d)
        for sid in SPEC_ID_RE.findall(prose):
            spec_ids.add(sid)
        for wn in WAVE_NUM_RE.findall(prose):
            wave_nums.add(int(wn))
        for ln in LANE_ID_RE.findall(prose):
            lanes.add(f"Lane {ln}")

        if kind in ("master", "spec"):
            for sha in _extract_shas_from_baseline(prose):
                if sha not in cited_shas:
                    cited_shas.append(sha)

        for cat, pat in EXTERNAL_CUE_PATTERNS:
            m = pat.search(prose)
            if m:
                external_cats.setdefault(cat, [])
                sample = f"{rel_name}: {m.group(0)}"
                if len(external_cats[cat]) < 3 and sample not in external_cats[cat]:
                    external_cats[cat].append(sample)

        if RETIREMENT_FILENAME_RE.search(rel_name) and len(retirement_cues) < 8:
            retirement_cues.append(f"{rel_name}: filename-retirement-cue")
        rm = RETIREMENT_CUE_RE.search(prose)
        if rm and len(retirement_cues) < 8:
            cue = f"{rel_name}: {rm.group(0)}"
            if cue not in retirement_cues:
                retirement_cues.append(cue)

        if PUBLIC_REPO_CUE_RE.search(prose):
            public_repo_detected = True

    topology = "standalone" if len(md_files) == 1 else "multi_spec_suite"
    is_parallel = bool(parallel_files) or len(spec_files) >= 2 or len(lanes) >= 2

    git_info: dict[str, JsonValue] = _probe_repo(repo) if repo is not None else {"probed": False}
    if repo is not None and not git_info.get("exists"):
        return {
            "ok": False,
            "error": str(git_info.get("error", "REPO_NOT_FOUND")),
            "path": str(repo),
            "instruction": str(
                git_info.get(
                    "instruction",
                    f"Target repository path '{repo}' does not exist. Pass an existing repository root via --repo.",
                )
            ),
        }
    sha_drift = False
    sha_drift_instruction = ""
    if repo is not None and git_info.get("is_git_repo"):
        head_short = str(git_info.get("head_short", ""))
        head_full = str(git_info.get("head_full", ""))
        if cited_shas and head_short:
            matched_any = any(
                head_full.startswith(s) or s.startswith(head_short) or head_short.startswith(s)
                for s in cited_shas
            )
            if not matched_any:
                sha_drift = True
                sha_drift_instruction = (
                    f"SDD suite cites baseline SHA(s) {cited_shas[:3]}, but live repo HEAD is "
                    f"'{head_short}' on branch '{git_info.get('branch')}'. Record live HEAD "
                    f"'{head_short}' AND the SDD baseline SHA in the kickoff brief and explicitly "
                    "reconcile any delta before starting Wave 0."
                )

    blockers: list[dict[str, JsonValue]] = []
    if unresolved_items or non_go_docs:
        blockers.append({
            "code": "KOF03",
            "wall": "W1-Contract",
            "message": (
                f"Found {len(unresolved_items)} unresolved OPEN/TBD item(s) and "
                f"{len(non_go_docs)} NON_GO doc(s) in SDD suite."
            ),
            "instruction": (
                "Resolve all OPEN/TBD decisions or non-GO verdicts in the SDD suite first, "
                "or record explicit signed-off decision resolutions in the brief's Locked Decisions "
                "section before authorizing LIVE_EXECUTION_AUTHORIZED."
            ),
        })

    if external_cats:
        ext_instruction = (
            "External/cloud/CI/soak cues detected. Include an explicit External Prerequisites & "
            "Fallback Policy using one of the valid ExternalFallbackPolicy values: "
            + ", ".join(e.value for e in ExternalFallbackPolicy)
            + " plus concrete Pending Manual Verification reporting rules."
        )
    else:
        ext_instruction = "No external cloud/CI/soak prerequisites detected; LOCAL_OFFLINE_ONLY applies."

    return {
        "ok": True,
        "suite_root": str(suite_root.resolve()),
        "topology": topology,
        "is_parallel_or_multi_wave": is_parallel,
        "inventory": {
            "total_docs": len(md_files),
            "master_plans": master_files,
            "parallel_plans": parallel_files,
            "specs": spec_files,
            "other_docs": other_files,
            "all_docs": [p.name for p in md_files],
        },
        "readiness_gate": {
            "ready_for_live_execution": len(blockers) == 0,
            "verdicts": verdicts,
            "non_go_docs": non_go_docs,
            "unresolved_count": len(unresolved_items),
            "unresolved_samples": unresolved_items[:10],
            "locked_decisions": sorted(locked_decisions),
            "blockers": blockers,
        },
        "execution_structure": {
            "waves": sorted(wave_nums),
            "spec_ids": sorted(spec_ids),
            "lanes": sorted(lanes),
            "has_legacy_retirement_cues": len(retirement_cues) > 0,
            "retirement_cue_samples": retirement_cues,
        },
        "external_dependencies": {
            "external_fallback_required": len(external_cats) > 0,
            "categories": sorted(external_cats.keys()),
            "evidence_samples": {k: v for k, v in external_cats.items()},
            "instruction": ext_instruction,
        },
        "public_repo_detected": public_repo_detected,
        "git_baseline": {
            **git_info,
            "sdd_cited_shas": cited_shas[:6],
            "sha_drift_detected": sha_drift,
            "sha_drift_instruction": sha_drift_instruction,
        },
        "valid_enums": {
            "ExecutionMode": [e.value for e in ExecutionMode],
            "AutonomyPolicy": [e.value for e in AutonomyPolicy],
            "ExternalFallbackPolicy": [e.value for e in ExternalFallbackPolicy],
            "VcsMutationPolicy": [e.value for e in VcsMutationPolicy],
            "DocsDisposition": [e.value for e in DocsDisposition],
        },
    }


def _find_non_negated_remote_submit(prose: str) -> str | None:
    """Return matched remote-submit directive if not negated on the same clause."""
    for line in prose.splitlines():
        for m in REMOTE_SUBMIT_DIRECTIVE_RE.finditer(line):
            window_start = max(0, m.start() - 55)
            prefix = line[window_start : m.start()]
            # Check only the current clause after the last semicolon/period/colon/paren-close
            clause_prefix = re.split(r"[;.]", prefix)[-1]
            if not NEGATION_PREFIX_RE.search(clause_prefix):
                return m.group(0)
    return None


# ---------------------------------------------------------------------------
# Validator (KOF01-KOF13)
# ---------------------------------------------------------------------------


def validate_brief(
    brief_path: Path,
    *,
    suite_path: Path | None = None,
    repo_path: Path | None = None,
    strict: bool = False,
    public_repo: bool = False,
) -> dict[str, JsonValue]:
    """Validates an execution kickoff brief against rules KOF01 through KOF13.

    Args:
        brief_path: The path to the kickoff brief Markdown file.
        suite_path: Optional. The path to the SDD file or suite directory used
            for cross-verification. Defaults to None.
        repo_path: Optional. The target repository root path used for live HEAD
            SHA parity checks. Defaults to None.
        strict: Optional. If true, fails the gate on warnings as well as
            errors. If false, fails the gate only on errors. Defaults to False.
        public_repo: Optional. If true, enforces public-repository leak
            sanitization checks. If false, runs public-repository checks only
            when detected in the brief or suite. Defaults to False.

    Returns:
        A structured validation report dictionary containing pass status, error
        and warning counts, document metrics, and serialized findings.
    """
    if not brief_path.is_file():
        is_dir = brief_path.is_dir()
        err_code = "BRIEF_IS_DIRECTORY" if is_dir else "BRIEF_NOT_FOUND"
        detail = (
            f"Kickoff brief path '{brief_path}' is a directory, not a Markdown file."
            if is_dir
            else f"Kickoff brief file '{brief_path}' does not exist. Provide a valid Markdown file."
        )
        return {
            "passed": False,
            "error_count": 1,
            "warning_count": 0,
            "error": err_code,
            "instruction": detail,
            "findings": [
                Finding(
                    Severity.ERROR,
                    "KOF04",
                    "W2-Parity",
                    f"Invalid kickoff brief path: {brief_path}",
                    "Pass a Markdown file path to validate (not a directory or missing path).",
                ).to_dict()
            ],
        }

    raw_text = brief_path.read_text(encoding="utf-8", errors="replace")
    prose = strip_fenced_blocks(raw_text)
    lines = raw_text.splitlines()
    prose_lines = prose.splitlines()
    findings: list[Finding] = []

    repo_probe: dict[str, JsonValue] | None = None
    if repo_path is not None:
        repo_probe = _probe_repo(repo_path)
        if not repo_probe.get("exists"):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF04",
                    "W2-Parity",
                    f"Target repository path not found: {repo_path}",
                    str(repo_probe.get("instruction", "Pass an existing --repo directory.")),
                )
            )
            repo_probe = None

    preflight_data: dict[str, JsonValue] | None = None
    if suite_path is not None:
        preflight_data = run_preflight(suite_path, repo_path if repo_probe is not None else None)
        if not preflight_data.get("ok"):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF04",
                    "W2-Parity",
                    f"SDD suite preflight failed: {preflight_data.get('error')}",
                    str(preflight_data.get("instruction", "Fix --suite path and re-run.")),
                )
            )
            preflight_data = None

    # ---- KOF01: Execution Authorization & Anti-Chat-Output Guard ----
    present_exec_enums = [e for e in ExecutionMode if e.value in prose]
    has_live_enum = ExecutionMode.LIVE_EXECUTION_AUTHORIZED in present_exec_enums
    has_ro_enum = ExecutionMode.READ_ONLY_AUDIT in present_exec_enums
    if not present_exec_enums:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF01",
                "W1-Contract",
                "Missing explicit Execution Authorization enum (LIVE_EXECUTION_AUTHORIZED or READ_ONLY_AUDIT).",
                (
                    "Declare `Execution Authorization: LIVE_EXECUTION_AUTHORIZED` (or `READ_ONLY_AUDIT`) "
                    "at the top of the brief and state explicitly that live execution overrides any SDD "
                    "pre-code hold."
                ),
            )
        )
    elif len(present_exec_enums) > 1:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF01",
                "W1-Contract",
                f"Contradictory ExecutionMode enums declared simultaneously: {[e.value for e in present_exec_enums]}",
                "Declare exactly ONE ExecutionMode enum (`LIVE_EXECUTION_AUTHORIZED` or `READ_ONLY_AUDIT`).",
            )
        )
    is_pure_read_only = has_ro_enum and not has_live_enum
    if not is_pure_read_only:
        if PRECODE_HOLD_POSTURE_RE.search(prose):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF01",
                    "W1-Contract",
                    "Active SDD pre-code freeze banner ('ZERO production code' / 'Execution Held') leaked into execution brief.",
                    (
                        "Remove SDD pre-code freeze posture banners and explicitly state "
                        "`LIVE_EXECUTION_AUTHORIZED` (overriding the SDD pre-code hold)."
                    ),
                )
            )
        for label, pat in CHAT_OUTPUT_VERB_PATTERNS:
            m = pat.search(prose)
            if m:
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "KOF01",
                        "W1-Contract",
                        f"Chat-only / blueprint output directive detected ({label}): {m.group(0)!r}",
                        (
                            "Replace chat-style output verbs ('output code blocks', 'provide snippets', "
                            "'generate prompts for Phase/Lane', 'detail and research') with direct "
                            "repository implementation directives."
                        ),
                    )
                )
                break
        if has_live_enum and not OVERRIDE_HOLD_RE.search(prose):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF01",
                    "W1-Contract",
                    "LIVE_EXECUTION_AUTHORIZED declared without explicit pre-code override / direct-edit phrasing.",
                    "State explicitly that live repository implementation is authorized (not read-only; overrides SDD pre-code hold).",
                )
            )

    # ---- KOF02: Wave Scope & Autonomy Policy ----
    present_autonomy_enums = [e for e in AutonomyPolicy if e.value in prose]
    has_wave_scope = bool(WAVE_SCOPE_DECL_RE.search(prose))
    if not has_wave_scope:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF02",
                "W1-Contract",
                "Missing explicit Wave Scope declaration (e.g., `Wave Scope: All Waves (Wave 0..N)` or `Single Wave`).",
                "Add a `Wave Scope:` field stating the exact waves/specs to execute end-to-end.",
            )
        )
    if not present_autonomy_enums:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF02",
                "W1-Contract",
                "Missing explicit Autonomy Policy enum (CONTINUOUS_END_TO_END or CHECKPOINT_AFTER_WAVE).",
                (
                    "Add `Autonomy Policy: CONTINUOUS_END_TO_END` (or `CHECKPOINT_AFTER_WAVE` with the "
                    "exact checkpoint wave) so execution does not stall after Wave 0 or Task 1."
                ),
            )
        )
    elif len(present_autonomy_enums) > 1:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF02",
                "W1-Contract",
                f"Contradictory AutonomyPolicy enums declared simultaneously: {[e.value for e in present_autonomy_enums]}",
                "Declare exactly ONE AutonomyPolicy enum (`CONTINUOUS_END_TO_END` or `CHECKPOINT_AFTER_WAVE`).",
            )
        )
    if AMBIGUOUS_WAVE_SCOPE_RE.search(prose):
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF02",
                "W1-Contract",
                "Ambiguous or partial-only execution trigger detected (e.g., 'For the Wave I specify' or 'Begin executing Phase 0 now').",
                "Replace partial/interactive triggers with full wave scope and an explicit Autonomy Policy enum.",
            )
        )

    # ---- KOF03: SDD Readiness Gate & Brief Placeholders ----
    ph = BRIEF_PLACEHOLDER_RE.search(prose)
    if ph:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF03",
                "W1-Contract",
                f"Unresolved placeholder found in kickoff brief: {ph.group(0)!r}",
                "Replace all TBD/TODO/template placeholders with verified concrete values before handoff.",
            )
        )
    if preflight_data is not None and not is_pure_read_only:
        rg = preflight_data.get("readiness_gate")
        if isinstance(rg, dict) and not rg.get("ready_for_live_execution", True):
            raw_non_go = rg.get("non_go_docs")
            non_go_list = [str(d) for d in raw_non_go] if isinstance(raw_non_go, list) else []
            if non_go_list:
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "KOF03",
                        "W1-Contract",
                        f"SDD suite has {len(non_go_list)} NON_GO doc(s) ({', '.join(non_go_list[:4])}); live execution is blocked.",
                        (
                            "Refine and re-validate every NON_GO/REVISE spec in the SDD suite to an explicit "
                            "GO verdict before authorizing LIVE_EXECUTION_AUTHORIZED."
                        ),
                    )
                )
            else:
                suite_decisions = rg.get("locked_decisions")
                has_decision_override = bool(
                    re.search(r"locked\s+(?:architecture\s+)?decisions?\s*\*{0,2}\s*[:\-].*D\d", prose, re.IGNORECASE)
                )
                missing_decs: list[str] = []
                if has_decision_override and isinstance(suite_decisions, list):
                    missing_decs = [str(d) for d in suite_decisions if str(d) not in prose]
                if not has_decision_override or missing_decs:
                    findings.append(
                        Finding(
                            Severity.ERROR,
                            "KOF03",
                            "W1-Contract",
                            f"SDD suite has {rg.get('unresolved_count')} unresolved OPEN/TBD item(s) without complete locked decision overrides.",
                            (
                                "Resolve OPEN/TBD items in the SDD suite first, or explicitly document "
                                "signed-off resolutions for every suite decision ID in `Locked Decisions:`."
                            ),
                        )
                    )

    # ---- KOF04: Canonical Target Repo, SDD SSoT Inventory & Pointer-First Conciseness ----
    has_target_repo_field = bool(
        re.search(r"(?:target\s+repo(?:sitory)?|working\s+directory)\s*\*{0,2}\s*:", prose, re.IGNORECASE)
    )
    has_sdd_source_field = bool(
        re.search(r"(?:sdd\s+suite\s+source|sdd\s+source|reference\s+specifications?)\s*\*{0,2}\s*:", prose, re.IGNORECASE)
    )
    if not has_target_repo_field:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF04",
                "W2-Parity",
                "Missing explicit `Target Repository:` field.",
                "Add `Target Repository: <workspace-relative path>` grounded in the live workspace.",
            )
        )
    if not has_sdd_source_field:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF04",
                "W2-Parity",
                "Missing explicit `SDD Suite Source:` field (pointer-first SSoT).",
                "Add `SDD Suite Source: <workspace-relative path>` and list every spec/plan filename in the suite.",
            )
        )
    if preflight_data is not None:
        inv = preflight_data.get("inventory")
        if isinstance(inv, dict):
            all_docs = inv.get("all_docs")
            if isinstance(all_docs, list):
                missing_docs = [str(d) for d in all_docs if str(d) not in raw_text]
                if missing_docs:
                    findings.append(
                        Finding(
                            Severity.ERROR,
                            "KOF04",
                            "W2-Parity",
                            f"Kickoff brief omits {len(missing_docs)} SDD suite document(s): {', '.join(missing_docs[:6])}",
                            "List all canonical SDD suite filenames in the SDD Suite Source inventory (pointer-first SSoT).",
                        )
                    )

    # Pointer-first conciseness check (prevents wall-of-text duplication of SDD specs)
    long_lines = [
        (idx, len(ln))
        for idx, ln in enumerate(prose_lines, start=1)
        if len(ln) > MAX_POINTER_FIRST_LINE_CHARS
    ]
    word_count = len(prose.split())
    if long_lines:
        sample = ", ".join(f"L{ln_no}({ch}c)" for ln_no, ch in long_lines[:3])
        findings.append(
            Finding(
                Severity.WARNING,
                "KOF04",
                "W2-Parity",
                f"Pointer-first bloat detected: {len(long_lines)} line(s) exceed {MAX_POINTER_FIRST_LINE_CHARS} chars ({sample}).",
                (
                    "Keep kickoff briefs pointer-first (<= 550 chars per bullet). Point to canonical "
                    "SDD spec files instead of copying exhaustive route lists, hot-file tables, or line ranges."
                ),
            )
        )
    if len(lines) > MAX_POINTER_FIRST_LINES or word_count > MAX_POINTER_FIRST_WORDS:
        findings.append(
            Finding(
                Severity.WARNING,
                "KOF04",
                "W2-Parity",
                f"Kickoff brief exceeds pointer-first budget ({len(lines)} lines, {word_count} words; max {MAX_POINTER_FIRST_LINES}L / {MAX_POINTER_FIRST_WORDS}W).",
                "Trim duplicated spec prose and reference the canonical SDD files for granular implementation details.",
            )
        )

    # ---- KOF05: Live Git Baseline, SHA Drift Reconciliation & Dirty-Tree Preservation ----
    has_branch_decl = bool(re.search(r"(?:baseline\s+branch|target\s+branch|branch)\s*\*{0,2}\s*:", prose, re.IGNORECASE))
    has_sha_decl = bool(
        re.search(
            r"(?:baseline\s+(?:commit|sha)|live\s+head|commit\s+sha)\s*\*{0,2}\s*:\s*\*{0,2}[^\n]*\b[0-9a-f]{7,40}\b",
            prose,
            re.IGNORECASE,
        )
    )
    if not has_branch_decl or not has_sha_decl:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF05",
                "W2-Parity",
                "Missing live Git baseline declaration (requires both `Baseline Branch:` and `Baseline Commit:` SHA).",
                "Run `sdd_kickoff_tool.py preflight` and record live `Baseline Branch` and `Baseline Commit` SHA.",
            )
        )
    if repo_probe is not None and repo_probe.get("is_git_repo"):
        live_head = str(repo_probe.get("head_short", ""))
        live_full = str(repo_probe.get("head_full", ""))
        has_live_sha = bool(live_head and live_head in raw_text) or bool(
            len(live_full) >= 7 and live_full[:7] in raw_text
        )
        if live_head and not has_live_sha:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF05",
                    "W2-Parity",
                    f"Brief does not match live repository HEAD '{live_head}' (stale or missing baseline SHA).",
                    (
                        f"Record live HEAD `{live_head}` in `Baseline Commit:` (and note any SDD-baseline "
                        "SHA delta explicitly)."
                    ),
                )
            )
        if preflight_data is not None:
            gb = preflight_data.get("git_baseline")
            if isinstance(gb, dict) and gb.get("sha_drift_detected"):
                cited = gb.get("sdd_cited_shas")
                cited_list = [str(s) for s in cited] if isinstance(cited, list) else []
                mentions_sdd_sha = any(s[:7] in raw_text for s in cited_list)
                mentions_reconcile = bool(re.search(r"\b(?:reconcil|delta|drift|ahead\s+of|supersedes)\b", prose, re.IGNORECASE))
                if not (mentions_sdd_sha and mentions_reconcile):
                    findings.append(
                        Finding(
                            Severity.ERROR,
                            "KOF05",
                            "W2-Parity",
                            (
                                f"Baseline SHA drift detected (SDD cites {cited_list[:2]} vs live HEAD `{live_head}`), "
                                "but brief omits explicit SHA reconciliation."
                            ),
                            (
                                f"Cite both live HEAD `{live_head}` and the SDD baseline SHA ({cited_list[:1]}) "
                                "and instruct Wave 0 to reconcile the delta before editing code."
                            ),
                        )
                    )
        raw_dirty_cnt = repo_probe.get("dirty_file_count", 0)
        dirty_cnt = raw_dirty_cnt if isinstance(raw_dirty_cnt, int) else 0
        if dirty_cnt > 0:
            dirty_list = repo_probe.get("dirty_files")
            dirty_basenames: list[str] = []
            if isinstance(dirty_list, list):
                for entry in dirty_list:
                    entry_str = str(entry).strip()
                    if not entry_str:
                        continue
                    target_part = entry_str.split(" -> ")[-1]
                    parts = target_part.split(None, 1)
                    path_str = parts[-1].strip('"') if parts else target_part.strip('"')
                    if path_str:
                        dirty_basenames.append(Path(path_str).name)
            has_dirty_guard = bool(
                re.search(r"(?:dirty|uncommitted|untouched|do\s+not\s+stage|preserve\s+(?:existing|pre-existing))", prose, re.IGNORECASE)
            )
            names_dirty_file = not dirty_basenames or any(bn in raw_text for bn in dirty_basenames)
            if not (has_dirty_guard and names_dirty_file):
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "KOF05",
                        "W2-Parity",
                        f"Live repo has {dirty_cnt} uncommitted file(s) ({dirty_basenames[:3]}), but brief does not name and protect them.",
                        (
                            f"Name pre-existing uncommitted file(s) ({', '.join(dirty_basenames[:3])}) in "
                            "Baseline State and forbid modifying, staging, committing, or reverting them."
                        ),
                    )
                )

    # ---- KOF06: External Prerequisites & Fallback Policy ----
    suite_needs_ext = False
    if preflight_data is not None:
        ext = preflight_data.get("external_dependencies")
        if isinstance(ext, dict) and ext.get("external_fallback_required"):
            suite_needs_ext = True
    brief_has_ext_cues = any(pat.search(prose) for _, pat in EXTERNAL_CUE_PATTERNS)
    present_ext_enums = [e for e in ExternalFallbackPolicy if e.value in prose]
    has_ext_enum = len(present_ext_enums) > 0
    if (suite_needs_ext or brief_has_ext_cues) and not has_ext_enum:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF06",
                "W2-Parity",
                "External cloud/Terraform/CI/soak prerequisites detected without an explicit ExternalFallbackPolicy enum.",
                (
                    "Add an `External Prerequisites & Fallback Policy` section specifying one of: "
                    + ", ".join(e.value for e in ExternalFallbackPolicy)
                    + ", plus concrete deferred/pending-manual-verification reporting rules."
                ),
            )
        )
    elif not has_ext_enum:
        findings.append(
            Finding(
                Severity.WARNING,
                "KOF06",
                "W2-Parity",
                "No ExternalFallbackPolicy enum declared (recommended even for pure local runs).",
                "Declare `External Fallback Policy: LOCAL_OFFLINE_ONLY` so external boundaries are explicit.",
            )
        )
    elif len(present_ext_enums) > 1:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF06",
                "W2-Parity",
                f"Contradictory ExternalFallbackPolicy enums declared simultaneously: {[e.value for e in present_ext_enums]}",
                "Declare exactly ONE ExternalFallbackPolicy enum (`LOCAL_OFFLINE_ONLY`, `LIVE_WITH_LOCAL_FALLBACK`, or `FAIL_CLOSED_AT_EXTERNAL_GATE`).",
            )
        )
    if (
        ExternalFallbackPolicy.LIVE_WITH_LOCAL_FALLBACK.value in prose
        or ExternalFallbackPolicy.FAIL_CLOSED_AT_EXTERNAL_GATE.value in prose
    ):
        has_defer_report = bool(
            re.search(
                r"(?:pending\s+manual\s+verification|pending_manual_verification|deferred\s+(?:external|manual)|"
                r"report\s+[^\n.]{0,60}(?:pending|deferred|skipped|unavailable))",
                prose,
                re.IGNORECASE,
            )
        )
        if not has_defer_report:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF06",
                    "W2-Parity",
                    "External fallback policy declared without explicit deferred/pending-manual-verification reporting behavior.",
                    "Require reporting every skipped/unavailable external gate under Pending Manual Verification instead of silently skipping.",
                )
            )

    # ---- KOF07: Target Environment & Out-of-Scope Guardrails ----
    has_env = bool(
        re.search(
            r"(?:target\s+(?:environment|toolchain|build)(?:\s*/\s*(?:toolchain|vcs|build))?|build\s*/\s*vcs\s+environment)\s*\*{0,2}\s*:",
            prose,
            re.IGNORECASE,
        )
    )
    has_oos = bool(
        re.search(
            r"(?:out[- ]of[- ]scope|boundary\s+guardrails?|hard\s+(?:safety\s+)?invariants?|prohibitions?)",
            prose,
            re.IGNORECASE,
        )
    )
    if not has_env:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF07",
                "W2-Parity",
                "Missing explicit `Target Environment / Toolchain:` declaration.",
                "Specify the authoritative build/test/VCS toolchain (e.g., local Git + uv/pytest, pnpm, or Bazel).",
            )
        )
    if not has_oos:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF07",
                "W2-Parity",
                "Missing explicit `Out-of-Scope & Hard Guardrails` section.",
                "State untouched paths, forbidden operations, and safety invariants explicitly.",
            )
        )

    # ---- KOF08: Parallel Isolation & Shared Hot-File Serialization ----
    needs_parallel = bool(
        (preflight_data is not None and preflight_data.get("is_parallel_or_multi_wave"))
        or len(set(WAVE_NUM_RE.findall(prose))) >= 2
        or len(set(LANE_ID_RE.findall(prose))) >= 2
    )
    if needs_parallel:
        has_disjoint = bool(
            re.search(r"(?:disjoint\s+(?:write[- ]?)?lanes?|exclusive\s+write\s+paths?|parallel[- ]execution[- ]plan)", prose, re.IGNORECASE)
        )
        has_hotfile = bool(
            re.search(r"(?:hot[- ]?file|shared[- ]touchpoint|serializ(?:e|ed|ation)|lockfile\s+serial)", prose, re.IGNORECASE)
        )
        if not (has_disjoint and has_hotfile):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF08",
                    "W3-MonolithLifecycle",
                    "Multi-wave/parallel brief missing explicit disjoint write-lane enforcement or shared hot-file serialization.",
                    (
                        "Reference the suite's parallel execution plan and explicitly enforce disjoint "
                        "write lanes plus shared hot-file serialization rules."
                    ),
                )
            )

    # ---- KOF09: Cutover, Legacy Pruning & Clean-Tree Exit Criteria ----
    has_clean_exit = bool(
        re.search(r"(?:clean[- ]?tree|exit\s+criteria|zero\s+stray|0\s+stray|worktree\s+cleanup|working\s+tree\s+clean)", prose, re.IGNORECASE)
    )
    suite_has_retirement = False
    if preflight_data is not None:
        es = preflight_data.get("execution_structure")
        if isinstance(es, dict) and es.get("has_legacy_retirement_cues"):
            suite_has_retirement = True
    if not has_clean_exit:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF09",
                "W3-MonolithLifecycle",
                "Missing `Cutover & Clean-Tree Exit Criteria` (no stray worktrees, temp files, or uncommitted residue).",
                "Add an Exit Criteria block requiring a clean working tree and removal of temporary worktrees/artifacts.",
            )
        )
    if suite_has_retirement:
        has_absence_check = bool(
            re.search(
                r"(?:verify\s+(?:deletion|removal|retirement|absence)|(?:deleted|removed|pruned|retired)\b)",
                prose,
                re.IGNORECASE,
            )
        )
        has_zero_ref_check = bool(
            re.search(
                r"(?:zero\s+leftover|no\s+leftover|dead\s+references?|0\s+active\s+ref|zero\s+(?:stale|remaining)\s+ref|git\s+grep)",
                prose,
                re.IGNORECASE,
            )
        )
        if not (has_absence_check and has_zero_ref_check):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF09",
                    "W3-MonolithLifecycle",
                    "SDD suite retires/deletes legacy paths, but brief omits deletion verification or zero-leftover-reference checks.",
                    (
                        "Explicitly require verifying BOTH post-cutover deletion/absence of retired paths "
                        "AND zero leftover dead references."
                    ),
                )
            )

    # ---- KOF10: VCS, Branch, Atomic Commit Policy & Contradiction Guard ----
    present_vcs_enums = [e for e in VcsMutationPolicy if e.value in prose]
    if not present_vcs_enums:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF10",
                "W4-SpecPolyglot",
                "Missing explicit VCS Mutation Policy enum (LOCAL_ATOMIC_COMMITS_NO_PUSH, LOCAL_UNCOMMITTED_DIFF, or AUTHORIZED_REMOTE_SUBMIT).",
                (
                    "Add a `VCS, Branch & Commit Policy` section naming the target branch and exactly one of: "
                    + ", ".join(e.value for e in VcsMutationPolicy)
                    + "."
                ),
            )
        )
    elif len(present_vcs_enums) > 1:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF10",
                "W4-SpecPolyglot",
                f"Contradictory VcsMutationPolicy enums declared simultaneously: {[e.value for e in present_vcs_enums]}",
                "Declare exactly ONE VcsMutationPolicy enum matching the authorized local/remote submission boundary.",
            )
        )

    if VcsMutationPolicy.LOCAL_ATOMIC_COMMITS_NO_PUSH in present_vcs_enums:
        has_atomic_rule = bool(
            re.search(r"(?:atomic[- ]conventional[- ]commits|atomic\s+conventional\s+commits?|incremental\s+atomic\s+commits?)", prose, re.IGNORECASE)
        )
        has_nopush_rule = bool(
            re.search(
                r"(?:no[- ]?(?:remote[- ]?)?p" + r"ush|never\s+(?:run\s+`?git\s+)?p" + r"ush|"
                r"do\s+not\s+(?:run\s+`?git\s+)?p" + r"ush|local[- ]only)",
                prose,
                re.IGNORECASE,
            )
        )
        if not (has_atomic_rule and has_nopush_rule):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF10",
                    "W4-SpecPolyglot",
                    "LOCAL_ATOMIC_COMMITS_NO_PUSH declared without both incremental atomic commit cadence and local-only no-push rule.",
                    "Require incremental atomic conventional commits per wave/lane and explicitly forbid remote pushes.",
                )
            )

    if (
        VcsMutationPolicy.LOCAL_ATOMIC_COMMITS_NO_PUSH in present_vcs_enums
        or VcsMutationPolicy.LOCAL_UNCOMMITTED_DIFF in present_vcs_enums
    ):
        conflicting_submit = _find_non_negated_remote_submit(prose)
        if conflicting_submit is not None:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF10",
                    "W4-SpecPolyglot",
                    f"Local-only VCS policy contradicts non-negated remote submit directive: {conflicting_submit!r}",
                    (
                        "Either remove/negate remote submission commands (restricting external VCS to "
                        "pending/dry-run CLs with zero auto-submit) OR explicitly switch VcsMutationPolicy "
                        "to AUTHORIZED_REMOTE_SUBMIT with clear local-Git vs remote-VCS boundaries."
                    ),
                )
            )

    # ---- KOF11: Verification Sync Gates, Release Gate & Documentation Disposition ----
    has_sync_gates = bool(
        re.search(r"(?:sync\s+gate|sync\s+barrier|per-wave\s+verification)", prose, re.IGNORECASE)
    )
    has_release_gate = bool(
        re.search(r"(?:final\s+release\s+gate|release\s+gate|gate\s+\d+\s*[—:-]\s*release)", prose, re.IGNORECASE)
    )
    has_independent_verify = bool(
        re.search(r"(?:independent\s+(?:final\s+)?(?:verif|review|audit|challenger)|acceptance\s+criteria\s+review)", prose, re.IGNORECASE)
    )
    present_docs_enums = [e for e in DocsDisposition if e.value in prose]
    if needs_parallel:
        if not (has_sync_gates and has_release_gate and has_independent_verify):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF11",
                    "W4-SpecPolyglot",
                    "Multi-wave brief must specify per-wave Sync Gates, a Final Release Gate, AND an independent verification pass.",
                    "Include explicit per-wave Sync Gates, Final Release Gate, and an independent final review against Acceptance Criteria.",
                )
            )
    elif not (has_sync_gates or has_release_gate):
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF11",
                "W4-SpecPolyglot",
                "Missing verification Sync Gate / Final Release Gate requirement.",
                "Require passing the SDD Final Release Gate and verification commands before closing.",
            )
        )
    if not present_docs_enums:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF11",
                "W4-SpecPolyglot",
                "Missing explicit Docs / ADR / AGENTS.md Disposition enum.",
                (
                    "Declare `Docs / ADR / AGENTS.md Disposition:` using one of: "
                    + ", ".join(e.value for e in DocsDisposition)
                    + "."
                ),
            )
        )
    elif len(present_docs_enums) > 1:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF11",
                "W4-SpecPolyglot",
                f"Contradictory DocsDisposition enums declared simultaneously: {[e.value for e in present_docs_enums]}",
                "Declare exactly ONE DocsDisposition enum (`UPDATE_AS_SPECIFIED`, `GENERATE_POST_CUTOVER`, or `KEEP_READ_ONLY`).",
            )
        )

    # ---- KOF12: Zero Model-Name Leakage & Zero Meta-Chatter ----
    mm = MODEL_NAME_LEAK_RE.search(prose)
    if mm:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF12",
                "W5-AgentHarness",
                f"Model name or tier branding leaked into brief: {mm.group(0)!r}",
                "Remove all model names, version tiers, and persona fluff; keep kickoff briefs model-agnostic.",
            )
        )
    mc = META_CHATTER_RE.search(prose)
    if mc:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF12",
                "W5-AgentHarness",
                f"External-LLM conversational meta-chatter detected: {mc.group(0).strip()!r}",
                "Strip meta-introductions and conversational framing; start directly with the handoff preamble or brief title.",
            )
        )

    # ---- KOF13: /agent-authoring Portability, Path Hygiene, Preamble & Leak Guard ----
    hm = HARNESS_TOOL_NAME_RE.search(prose)
    if hm:
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF13",
                "W5-AgentHarness",
                f"Hardcoded internal agent tool name found: {hm.group(0)!r}",
                "Express execution rules in portable, tool-agnostic language rather than naming internal agent tools.",
            )
        )

    # Unconditional ephemeral conversation-brain UUID ban
    if CONVERSATION_BRAIN_PATH_RE.search(raw_text):
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF13",
                "W5-AgentHarness",
                "Ephemeral conversation-brain UUID path leaked into kickoff brief.",
                "Replace ephemeral agent-brain UUID paths with workspace-relative paths (e.g., `./sdd-suite`, `docs/specs/...`).",
            )
        )

    # Unconditional personal home-path ban on Target Repository / SDD Suite Source pointer lines
    for ln_no, ln_txt in enumerate(prose_lines, start=1):
        if re.search(
            r"(?:target\s+repo(?:sitory)?|working\s+directory|sdd\s+(?:suite\s+)?source)",
            ln_txt,
            re.IGNORECASE,
        ) and HARDCODED_HOME_PATH_RE.search(ln_txt):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF13",
                    "W5-AgentHarness",
                    f"Hardcoded personal home directory path in pointer line {ln_no}.",
                    (
                        "Use workspace-relative paths (e.g., `packages/<repo>`, `docs/specs/...`, "
                        "`./repo`, `./sdd-suite`) or parameterized `$HOME/...` instead of hardcoded user home paths."
                    ),
                )
            )
            break

    # Teamwork preamble placement & canonical flag checks
    non_empty_lines = [(idx + 1, ln.strip()) for idx, ln in enumerate(lines) if ln.strip()]
    for pos, (ln_no, ln_txt) in enumerate(non_empty_lines):
        if TEAMWORK_CMD_RE.search(ln_txt) and pos > 0:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF13",
                    "W5-AgentHarness",
                    f"`/teamwork` directive found on line {ln_no} instead of leading line 1.",
                    "Place `/teamwork [SKIP-INTERVIEW]` strictly on line 1 (or omit it for standalone non-Teamwork briefs).",
                )
            )
            break
    if MALFORMED_SKIP_RE.search(prose):
        findings.append(
            Finding(
                Severity.ERROR,
                "KOF13",
                "W5-AgentHarness",
                "Malformed interview-skip flag detected (e.g., `no-interview`, `[No-interview]`, `[NO-INTERVIEW]`).",
                "Use the exact canonical uppercase bracketed `[SKIP-INTERVIEW]` flag on line 1 when skipping interviews.",
            )
        )
    for pos, (ln_no, ln_txt) in enumerate(non_empty_lines):
        if CANONICAL_SKIP_RE.search(ln_txt) and pos > 0:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF13",
                    "W5-AgentHarness",
                    f"`[SKIP-INTERVIEW]` found on line {ln_no} instead of leading line 1.",
                    "Move `[SKIP-INTERVIEW]` to line 1 so the orchestration harness parses it immediately.",
                )
            )
            break

    # Secrets (always checked)
    for sname, pat in SECRET_PATTERNS:
        if pat.search(raw_text):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "KOF13",
                    "W5-AgentHarness",
                    f"Secret pattern detected in kickoff brief: {sname}",
                    "Remove credentials/secrets immediately and reference secret managers or env vars instead.",
                )
            )

    # Public-repo sanitization check
    if public_repo:
        for lname, pat in PUBLIC_LEAK_PATTERNS:
            if lname == "CONVERSATION_BRAIN_PATH":
                continue  # Already enforced unconditionally above
            if pat.search(raw_text):
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "KOF13",
                        "W5-AgentHarness",
                        f"Public-repo internal leak detected ({lname}).",
                        "Strip internal links, bug/CL IDs, corp hosts, home paths, and personal paths for public repos.",
                    )
                )
        for em in EMAIL_RE.finditer(raw_text):
            email = em.group(0)
            domain = email.rsplit("@", 1)[-1].lower()
            if domain not in ALLOWED_PUBLIC_EMAIL_DOMAINS:
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "KOF13",
                        "W5-AgentHarness",
                        f"Non-example email detected under --public-repo: {email}",
                        "Replace real/corporate emails with neutral example addresses (e.g., maintainer@example.com).",
                    )
                )
                break

    error_count = sum(1 for f in findings if f.severity == Severity.ERROR)
    warning_count = sum(1 for f in findings if f.severity == Severity.WARNING)
    passed = (error_count == 0) and (not strict or warning_count == 0)

    return {
        "brief": str(brief_path),
        "strict": strict,
        "public_repo": public_repo,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "metrics": {
            "lines": len(lines),
            "words": word_count,
            "max_line_chars": max((len(ln) for ln in prose_lines), default=0),
        },
        "findings": [f.to_dict() for f in findings],
    }


def _render_preflight_text(res: dict[str, JsonValue]) -> str:
    if not res.get("ok"):
        return f"PREFLIGHT ERROR [{res.get('error')}]: {res.get('instruction')}\n"
    inv = res["inventory"]
    rg = res["readiness_gate"]
    es = res["execution_structure"]
    ext = res["external_dependencies"]
    gb = res["git_baseline"]
    assert isinstance(inv, dict) and isinstance(rg, dict) and isinstance(es, dict)
    assert isinstance(ext, dict) and isinstance(gb, dict)
    lines = [
        f"PREFLIGHT OK | topology={res['topology']} | docs={inv['total_docs']} | ready={rg['ready_for_live_execution']}",
        f"  suite_root: {res['suite_root']}",
        f"  master_plans: {inv['master_plans']} | parallel_plans: {inv['parallel_plans']} | specs: {len(inv['specs']) if isinstance(inv['specs'], list) else 0}",
        f"  waves: {es['waves']} | spec_ids: {es['spec_ids']} | lanes: {es['lanes']}",
        f"  locked_decisions: {rg['locked_decisions']} | unresolved_count: {rg['unresolved_count']}",
        f"  external_fallback_required: {ext['external_fallback_required']} ({ext['categories']})",
        f"  legacy_retirement_cues: {es['has_legacy_retirement_cues']} | public_repo_detected: {res['public_repo_detected']}",
    ]
    if gb.get("is_git_repo"):
        lines.append(
            f"  git: branch={gb['branch']} head={gb['head_short']} clean={gb['clean_working_tree']} "
            f"dirty={gb['dirty_file_count']} sha_drift={gb['sha_drift_detected']}"
        )
        if gb.get("dirty_files"):
            lines.append(f"  DIRTY_FILES: {gb['dirty_files']}")
        if gb.get("sha_drift_detected"):
            lines.append(f"  SHA_DRIFT_ACTION: {gb['sha_drift_instruction']}")
    elif gb.get("exists"):
        lines.append(f"  git: is_git_repo=False path={gb.get('path')}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Runs the SDD execution kickoff CLI for preflight inspection or brief validation.

    Args:
        argv: Optional. A list of command-line arguments to parse. Defaults to
            None, which reads arguments from `sys.argv`.

    Returns:
        The process exit code: 0 when ready or valid, 1 when readiness blockers
        or validation failures occur, or 2 when paths are invalid or a
        subcommand fails fatally.
    """
    parser = argparse.ArgumentParser(
        prog="sdd_kickoff_tool.py",
        description=(
            "Read-only SDD execution kickoff preflight inspector and KOF01-KOF13 validator. "
            "Valid typed policy enums: "
            f"ExecutionMode={[e.value for e in ExecutionMode]}, "
            f"AutonomyPolicy={[e.value for e in AutonomyPolicy]}, "
            f"ExternalFallbackPolicy={[e.value for e in ExternalFallbackPolicy]}, "
            f"VcsMutationPolicy={[e.value for e in VcsMutationPolicy]}, "
            f"DocsDisposition={[e.value for e in DocsDisposition]}."
        ),
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser(
        "preflight",
        help="Inspect an SDD file or suite directory and optional live repository baseline.",
    )
    p_pre.add_argument("sdd_path", help="Path to standalone SDD markdown file or SDD suite directory.")
    p_pre.add_argument("--repo", default="", help="Optional target repository root for live Git baseline probing.")
    p_pre.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON.")

    p_val = sub.add_parser(
        "validate",
        help="Validate a kickoff brief against KOF01-KOF13 (read-only).",
    )
    p_val.add_argument("brief_path", help="Path to the kickoff brief Markdown file.")
    p_val.add_argument("--suite", default="", help="Optional SDD suite directory or file for cross-verification.")
    p_val.add_argument("--repo", default="", help="Optional target repository root for live HEAD SHA parity.")
    p_val.add_argument("--strict", action="store_true", help="Fail closed on warnings as well as errors.")
    p_val.add_argument(
        "--public-repo",
        action="store_true",
        help="Enforce OSS/public-repo zero-leak sanitization checks.",
    )
    p_val.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON.")

    args = parser.parse_args(argv)
    if args.cmd == "preflight":
        repo_p = Path(args.repo).expanduser() if args.repo else None
        res = run_preflight(Path(args.sdd_path).expanduser(), repo_p)
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(_render_preflight_text(res), end="")
        if not res.get("ok"):
            return 2
        rg = res.get("readiness_gate")
        ready = isinstance(rg, dict) and bool(rg.get("ready_for_live_execution"))
        return 0 if ready else 1

    if args.cmd == "validate":
        suite_p = Path(args.suite).expanduser() if args.suite else None
        repo_p = Path(args.repo).expanduser() if args.repo else None
        res = validate_brief(
            Path(args.brief_path).expanduser(),
            suite_path=suite_p,
            repo_path=repo_p,
            strict=bool(args.strict),
            public_repo=bool(args.public_repo),
        )
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            status = "PASS" if res["passed"] else "FAIL"
            print(
                f"{status} errors={res['error_count']} warnings={res['warning_count']} brief={res['brief']}"
            )
            findings_list = res.get("findings")
            if isinstance(findings_list, list):
                for item in findings_list:
                    if isinstance(item, dict):
                        print(
                            f"  [{item['severity']}] {item['code']} ({item['wall']}): "
                            f"{item['message']} -> {item['instruction']}"
                        )
        return 0 if res["passed"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
