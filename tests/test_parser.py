
import unittest

from git_recap.collector import Commit
from git_recap.parser import extract_refs, group_by_category, heuristic_category, parse_commit, parse_commits


def mk(subject, body="", parents=("p1",), author="Alice"):
    return Commit(
        hash="a" * 40, short_hash="aaaaaaa", author=author, email="a@example.com",
        date="2026-12-17T09:00:00+08:00", committer=author, subject=subject, refs="",
        parents=list(parents), body=body,
    )


class ConventionalTests(unittest.TestCase):
    def test_simple_feat(self):
        p = parse_commit(mk("feat: add login"))
        self.assertTrue(p.conventional)
        self.assertEqual((p.type, p.scope, p.description, p.category), ("feat", None, "add login", "feat"))

    def test_scope(self):
        p = parse_commit(mk("fix(api/v2): handle timeout"))
        self.assertEqual(p.scope, "api/v2")
        self.assertEqual(p.category, "fix")

    def test_bang_breaking(self):
        p = parse_commit(mk("feat!: remove legacy flag"))
        self.assertTrue(p.breaking)
        self.assertEqual(p.category, "breaking")
        self.assertEqual(p.type, "feat")

    def test_scoped_bang_breaking(self):
        p = parse_commit(mk("refactor(core)!: rewrite scheduler"))
        self.assertTrue(p.breaking)
        self.assertEqual(p.scope, "core")

    def test_breaking_footer(self):
        p = parse_commit(mk("feat: new config format", "Details.\n\nBREAKING CHANGE: old configs are ignored"))
        self.assertTrue(p.breaking)
        self.assertEqual(p.breaking_description, "old configs are ignored")
        self.assertEqual(p.category, "breaking")

    def test_breaking_hyphen_footer(self):
        p = parse_commit(mk("fix: x", "BREAKING-CHANGE: y"))
        self.assertTrue(p.breaking)

    def test_all_types(self):
        for t in ("feat", "fix", "perf", "refactor", "docs", "test", "ci", "chore", "build", "style", "revert"):
            with self.subTest(t=t):
                p = parse_commit(mk(t + ": something"))
                self.assertTrue(p.conventional)
                self.assertEqual(p.category, t)

    def test_aliases_and_case(self):
        self.assertEqual(parse_commit(mk("Feature: x")).category, "feat")
        self.assertEqual(parse_commit(mk("FEAT(ui): x")).category, "feat")
        self.assertEqual(parse_commit(mk("bugfix: x")).category, "fix")

    def test_non_type_colon_is_not_conventional(self):
        p = parse_commit(mk("Note: remember to update"))
        self.assertFalse(p.conventional)
        p = parse_commit(mk("WIP: stuff"))
        self.assertFalse(p.conventional)

    def test_trailing_pr_number_removed_from_description(self):
        p = parse_commit(mk("feat(cli): add flag (#42)"))
        self.assertEqual(p.description, "add flag")
        self.assertEqual(p.refs, ["42"])


class RefTests(unittest.TestCase):
    def test_refs_subject_and_body(self):
        p = parse_commit(mk("fix: crash (#12)", "Closes #13 and #12. See owner/repo#99"))
        self.assertEqual(p.refs, ["12", "13", "99"])

    def test_no_false_positive_on_colors_or_anchors(self):
        self.assertEqual(extract_refs("use color #fff and page/#top"), [])

    def test_extract_unique(self):
        self.assertEqual(extract_refs("#1 #2", "#2 #3"), ["1", "2", "3"])


class HeuristicTests(unittest.TestCase):
    cases = {
        "Add dark mode": "feat",
        "Implement caching layer": "feat",
        "Fixed crash on startup": "fix",
        "Fix bug in parser": "fix",
        "Update README": "docs",
        "Add unit tests for collector": "test",
        "Optimize diff parsing": "perf",
        "Refactor collector module": "refactor",
        "Bump requests from 2.0 to 2.1": "build",
        "Revert \"feat: x\"": "revert",
        "Release 1.2.0": "chore",
        "Totally unrelated message": "other",
    }

    def test_heuristics(self):
        for subject, expected in self.cases.items():
            with self.subTest(subject=subject):
                self.assertEqual(heuristic_category(subject), expected)

    def test_heuristics_disabled(self):
        p = parse_commit(mk("Add dark mode"), heuristics=False)
        self.assertEqual(p.category, "other")

    def test_merge_commit_is_chore(self):
        p = parse_commit(mk("Merge branch 'feature'", parents=("a", "b")))
        self.assertEqual(p.category, "chore")

    def test_breaking_keyword(self):
        self.assertEqual(parse_commit(mk("Introduce breaking change to API")).category, "breaking")


class GroupingTests(unittest.TestCase):
    def test_group_order(self):
        parsed = parse_commits([mk("chore: a"), mk("fix: b"), mk("feat!: c"), mk("feat: d"), mk("docs: e")])
        groups = group_by_category(parsed)
        self.assertEqual(list(groups), ["breaking", "feat", "fix", "docs", "chore"])
        self.assertEqual(len(groups["feat"]), 1)


if __name__ == "__main__":
    unittest.main()

