
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout

from test_collector import RepoFixture, git

from git_recap import __version__
from git_recap.cli import main, prepend_to_changelog
from git_recap.formatter import Palette, color_enabled, compute_stats, format_json
from git_recap.parser import parse_commits
from git_recap.collector import collect_commits


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CleanColorEnv:
    """Make color tests independent of the ambient NO_COLOR/FORCE_COLOR/TERM."""

    def setUp(self):
        super().setUp()
        self._saved_env = {k: os.environ.pop(k, None) for k in ("NO_COLOR", "FORCE_COLOR", "CLICOLOR_FORCE", "TERM")}

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()


class FormatterTests(CleanColorEnv, RepoFixture):
    def setUp(self):
        super().setUp()
        self.build_history()

    def test_changelog_sections_in_order(self):
        code, out, _ = run(["changelog", "-C", self.repo])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("## Unreleased (2026-12-01 to 2026-12-17)"))
        headings = [l for l in out.splitlines() if l.startswith("### ")]
        self.assertEqual(headings, ["### Breaking Changes", "### Features", "### Bug Fixes",
                                    "### Performance", "### Documentation", "### Chores"])
        self.assertIn("- drop python 3.8 — requires 3.9+", out)
        self.assertIn("- **cli:** add changelog command (#12)", out)
        self.assertIn("- crash on empty repo (#7)", out)
        self.assertNotIn("\033[", out)  # not a tty

    def test_changelog_options(self):
        _, out, _ = run(["changelog", "-C", self.repo, "--no-hash"])
        self.assertNotRegex(out, r"\([0-9a-f]{7}\)")
        _, out, _ = run(["changelog", "-C", self.repo, "--show-authors"])
        self.assertIn("by Bob", out)
        _, out, _ = run(["changelog", "-C", self.repo, "--title", "v0.3.0 - 2026-12-17"])
        self.assertTrue(out.startswith("## v0.3.0 - 2026-12-17"))

    def test_standup_by_day_and_author(self):
        code, out, _ = run(["standup", "-C", self.repo])
        self.assertEqual(code, 0)
        self.assertIn("## 2026-12-17 (Thu) — 1 commit", out)
        self.assertIn("[feat(cli)] add changelog command (#12) — Alice", out)
        _, out, _ = run(["standup", "-C", self.repo, "--group-by", "author"])
        self.assertIn("## Alice — 7 commits", out)
        self.assertIn("## Bob — 1 commit", out)

    def test_stats(self):
        code, out, _ = run(["stats", "-C", self.repo])
        self.assertEqual(code, 0)
        self.assertIn("Commits:        8 (1 merge, 1 breaking change)", out)
        self.assertIn("Contributors:   2", out)
        self.assertIn("## Top scopes", out)
        self.assertIn("- cli: 1 commit", out)
        self.assertIn("Busiest day:", out)

    def test_stats_computation(self):
        parsed = parse_commits(collect_commits(self.repo))
        s = compute_stats(parsed)
        self.assertEqual(s["total_commits"], 8)
        self.assertEqual(s["merge_commits"], 1)
        self.assertEqual(s["breaking_changes"], 1)
        self.assertEqual(s["files_changed"], 7)
        self.assertEqual(s["additions"], 6)  # binary file excluded
        self.assertEqual({c["name"] for c in s["contributors"]}, {"Alice", "Bob"})
        self.assertEqual(s["active_days"], 7)

    def test_json_subcommand_and_flag(self):
        for argv in (["json", "-C", self.repo], ["--json", "-C", self.repo], ["stats", "--json", "-C", self.repo]):
            with self.subTest(argv=argv):
                code, out, _ = run(argv)
                self.assertEqual(code, 0)
                data = json.loads(out)
                self.assertEqual(data["generator"], "git-recap")
                self.assertEqual(len(data["commits"]), 8)
                self.assertEqual(data["summary"]["total_commits"], 8)
                first = data["commits"][0]
                for key in ("hash", "short_hash", "author", "email", "date", "subject", "body",
                            "category", "breaking", "issues", "files", "tags"):
                    self.assertIn(key, first)
                logo = [c for c in data["commits"] if c["subject"] == "chore: add logo"][0]
                self.assertTrue(logo["files"][0]["binary"])

    def test_empty_results(self):
        code, out, _ = run(["changelog", "-C", self.repo, "--author", "Nobody"])
        self.assertEqual(code, 0)
        self.assertIn("_No commits in the selected range._", out)
        _, out, _ = run(["stats", "-C", self.repo, "--author", "Nobody"])
        self.assertIn("No commits in the selected range.", out)
        _, out, _ = run(["json", "-C", self.repo, "--author", "Nobody"])
        self.assertEqual(json.loads(out)["commits"], [])

    def test_color_forced_and_disabled(self):
        _, out, _ = run(["changelog", "-C", self.repo, "--color"])
        self.assertIn("\033[", out)
        old = os.environ.get("NO_COLOR")
        os.environ["NO_COLOR"] = "1"
        try:
            _, out, _ = run(["changelog", "-C", self.repo, "--color"])
            self.assertNotIn("\033[", out)
        finally:
            if old is None:
                os.environ.pop("NO_COLOR", None)
            else:
                os.environ["NO_COLOR"] = old
        _, out, _ = run(["changelog", "-C", self.repo, "--color", "--no-color"])
        self.assertNotIn("\033[", out)


class ColorDecisionTests(CleanColorEnv, unittest.TestCase):
    class TTY(io.StringIO):
        def isatty(self):
            return True

    def test_rules(self):
        tty = self.TTY()
        self.assertTrue(color_enabled(stream=tty, env={}))
        self.assertFalse(color_enabled(stream=io.StringIO(), env={}))
        self.assertFalse(color_enabled(stream=tty, env={"NO_COLOR": "1"}))
        self.assertFalse(color_enabled(no_color=True, force_color=True, stream=tty, env={}))
        self.assertFalse(color_enabled(force_color=True, stream=io.StringIO(), env={"NO_COLOR": "1"}))
        self.assertTrue(color_enabled(stream=io.StringIO(), env={"FORCE_COLOR": "1"}))
        self.assertFalse(color_enabled(stream=tty, env={"TERM": "dumb"}))

    def test_palette(self):
        self.assertEqual(Palette(False)("x", "bold"), "x")
        self.assertEqual(Palette(True)("x", "bold"), "\033[1mx\033[0m")


class OutputFileTests(RepoFixture):
    def setUp(self):
        super().setUp()
        self.build_history()
        self.target = os.path.join(self.tmp, "CHANGELOG.md")

    def test_output_file(self):
        code, out, err = run(["changelog", "-C", self.repo, "-o", self.target, "--color"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("Wrote changelog", err)
        with open(self.target, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("### Features", text)
        self.assertNotIn("\033[", text)

    def test_prepend_creates_file_with_title(self):
        code, _, _ = run(["changelog", "-C", self.repo, "-o", self.target, "--prepend"])
        self.assertEqual(code, 0)
        with open(self.target, encoding="utf-8") as fh:
            self.assertTrue(fh.read().startswith("# Changelog\n\n## Unreleased"))

    def test_prepend_existing(self):
        with open(self.target, "w", encoding="utf-8") as fh:
            fh.write("# Changelog\n\nAll notable changes.\n\n## [0.1.0] - 2026-12-01\n\n- old\n")
        code, _, _ = run(["changelog", "-C", self.repo, "--from-last-tag", "-o", self.target,
                          "--prepend", "--title", "[0.3.0] - 2026-12-17"])
        self.assertEqual(code, 0)
        with open(self.target, encoding="utf-8") as fh:
            text = fh.read()
        self.assertTrue(text.startswith("# Changelog\n\nAll notable changes.\n\n## [0.3.0] - 2026-12-17\n"))
        self.assertLess(text.index("## [0.3.0]"), text.index("## [0.1.0]"))
        self.assertIn("- old", text)

    def test_prepend_requires_output(self):
        code, _, err = run(["changelog", "-C", self.repo, "--prepend"])
        self.assertEqual(code, 2)
        self.assertIn("--prepend requires --output", err)

    def test_output_bad_directory(self):
        code, _, err = run(["changelog", "-C", self.repo, "-o", os.path.join(self.tmp, "nope", "x.md")])
        self.assertEqual(code, 1)
        self.assertIn("cannot write", err)

    def test_prepend_helper_without_level2(self):
        self.assertEqual(prepend_to_changelog("notes\n", "## New\n"), "notes\n\n## New\n")
        self.assertEqual(prepend_to_changelog("", "## New\n"), "# Changelog\n\n## New\n")


class CliBehaviourTests(RepoFixture):
    def setUp(self):
        super().setUp()
        self.build_history()

    def test_version(self):
        code, out, _ = run(["--version"])
        self.assertEqual(code, 0)
        self.assertIn(__version__, out)

    def test_help(self):
        code, out, _ = run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("changelog", out)
        code, out, _ = run(["standup", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--group-by", out)

    def test_default_command_is_changelog(self):
        _, out, _ = run(["-C", self.repo])
        self.assertIn("### Features", out)

    def test_filters(self):
        _, out, _ = run(["json", "-C", self.repo, "--range", "v0.1.0..v0.2.0"])
        self.assertEqual(len(json.loads(out)["commits"]), 6)
        _, out, _ = run(["json", "-C", self.repo, "--branch", "feature"])
        self.assertEqual(len(json.loads(out)["commits"]), 5)
        _, out, _ = run(["json", "-C", self.repo, "--no-merges"])
        self.assertEqual(len(json.loads(out)["commits"]), 7)
        _, out, _ = run(["json", "-C", self.repo, "-n", "2"])
        self.assertEqual(len(json.loads(out)["commits"]), 2)
        _, out, _ = run(["json", "-C", self.repo, "--path", "docs/"])
        self.assertEqual(len(json.loads(out)["commits"]), 1)
        _, out, _ = run(["json", "-C", self.repo, "--since", "2026-12-16T00:00:00+08:00"])
        self.assertEqual(len(json.loads(out)["commits"]), 2)
        _, out, _ = run(["json", "-C", self.repo, "--author", "Bob", "--author", "Alice"])
        self.assertEqual(len(json.loads(out)["commits"]), 8)

    def test_from_last_tag(self):
        _, out, _ = run(["json", "-C", self.repo, "--from-last-tag"])
        data = json.loads(out)
        self.assertEqual([c["subject"] for c in data["commits"]], ['Add dark mode | with "quotes" & pipes'])
        self.assertEqual(data["meta"]["range"], "v0.2.0..HEAD")

    def test_presets_accept(self):
        for flag in ("--today", "--yesterday", "--week", "--month"):
            with self.subTest(flag=flag):
                code, _, _ = run(["stats", "-C", self.repo, flag])
                self.assertEqual(code, 0)

    def test_errors(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        code, _, err = run(["changelog", "-C", plain])
        self.assertEqual(code, 1)
        self.assertIn("not a git repository", err)
        code, _, err = run(["changelog", "-C", self.repo, "--range", "missing..HEAD"])
        self.assertEqual(code, 1)
        code, _, err = run(["changelog", "-C", self.repo, "-n", "0"])
        self.assertEqual(code, 2)
        code, _, _ = run(["changelog", "--today", "--week"])
        self.assertEqual(code, 2)
        code, _, _ = run(["bogus-command"])
        self.assertEqual(code, 2)

    def test_module_entrypoint(self):
        import subprocess, sys
        env = dict(os.environ)
        env["PYTHONPATH"] = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
        proc = subprocess.run([sys.executable, "-m", "git_recap", "changelog", "-C", self.repo],
                              stdout=subprocess.PIPE, env=env)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(b"### Features", proc.stdout)


if __name__ == "__main__":
    unittest.main()

