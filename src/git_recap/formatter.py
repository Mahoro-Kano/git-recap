"""Render parsed commits as changelog, standup, stats or JSON."""

from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from collections import Counter, OrderedDict
from typing import Dict, Iterable, List, Optional, Sequence

from .parser import CATEGORY_TITLES, ParsedCommit, group_by_category

FORMATS = ("changelog", "standup", "stats", "json")

_COLORS = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
}

_CATEGORY_COLORS = {
    "breaking": "red",
    "feat": "green",
    "fix": "yellow",
    "perf": "magenta",
    "refactor": "cyan",
    "docs": "blue",
}


class Palette:
    """Tiny ANSI helper. Disabled output passes text through unchanged."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def __call__(self, text: str, *styles: str) -> str:
        if not self.enabled or not styles:
            return text
        prefix = "".join(_COLORS[s] for s in styles if s in _COLORS)
        return prefix + text + _COLORS["reset"]


def color_enabled(
    no_color: bool = False,
    force_color: bool = False,
    stream=None,
    env: Optional[Dict[str, str]] = None,
) -> bool:
    """Decide whether to emit ANSI colors.

    Priority: ``--no-color`` > ``NO_COLOR`` > ``--color`` > ``FORCE_COLOR``/``CLICOLOR_FORCE``
    > whether the stream is a terminal. ``TERM=dumb`` disables color.
    """
    env = os.environ if env is None else env
    if no_color:
        return False
    if env.get("NO_COLOR"):
        return False
    if force_color:
        return True
    if env.get("FORCE_COLOR", "") not in ("", "0") or env.get("CLICOLOR_FORCE", "0") not in ("", "0"):
        return True
    if env.get("TERM") == "dumb":
        return False
    stream = stream if stream is not None else sys.stdout
    try:
        return bool(stream.isatty())
    except Exception:  # pragma: no cover
        return False


def _plural(n: int, word: str) -> str:
    return "{0} {1}{2}".format(n, word, "" if n == 1 else "s")


def _refs_suffix(p: ParsedCommit) -> str:
    return " (" + ", ".join("#" + r for r in p.refs) + ")" if p.refs else ""


def _scope_prefix(p: ParsedCommit) -> str:
    return "**{0}:** ".format(p.scope) if p.scope else ""


def date_span(parsed: Sequence[ParsedCommit]) -> str:
    if not parsed:
        return ""
    days = sorted(p.commit.day for p in parsed)
    return days[0] if days[0] == days[-1] else "{0} to {1}".format(days[0], days[-1])


# --------------------------------------------------------------------------- changelog
def format_changelog(
    parsed: Sequence[ParsedCommit],
    title: Optional[str] = None,
    show_hash: bool = True,
    show_authors: bool = False,
    palette: Optional[Palette] = None,
    heading_level: int = 2,
) -> str:
    pal = palette or Palette(False)
    h = "#" * heading_level
    lines: List[str] = []
    if title is None:
        title = "Unreleased"
        span = date_span(parsed)
        if span:
            title += " (" + span + ")"
    lines.append(pal("{0} {1}".format(h, title), "bold", "cyan"))
    lines.append("")
    if not parsed:
        lines.append("_No commits in the selected range._")
        lines.append("")
        return "\n".join(lines)

    for category, items in group_by_category(parsed).items():
        color = _CATEGORY_COLORS.get(category, "blue")
        lines.append(pal("{0}# {1}".format(h, CATEGORY_TITLES[category]), "bold", color))
        lines.append("")
        for p in items:
            text = p.description
            if category == "breaking" and p.breaking_description:
                text = "{0} — {1}".format(text, p.breaking_description)
            entry = "- " + _scope_prefix(p) + text + _refs_suffix(p)
            if show_authors:
                entry += " by " + p.author
            if show_hash:
                entry += " " + pal("(" + p.short_hash + ")", "dim")
            lines.append(entry)
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- standup
def format_standup(
    parsed: Sequence[ParsedCommit],
    group_by: str = "day",
    palette: Optional[Palette] = None,
    title: Optional[str] = None,
) -> str:
    pal = palette or Palette(False)
    lines: List[str] = []
    head = title or "Standup summary"
    span = date_span(parsed)
    lines.append(pal("# " + head + (" (" + span + ")" if span else ""), "bold", "cyan"))
    lines.append("")
    if not parsed:
        lines.append("_No commits in the selected range._")
        lines.append("")
        return "\n".join(lines)

    groups: "OrderedDict[str, List[ParsedCommit]]" = OrderedDict()
    if group_by == "author":
        for p in sorted(parsed, key=lambda x: x.author.lower()):
            groups.setdefault(p.author, []).append(p)
    else:
        for p in sorted(parsed, key=lambda x: x.commit.datetime, reverse=True):
            groups.setdefault(p.commit.day, []).append(p)

    for key, items in groups.items():
        label = key
        if group_by != "author":
            label = "{0} ({1})".format(key, _dt.date.fromisoformat(key).strftime("%a"))
        lines.append(pal("## {0} — {1}".format(label, _plural(len(items), "commit")), "bold", "blue"))
        lines.append("")
        for p in items:
            if p.conventional and p.type:
                tag = p.type + ("(" + p.scope + ")" if p.scope else "") + ("!" if p.breaking else "")
            else:
                tag = CATEGORY_TITLES.get(p.category, p.category).rstrip("s").lower()
            who = p.commit.day if group_by == "author" else p.author
            lines.append(
                "- [{0}] {1}{2} — {3} {4}".format(
                    tag, p.description, _refs_suffix(p), who, pal("(" + p.short_hash + ")", "dim")
                )
            )
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- stats
def compute_stats(parsed: Sequence[ParsedCommit]) -> Dict:
    authors: Counter = Counter()
    emails: Dict[str, str] = {}
    scopes: Counter = Counter()
    categories: Counter = Counter()
    days: Counter = Counter()
    files: Counter = Counter()
    additions = deletions = merges = breaking = 0
    for p in parsed:
        c = p.commit
        authors[c.author] += 1
        emails.setdefault(c.author, c.email)
        if p.scope:
            scopes[p.scope] += 1
        categories[p.category] += 1
        days[c.day] += 1
        merges += int(c.is_merge)
        breaking += int(p.breaking)
        additions += c.additions
        deletions += c.deletions
        for f in c.files:
            files[f.path] += 1
    busiest = None
    if days:
        day, count = sorted(days.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        busiest = {"day": day, "commits": count}
    return {
        "total_commits": len(parsed),
        "merge_commits": merges,
        "breaking_changes": breaking,
        "contributors": [
            {"name": name, "email": emails[name], "commits": n}
            for name, n in sorted(authors.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        ],
        "categories": {k: categories[k] for k in CATEGORY_TITLES if k in categories},
        "top_scopes": [{"scope": s, "commits": n} for s, n in scopes.most_common(10)],
        "files_changed": len(files),
        "top_files": [{"path": f, "changes": n} for f, n in files.most_common(10)],
        "additions": additions,
        "deletions": deletions,
        "busiest_day": busiest,
        "first_day": min(days) if days else None,
        "last_day": max(days) if days else None,
        "active_days": len(days),
    }


def _bar(n: int, total: int, width: int = 20) -> str:
    if total <= 0:
        return ""
    filled = max(1, round(width * n / total)) if n else 0
    return "█" * filled


def format_stats(
    parsed: Sequence[ParsedCommit],
    palette: Optional[Palette] = None,
    title: Optional[str] = None,
) -> str:
    pal = palette or Palette(False)
    s = compute_stats(parsed)
    lines: List[str] = []
    span = date_span(parsed)
    lines.append(pal("# " + (title or "Activity summary") + (" (" + span + ")" if span else ""), "bold", "cyan"))
    lines.append("")
    if not parsed:
        lines.append("No commits in the selected range.")
        lines.append("")
        return "\n".join(lines)
    lines.append("Commits:        {0} ({1}, {2})".format(
        s["total_commits"], _plural(s["merge_commits"], "merge"), _plural(s["breaking_changes"], "breaking change")))
    lines.append("Contributors:   {0}".format(len(s["contributors"])))
    lines.append("Active days:    {0}".format(s["active_days"]))
    lines.append("Files changed:  {0}".format(s["files_changed"]))
    lines.append("Lines:          {0} / {1}".format(
        pal("+{0}".format(s["additions"]), "green"), pal("-{0}".format(s["deletions"]), "red")))
    if s["busiest_day"]:
        lines.append("Busiest day:    {0} ({1})".format(
            s["busiest_day"]["day"], _plural(s["busiest_day"]["commits"], "commit")))
    lines.append("")

    lines.append(pal("## Contributors", "bold", "blue"))
    lines.append("")
    for a in s["contributors"]:
        lines.append("- {0} <{1}>: {2}".format(a["name"], a["email"], _plural(a["commits"], "commit")))
    lines.append("")

    lines.append(pal("## Categories", "bold", "blue"))
    lines.append("")
    total = s["total_commits"]
    for k, n in s["categories"].items():
        lines.append("- {0}: {1} {2}".format(CATEGORY_TITLES[k], n, pal(_bar(n, total), "green")))
    lines.append("")

    if s["top_scopes"]:
        lines.append(pal("## Top scopes", "bold", "blue"))
        lines.append("")
        for sc in s["top_scopes"]:
            lines.append("- {0}: {1}".format(sc["scope"], _plural(sc["commits"], "commit")))
        lines.append("")

    if s["top_files"]:
        lines.append(pal("## Most changed files", "bold", "blue"))
        lines.append("")
        for f in s["top_files"]:
            lines.append("- {0}: {1}".format(f["path"], _plural(f["changes"], "commit")))
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- json
def commit_to_dict(p: ParsedCommit) -> Dict:
    c = p.commit
    return {
        "hash": c.hash,
        "short_hash": c.short_hash,
        "author": c.author,
        "email": c.email,
        "date": c.date,
        "subject": c.subject,
        "body": c.body,
        "refs": c.refs,
        "tags": c.tags,
        "parents": c.parents,
        "is_merge": c.is_merge,
        "conventional": p.conventional,
        "type": p.type,
        "scope": p.scope,
        "description": p.description,
        "category": p.category,
        "breaking": p.breaking,
        "breaking_description": p.breaking_description,
        "issues": ["#" + r for r in p.refs],
        "files": [
            {"path": f.path, "additions": f.additions, "deletions": f.deletions, "binary": f.binary}
            for f in c.files
        ],
        "additions": c.additions,
        "deletions": c.deletions,
    }


def format_json(parsed: Sequence[ParsedCommit], meta: Optional[Dict] = None, indent: int = 2) -> str:
    payload = {
        "generator": "git-recap",
        "meta": meta or {},
        "summary": compute_stats(parsed),
        "commits": [commit_to_dict(p) for p in parsed],
    }
    return json.dumps(payload, indent=indent, ensure_ascii=False) + "\n"


def render(
    fmt: str,
    parsed: Sequence[ParsedCommit],
    palette: Optional[Palette] = None,
    title: Optional[str] = None,
    group_by: str = "day",
    show_hash: bool = True,
    show_authors: bool = False,
    meta: Optional[Dict] = None,
) -> str:
    if fmt == "changelog":
        return format_changelog(parsed, title=title, show_hash=show_hash, show_authors=show_authors, palette=palette)
    if fmt == "standup":
        return format_standup(parsed, group_by=group_by, palette=palette, title=title)
    if fmt == "stats":
        return format_stats(parsed, palette=palette, title=title)
    if fmt == "json":
        return format_json(parsed, meta=meta)
    raise ValueError("unknown format: {0}".format(fmt))
