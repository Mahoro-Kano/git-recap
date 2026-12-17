
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from git_recap.collector import (
    Commit,
    GitError,
    collect_commits,
    is_git_repo,
    latest_tag,
    parse_log_output,
    preset_range,
)


def git(repo, *args, env=None, check=True):
    e = dict(os.environ)
    e.update({
        "GIT_AUTHOR_NAME": "Alice", "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice", "GIT_COMMITTER_EMAIL": "alice@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
    })
    if env:
        e.update(env)
    return subprocess.run(["git", "-C", repo, *args], check=check, env=e,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class RepoFixture(unittest.TestCase):
    """Creates a real temporary git repository with a known history."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="git-recap-test-")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "Alice")
        git(self.repo, "config", "user.email", "alice@example.com")
        git(self.repo, "config", "commit.gpgsign", "false")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit(self, path, content, message, date, body=None, author=None, email=None, mode="a"):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full) or self.repo, exist_ok=True)
        if isinstance(content, bytes):
            with open(full, "wb") as fh:
                fh.write(content)
        else:
            with open(full, mode, encoding="utf-8") as fh:
                fh.write(content)
        git(self.repo, "add", "-A")
        args = ["commit", "-q", "--allow-empty", "-m", message]
        if body:
            args += ["-m", body]
        env = {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        if author:
            env["GIT_AUTHOR_NAME"] = author
            env["GIT_COMMITTER_NAME"] = author
        if email:
            env["GIT_AUTHOR_EMAIL"] = email
            env["GIT_COMMITTER_EMAIL"] = email
        git(self.repo, *args, env=env)

    def build_history(self):
        self.commit("a.txt", "one\n", "feat(cli): add changelog command (#12)", "2026-12-01T10:00:00+08:00")
        git(self.repo, "tag", "v0.1.0")
        self.commit("b.txt", "two\n", "fix: crash on empty repo", "2026-12-10T10:00:00+08:00",
                    body="Steps to reproduce.\n\nFixes #7")
        self.commit("c.txt", "three\n", "feat!: drop python 3.8", "2026-12-12T10:00:00+08:00",
                    body="BREAKING CHANGE: requires 3.9+")
        self.commit("docs/readme.md", "docs\n", "Update README docs", "2026-12-14T10:00:00+08:00",
                    author="Bob", email="bob@example.com")
        git(self.repo, "checkout", "-q", "-b", "feature")
        self.commit("e.txt", "five\n", "perf(parser): speed up parsing", "2026-12-15T10:00:00+08:00")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--no-ff", "feature", "-m", "Merge branch 'feature'",
            env={"GIT_AUTHOR_DATE": "2026-12-15T12:00:00+08:00", "GIT_COMMITTER_DATE": "2026-12-15T12:00:00+08:00"})
        self.commit("logo.bin", b"\x00\x01\x02binary", "chore: add logo", "2026-12-16T10:00:00+08:00")
        git(self.repo, "tag", "v0.2.0")
        self.commit("g.txt", "seven\n", "Add dark mode | with \"quotes\" & pipes", "2026-12-17T09:00:00+08:00")


class CollectorTests(RepoFixture):
    def test_collect_all_fields(self):
        self.build_history()
        commits = collect_commits(self.repo)
        self.assertEqual(len(commits), 8)
        newest = commits[0]
        self.assertEqual(newest.subject, 'Add dark mode | with "quotes" & pipes')
        self.assertEqual(len(newest.hash), 40)
        self.assertTrue(newest.hash.startswith(newest.short_hash))
        self.assertEqual(newest.author, "Alice")
        self.assertEqual(newest.email, "alice@example.com")
        self.assertEqual(newest.date, "2026-12-17T09:00:00+08:00")
        self.assertEqual(newest.day, "2026-12-17")
        self.assertIn("HEAD -> main", newest.refs)
        self.assertEqual([f.path for f in newest.files], ["g.txt"])
        self.assertEqual(newest.additions, 1)

    def test_body_refs_and_tags(self):
        self.build_history()
        commits = {c.subject: c for c in collect_commits(self.repo)}
        fix = commits["fix: crash on empty repo"]
        self.assertIn("Fixes #7", fix.body)
        self.assertEqual(commits["chore: add logo"].tags, ["v0.2.0"])
        self.assertEqual(commits["feat(cli): add changelog command (#12)"].tags, ["v0.1.0"])
        self.assertEqual(commits["feat(cli): add changelog command (#12)"].parents, [])

    def test_merge_detection_and_no_merges(self):
        self.build_history()
        merges = [c for c in collect_commits(self.repo) if c.is_merge]
        self.assertEqual([m.subject for m in merges], ["Merge branch 'feature'"])
        self.assertEqual(len(merges[0].parents), 2)
        self.assertEqual(len(collect_commits(self.repo, no_merges=True)), 7)

    def test_binary_numstat(self):
        self.build_history()
        commits = {c.subject: c for c in collect_commits(self.repo)}
        logo = commits["chore: add logo"].files[0]
        self.assertTrue(logo.binary)
        self.assertIsNone(logo.additions)
        self.assertEqual(commits["chore: add logo"].additions, 0)

    def test_without_numstat(self):
        self.build_history()
        commits = collect_commits(self.repo, numstat=False)
        self.assertEqual(len(commits), 8)
        self.assertEqual(commits[0].files, [])

    def test_range(self):
        self.build_history()
        subjects = [c.subject for c in collect_commits(self.repo, rev_range="v0.1.0..v0.2.0")]
        self.assertNotIn("feat(cli): add changelog command (#12)", subjects)
        self.assertNotIn('Add dark mode | with "quotes" & pipes', subjects)
        self.assertIn("fix: crash on empty repo", subjects)
        self.assertEqual(len(subjects), 6)

    def test_branch(self):
        self.build_history()
        subjects = [c.subject for c in collect_commits(self.repo, branch="feature")]
        self.assertIn("perf(parser): speed up parsing", subjects)
        self.assertNotIn("Merge branch 'feature'", subjects)
        self.assertEqual(len(subjects), 5)

    def test_author_filter(self):
        self.build_history()
        commits = collect_commits(self.repo, author=["Bob"])
        self.assertEqual([c.subject for c in commits], ["Update README docs"])
        commits = collect_commits(self.repo, author=["bob@example.com"])
        self.assertEqual(len(commits), 1)

    def test_since_until(self):
        self.build_history()
        commits = collect_commits(self.repo, since="2026-12-11T00:00:00+08:00", until="2026-12-14T23:59:59+08:00")
        self.assertEqual(sorted(c.subject for c in commits), ["Update README docs", "feat!: drop python 3.8"])

    def test_max_count_and_paths(self):
        self.build_history()
        self.assertEqual(len(collect_commits(self.repo, max_count=3)), 3)
        commits = collect_commits(self.repo, paths=["docs/"])
        self.assertEqual([c.subject for c in commits], ["Update README docs"])

    def test_multiline_body_with_special_characters(self):
        msg_body = "Line 1 | pipe\nLine 2: colon\n\nRefs: #1, #2"
        self.commit("x.txt", "x\n", "feat: tricky | subject", "2026-12-01T10:00:00+08:00", body=msg_body)
        c = collect_commits(self.repo)[0]
        self.assertEqual(c.subject, "feat: tricky | subject")
        self.assertEqual(c.body, msg_body)

    def test_empty_repo(self):
        self.assertTrue(is_git_repo(self.repo))
        self.assertEqual(collect_commits(self.repo), [])

    def test_not_a_repo(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        self.assertFalse(is_git_repo(plain))
        with self.assertRaises(GitError):
            collect_commits(plain)
        with self.assertRaises(GitError):
            collect_commits(os.path.join(self.tmp, "missing"))

    def test_bad_revision(self):
        self.build_history()
        with self.assertRaises(GitError):
            collect_commits(self.repo, rev_range="nope..HEAD")
        with self.assertRaises(GitError):
            collect_commits(self.repo, rev_range="--output=/tmp/x")

    def test_latest_tag(self):
        self.assertIsNone(latest_tag(self.repo))
        self.build_history()
        self.assertEqual(latest_tag(self.repo), "v0.2.0")

    def test_latest_tag_when_head_is_tagged(self):
        self.build_history()
        git(self.repo, "tag", "v0.3.0")
        self.assertEqual(latest_tag(self.repo), "v0.2.0")

    def test_parse_log_output_ignores_garbage(self):
        self.assertEqual(parse_log_output(""), [])
        self.assertEqual(parse_log_output("\x1eshort\x1frecord"), [])


class PresetTests(unittest.TestCase):
    # Thursday 2026-12-17 15:30 local
    now = dt.datetime(2026, 12, 17, 15, 30, tzinfo=dt.timezone(dt.timedelta(hours=8)))

    def test_today(self):
        self.assertEqual(preset_range("today", self.now), ("2026-12-17T00:00:00+08:00", None))

    def test_yesterday(self):
        self.assertEqual(preset_range("yesterday", self.now),
                         ("2026-12-16T00:00:00+08:00", "2026-12-17T00:00:00+08:00"))

    def test_week_starts_monday(self):
        self.assertEqual(preset_range("week", self.now)[0], "2026-12-14T00:00:00+08:00")

    def test_month(self):
        self.assertEqual(preset_range("month", self.now)[0], "2026-12-01T00:00:00+08:00")

    def test_unknown(self):
        with self.assertRaises(ValueError):
            preset_range("year", self.now)


if __name__ == "__main__":
    unittest.main()

