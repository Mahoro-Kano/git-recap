"""Command-line interface for git-recap."""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import List, Optional, Sequence

from . import __version__
from .collector import PRESETS, GitError, collect_commits, latest_tag
from .formatter import FORMATS, Palette, color_enabled, render
from .parser import parse_commits

PROG = "git-recap"


def _add_common_options(p: argparse.ArgumentParser, suppress: bool = False) -> None:
    d = argparse.SUPPRESS if suppress else None

    def default(value):
        return argparse.SUPPRESS if suppress else value

    g = p.add_argument_group("repository selection")
    g.add_argument("-C", "--repo", default=default("."), metavar="PATH",
                   help="path to the git repository (default: current directory)")
    g.add_argument("-r", "--range", dest="rev_range", default=default(None), metavar="REV",
                   help="revision or range, e.g. v1.0.0..HEAD")
    g.add_argument("-b", "--branch", default=default(None), metavar="BRANCH",
                   help="branch or ref to read history from")
    g.add_argument("--from-last-tag", action="store_true", default=default(False),
                   help="only include commits since the most recent tag")
    g.add_argument("-a", "--author", action="append", default=default(None), metavar="PATTERN",
                   help="limit to authors matching PATTERN (repeatable)")
    g.add_argument("--no-merges", action="store_true", default=default(False),
                   help="exclude merge commits")
    g.add_argument("-n", "--max-count", type=int, default=default(None), metavar="N",
                   help="limit to the N most recent commits")
    g.add_argument("-p", "--path", dest="paths", action="append", default=default(None), metavar="PATH",
                   help="only include commits touching PATH (repeatable)")

    t = p.add_argument_group("time filters")
    t.add_argument("--since", default=default(None), metavar="DATE",
                   help="commits more recent than DATE (any git date format)")
    t.add_argument("--until", default=default(None), metavar="DATE",
                   help="commits older than DATE")
    preset = t.add_mutually_exclusive_group()
    preset.add_argument("--today", dest="preset", action="store_const", const="today",
                        default=default(None), help="commits since local midnight")
    preset.add_argument("--yesterday", dest="preset", action="store_const", const="yesterday",
                        help="commits from the previous local day")
    preset.add_argument("--week", dest="preset", action="store_const", const="week",
                        help="commits since Monday of the current week")
    preset.add_argument("--month", dest="preset", action="store_const", const="month",
                        help="commits since the first day of the current month")

    o = p.add_argument_group("output")
    o.add_argument("-f", "--format", choices=FORMATS, default=default(None),
                   help="output format (defaults to the subcommand name)")
    o.add_argument("--json", dest="as_json", action="store_true", default=default(False),
                   help="shorthand for --format json")
    o.add_argument("-o", "--output", default=default(None), metavar="FILE",
                   help="write output to FILE instead of stdout")
    o.add_argument("--prepend", action="store_true", default=default(False),
                   help="with --output, insert the new section at the top of an existing changelog")
    o.add_argument("--title", default=default(None), metavar="TEXT",
                   help="custom heading, e.g. 'v1.2.0 - 2026-12-17'")
    o.add_argument("--group-by", choices=("day", "author"), default=default("day"),
                   help="standup grouping (default: day)")
    o.add_argument("--no-hash", action="store_true", default=default(False),
                   help="omit short commit hashes from changelog entries")
    o.add_argument("--show-authors", action="store_true", default=default(False),
                   help="append the author name to changelog entries")
    o.add_argument("--no-heuristics", action="store_true", default=default(False),
                   help="do not guess categories for non-conventional commits")
    color = o.add_mutually_exclusive_group()
    color.add_argument("--no-color", action="store_true", default=default(False),
                       help="disable ANSI colors")
    color.add_argument("--color", dest="force_color", action="store_true", default=default(False),
                       help="force ANSI colors even when not writing to a terminal")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Turn Git commit history into changelogs, release notes, standups and reports.",
        epilog="Examples:\n"
               "  git-recap changelog --from-last-tag\n"
               "  git-recap standup --week --group-by author\n"
               "  git-recap stats --month\n"
               "  git-recap changelog --range v1.0.0..HEAD -o CHANGELOG.md --prepend\n"
               "  git-recap --json --since '2 weeks ago'\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version="{0} {1}".format(PROG, __version__))
    _add_common_options(parser)
    sub = parser.add_subparsers(dest="command", metavar="{changelog,standup,stats,json}")
    descriptions = {
        "changelog": "Keep-a-Changelog style Markdown grouped by category",
        "standup": "concise bullet list grouped by day or author",
        "stats": "activity summary: commits, contributors, scopes, lines changed",
        "json": "machine-readable JSON for automation and CI",
    }
    for name, desc in descriptions.items():
        sp = sub.add_parser(name, help=desc, description=desc[0].upper() + desc[1:] + ".")
        _add_common_options(sp, suppress=True)
    return parser


_DEFAULTS = {
    "command": None, "repo": ".", "rev_range": None, "branch": None, "from_last_tag": False,
    "author": None, "no_merges": False, "max_count": None, "paths": None, "since": None,
    "until": None, "preset": None, "format": None, "as_json": False, "output": None,
    "prepend": False, "title": None, "group_by": "day", "no_hash": False,
    "show_authors": False, "no_heuristics": False, "no_color": False, "force_color": False,
}


def _err(msg: str) -> None:
    sys.stderr.write("{0}: error: {1}\n".format(PROG, msg))


# --------------------------------------------------------------------------- prepend
_HEADING_RE = re.compile(r"^##\s", re.MULTILINE)
_TOP_TITLE_RE = re.compile(r"^#[^#]")


def prepend_to_changelog(existing: str, new_section: str) -> str:
    """Insert *new_section* before the first level-2 heading of *existing*.

    If the file has no level-2 heading, the section is appended after the
    existing content. A leading level-1 title (e.g. ``# Changelog``) is kept.
    """
    new_section = new_section.strip("\n") + "\n"
    if not existing.strip():
        return "# Changelog\n\n" + new_section
    m = _HEADING_RE.search(existing)
    if m:
        head, tail = existing[: m.start()], existing[m.start():]
        head = head.rstrip("\n")
        return (head + "\n\n" if head else "") + new_section + "\n" + tail.lstrip("\n")
    return existing.rstrip("\n") + "\n\n" + new_section


def _write_output(path: str, text: str, prepend: bool) -> None:
    if prepend and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            existing = fh.read()
        text = prepend_to_changelog(existing, text)
    elif prepend:
        text = prepend_to_changelog("", text)
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        raise OSError("output directory does not exist: {0}".format(directory))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    args = dict(_DEFAULTS)
    args.update(vars(ns))

    if args["max_count"] is not None and args["max_count"] <= 0:
        _err("--max-count must be a positive integer")
        return 2
    if args["prepend"] and not args["output"]:
        _err("--prepend requires --output")
        return 2

    fmt = args["format"] or (args["command"] if args["command"] in FORMATS else None) or "changelog"
    if args["as_json"] or args["command"] == "json":
        if args["format"] and args["format"] != "json" and args["as_json"]:
            _err("--json conflicts with --format {0}".format(args["format"]))
            return 2
        fmt = "json"

    since, until = args["since"], args["until"]
    if args["preset"]:
        from .collector import preset_range

        p_since, p_until = preset_range(args["preset"])
        since = since or p_since
        until = until or p_until

    rev_range = args["rev_range"]
    repo = args["repo"]
    try:
        if args["from_last_tag"] and not rev_range:
            tag = latest_tag(repo, args["branch"] or "HEAD")
            if tag:
                rev_range = "{0}..{1}".format(tag, args["branch"] or "HEAD")
        commits = collect_commits(
            repo=repo,
            since=since,
            until=until,
            author=args["author"],
            branch=args["branch"],
            rev_range=rev_range,
            no_merges=args["no_merges"],
            numstat=True,
            max_count=args["max_count"],
            paths=args["paths"] or None,
        )
    except GitError as exc:
        _err(str(exc))
        return 1

    parsed = parse_commits(commits, heuristics=not args["no_heuristics"])

    to_file = bool(args["output"])
    use_color = (not to_file) and fmt != "json" and color_enabled(
        no_color=args["no_color"], force_color=args["force_color"], stream=sys.stdout
    )
    meta = {
        "repo": os.path.abspath(repo),
        "range": rev_range or args["branch"] or "HEAD",
        "since": since,
        "until": until,
    }
    text = render(
        fmt,
        parsed,
        palette=Palette(use_color),
        title=args["title"],
        group_by=args["group_by"],
        show_hash=not args["no_hash"],
        show_authors=args["show_authors"],
        meta=meta,
    )

    if to_file:
        try:
            _write_output(args["output"], text, args["prepend"])
        except OSError as exc:
            _err("cannot write {0}: {1}".format(args["output"], exc))
            return 1
        sys.stderr.write("Wrote {0} ({1}) to {2}\n".format(
            fmt, "{0} commit{1}".format(len(parsed), "" if len(parsed) == 1 else "s"), args["output"]))
        return 0

    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except BrokenPipeError:  # pragma: no cover
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except Exception:
            pass
        return 0
    except UnicodeEncodeError:  # pragma: no cover - legacy Windows consoles
        sys.stdout.buffer.write(text.encode("utf-8", "replace"))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
