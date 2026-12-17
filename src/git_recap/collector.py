"""Collect commits from a Git repository by shelling out to ``git log``.

Output is split on ASCII control-character delimiters (record, unit and group
separators) that essentially never appear in commit messages, so subjects and
bodies containing pipes, quotes or newlines are handled safely.
"""

from __future__ import annotations

import datetime as _dt
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

RS = "\x1e"  # record separator: starts every commit record
US = "\x1f"  # unit separator: separates fields
GS = "\x1d"  # group separator: ends the commit body

_FORMAT = RS + US.join(["%H", "%h", "%an", "%ae", "%aI", "%cn", "%s", "%D", "%P", "%b"]) + GS

PRESETS = ("today", "yesterday", "week", "month")


class GitError(RuntimeError):
    """Raised when git is missing or a git command fails."""


@dataclass
class FileChange:
    path: str
    additions: Optional[int]  # None for binary files
    deletions: Optional[int]

    @property
    def binary(self) -> bool:
        return self.additions is None or self.deletions is None


@dataclass
class Commit:
    hash: str
    short_hash: str
    author: str
    email: str
    date: str  # ISO 8601 author date with UTC offset
    committer: str
    subject: str
    refs: str
    parents: List[str]
    body: str
    files: List[FileChange] = field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1

    @property
    def datetime(self) -> _dt.datetime:
        return _dt.datetime.fromisoformat(self.date)

    @property
    def day(self) -> str:
        return self.datetime.date().isoformat()

    @property
    def tags(self) -> List[str]:
        tags = []
        for ref in self.refs.split(","):
            ref = ref.strip()
            if ref.startswith("tag: "):
                tags.append(ref[5:])
        return tags

    @property
    def additions(self) -> int:
        return sum(f.additions or 0 for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.deletions or 0 for f in self.files)


def preset_range(
    preset: str, now: Optional[_dt.datetime] = None
) -> Tuple[Optional[str], Optional[str]]:
    """Return ``(since, until)`` ISO timestamps for a preset, in local time.

    ``today`` starts at local midnight; ``yesterday`` covers the previous local
    day; ``week`` starts on Monday of the current week; ``month`` starts on the
    first day of the current month.
    """
    now = now or _dt.datetime.now().astimezone()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if preset == "today":
        return midnight.isoformat(), None
    if preset == "yesterday":
        return (midnight - _dt.timedelta(days=1)).isoformat(), midnight.isoformat()
    if preset == "week":
        start = midnight - _dt.timedelta(days=midnight.weekday())
        return start.isoformat(), None
    if preset == "month":
        return midnight.replace(day=1).isoformat(), None
    raise ValueError("unknown preset: {0}".format(preset))


def _run_git(repo: str, args: Sequence[str]) -> str:
    if shutil.which("git") is None:
        raise GitError("git executable not found on PATH")
    if not os.path.isdir(repo):
        raise GitError("repository path does not exist: {0}".format(repo))
    env = dict(os.environ)
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    try:
        proc = subprocess.run(
            ["git", "-C", repo, "-c", "core.quotepath=false", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except OSError as exc:  # pragma: no cover
        raise GitError(str(exc)) from exc
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        raise GitError(msg or "git exited with status {0}".format(proc.returncode))
    return proc.stdout.decode("utf-8", "replace")


def is_git_repo(repo: str = ".") -> bool:
    try:
        out = _run_git(repo, ["rev-parse", "--is-inside-work-tree", "--is-bare-repository"])
    except GitError:
        return False
    return any(line.strip() == "true" for line in out.splitlines())


def has_commits(repo: str = ".") -> bool:
    try:
        _run_git(repo, ["rev-parse", "--verify", "--quiet", "HEAD"])
        return True
    except GitError:
        return False


def latest_tag(repo: str = ".", ref: str = "HEAD") -> Optional[str]:
    """Most recent tag reachable from *ref*, ignoring a tag pointing at *ref* itself.

    Returns None when the repository has no tags.
    """
    try:
        tag = _run_git(repo, ["describe", "--tags", "--abbrev=0", ref + "^"]).strip()
        if tag:
            return tag
    except GitError:
        pass
    try:
        return _run_git(repo, ["describe", "--tags", "--abbrev=0", ref]).strip() or None
    except GitError:
        return None


def _check_rev(rev: str) -> List[str]:
    parts = rev.split()
    for part in parts:
        if part.startswith("-"):
            raise GitError("invalid revision (must not start with '-'): {0}".format(part))
    return parts


def build_log_args(
    since: Optional[str] = None,
    until: Optional[str] = None,
    author: Optional[Sequence[str]] = None,
    rev: Optional[str] = None,
    no_merges: bool = False,
    numstat: bool = False,
    max_count: Optional[int] = None,
    paths: Optional[Sequence[str]] = None,
) -> List[str]:
    args = ["log", "--format=" + _FORMAT, "--date=iso-strict"]
    if numstat:
        args.append("--numstat")
    if since:
        args.append("--since=" + since)
    if until:
        args.append("--until=" + until)
    for a in author or []:
        args.append("--author=" + a)
    if no_merges:
        args.append("--no-merges")
    if max_count:
        args.append("--max-count={0}".format(int(max_count)))
    if rev:
        args.extend(_check_rev(rev))
    if paths:
        args.append("--")
        args.extend(paths)
    return args


def _parse_num(value: str) -> Optional[int]:
    return None if value == "-" else int(value)


def parse_log_output(output: str) -> List[Commit]:
    commits: List[Commit] = []
    for record in output.split(RS)[1:]:
        if GS in record:
            head, tail = record.split(GS, 1)
        else:  # pragma: no cover - defensive
            head, tail = record, ""
        parts = head.split(US)
        if len(parts) < 10:
            continue
        h, sh, an, ae, date, cn, subject, refs, parents, body = parts[:10]
        commit = Commit(
            hash=h,
            short_hash=sh,
            author=an,
            email=ae,
            date=date,
            committer=cn,
            subject=subject,
            refs=refs,
            parents=parents.split() if parents.strip() else [],
            body=body.strip("\n"),
        )
        for line in tail.splitlines():
            if not line.strip():
                continue
            cols = line.split("\t")
            if len(cols) < 3:
                continue
            path = "\t".join(cols[2:])
            try:
                commit.files.append(FileChange(path, _parse_num(cols[0]), _parse_num(cols[1])))
            except ValueError:  # pragma: no cover - defensive
                continue
        commits.append(commit)
    return commits


def collect_commits(
    repo: str = ".",
    since: Optional[str] = None,
    until: Optional[str] = None,
    author: Optional[Sequence[str]] = None,
    branch: Optional[str] = None,
    rev_range: Optional[str] = None,
    no_merges: bool = False,
    numstat: bool = True,
    max_count: Optional[int] = None,
    paths: Optional[Sequence[str]] = None,
) -> List[Commit]:
    """Collect commits from *repo*.

    ``rev_range`` (e.g. ``v1.0.0..HEAD``) takes precedence over ``branch``.
    A repository without commits yields an empty list.
    """
    if not is_git_repo(repo):
        raise GitError("not a git repository: {0}".format(repo))
    rev = rev_range or branch
    if rev is None and not has_commits(repo):
        return []
    args = build_log_args(since, until, author, rev, no_merges, numstat, max_count, paths)
    return parse_log_output(_run_git(repo, args))
