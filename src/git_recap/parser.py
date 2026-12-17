"""Parse Conventional Commits and categorise commits.

Recognised Conventional Commit header::

    <type>[(scope)][!]: <description>

Breaking changes are detected from a trailing ``!`` in the header or from a
``BREAKING CHANGE:`` / ``BREAKING-CHANGE:`` footer in the body.  Commits that do
not follow the convention are categorised with keyword heuristics so that
repositories without Conventional Commits still get a useful changelog.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence

from .collector import Commit

# Category keys in display order.
CATEGORIES = (
    "breaking",
    "feat",
    "fix",
    "perf",
    "refactor",
    "docs",
    "test",
    "build",
    "ci",
    "style",
    "chore",
    "revert",
    "other",
)

CATEGORY_TITLES: Dict[str, str] = {
    "breaking": "Breaking Changes",
    "feat": "Features",
    "fix": "Bug Fixes",
    "perf": "Performance",
    "refactor": "Refactoring",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build System",
    "ci": "Continuous Integration",
    "style": "Styles",
    "chore": "Chores",
    "revert": "Reverts",
    "other": "Other Changes",
}

# Aliases some projects use for the standard types.
_TYPE_ALIASES = {
    "feature": "feat",
    "features": "feat",
    "bugfix": "fix",
    "bug": "fix",
    "hotfix": "fix",
    "fixes": "fix",
    "performance": "perf",
    "doc": "docs",
    "tests": "test",
    "testing": "test",
    "builds": "build",
    "chores": "chore",
    "reverts": "revert",
}

_HEADER_RE = re.compile(
    r"^(?P<type>[A-Za-z]+)(?:\((?P<scope>[^()]+)\))?(?P<breaking>!)?:\s+(?P<desc>.+)$"
)
_BREAKING_FOOTER_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(?P<text>.*)$", re.MULTILINE)
_REF_RE = re.compile(r"(?<![\w/])#(?P<num>\d+)\b")
_GH_REF_RE = re.compile(r"\b[\w.-]+/[\w.-]+#(?P<num>\d+)\b")
_TRAILING_PR_RE = re.compile(r"\s*\((?:#[\d]+(?:,\s*#[\d]+)*)\)\s*$")

# Heuristics for non-conventional subjects. Order matters: first match wins.
_HEURISTICS: Sequence = (
    ("revert", re.compile(r"^revert\b", re.I)),
    ("breaking", re.compile(r"\bbreaking(?:\s+change)?\b", re.I)),
    ("fix", re.compile(r"^(?:fix(?:e[sd])?|bugfix|hotfix|patch|resolv(?:e|es|ed))\b|\bfix(?:es|ed)?\s+(?:bug|issue|crash|error)", re.I)),
    ("docs", re.compile(r"^(?:docs?|documentation|readme)\b|\bupdate\s+(?:the\s+)?(?:docs?|readme)\b", re.I)),
    ("test", re.compile(r"^(?:tests?|testing)\b|\badd(?:ed)?\s+(?:unit\s+)?tests?\b", re.I)),
    ("perf", re.compile(r"^(?:perf|optimi[sz]e[sd]?|speed\s*up|improve\s+performance)\b|\bperformance\b", re.I)),
    ("refactor", re.compile(r"^(?:refactor(?:ed|ing)?|cleanup|clean\s*up|restructure|simplify|rename|move)\b", re.I)),
    ("ci", re.compile(r"^(?:ci|workflow|github\s+actions?)\b|\b(?:ci|workflow)\b.*\b(?:add|update|fix)", re.I)),
    ("build", re.compile(r"^(?:build|deps|dependencies|bump|upgrade)\b|\bbump\s+\S+\s+(?:from|to)\b", re.I)),
    ("style", re.compile(r"^(?:style|format|lint|prettier|black|whitespace)\b", re.I)),
    ("chore", re.compile(r"^(?:chore|release|version|prepare|merge|wip)\b", re.I)),
    ("feat", re.compile(r"^(?:add(?:ed|s)?|feat(?:ure)?|implement(?:ed|s)?|introduc(?:e|ed|es)|support(?:ed|s)?|allow|enable|create[sd]?|new)\b", re.I)),
    ("fix", re.compile(r"\b(?:bug|crash|regression|error)\b", re.I)),
)


@dataclass
class ParsedCommit:
    commit: Commit
    type: Optional[str]  # conventional type, None if not conventional
    scope: Optional[str]
    description: str
    category: str
    breaking: bool
    breaking_description: Optional[str]
    conventional: bool
    refs: List[str] = field(default_factory=list)

    @property
    def short_hash(self) -> str:
        return self.commit.short_hash

    @property
    def author(self) -> str:
        return self.commit.author


def extract_refs(*texts: str) -> List[str]:
    """Return unique issue/PR numbers (as strings) referenced in *texts*."""
    seen: List[str] = []
    for text in texts:
        if not text:
            continue
        for m in _REF_RE.finditer(text):
            n = m.group("num")
            if n not in seen:
                seen.append(n)
        for m in _GH_REF_RE.finditer(text):
            n = m.group("num")
            if n not in seen:
                seen.append(n)
    return seen


def heuristic_category(subject: str) -> str:
    for category, pattern in _HEURISTICS:
        if pattern.search(subject):
            return category
    return "other"


def parse_commit(commit: Commit, heuristics: bool = True) -> ParsedCommit:
    subject = commit.subject.strip()
    body = commit.body or ""
    m = _HEADER_RE.match(subject)
    footer = _BREAKING_FOOTER_RE.search(body)
    breaking_desc = footer.group("text").strip() if footer else None
    if breaking_desc == "":
        breaking_desc = None

    conventional = False
    ctype: Optional[str] = None
    scope: Optional[str] = None
    description = subject
    breaking = bool(footer)

    if m:
        raw_type = m.group("type")
        norm = _TYPE_ALIASES.get(raw_type.lower(), raw_type.lower())
        # Only treat lower/upper-case known types as conventional; "Note: x" is not.
        if norm in CATEGORY_TITLES and norm not in ("breaking", "other"):
            conventional = True
            ctype = norm
            scope = m.group("scope").strip() if m.group("scope") else None
            description = m.group("desc").strip()
            if m.group("breaking"):
                breaking = True

    if breaking:
        category = "breaking"
    elif conventional and ctype:
        category = ctype
    elif commit.is_merge and subject.lower().startswith("merge"):
        category = "chore"
    elif heuristics:
        category = heuristic_category(subject)
    else:
        category = "other"

    description = _TRAILING_PR_RE.sub("", description).strip() or description

    return ParsedCommit(
        commit=commit,
        type=ctype,
        scope=scope,
        description=description,
        category=category,
        breaking=breaking,
        breaking_description=breaking_desc if breaking else None,
        conventional=conventional,
        refs=extract_refs(subject, body),
    )


def parse_commits(commits: Iterable[Commit], heuristics: bool = True) -> List[ParsedCommit]:
    return [parse_commit(c, heuristics=heuristics) for c in commits]


def group_by_category(parsed: Iterable[ParsedCommit]) -> Dict[str, List[ParsedCommit]]:
    groups: Dict[str, List[ParsedCommit]] = {}
    for p in parsed:
        groups.setdefault(p.category, []).append(p)
    return {k: groups[k] for k in CATEGORIES if k in groups}
