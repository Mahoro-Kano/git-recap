# git-recap

[![CI](https://github.com/Mahoro-Kano/git-recap/actions/workflows/ci.yml/badge.svg)](https://github.com/Mahoro-Kano/git-recap/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Turn your Git commit history into clean changelogs, release notes, standup summaries and weekly reports — with one command and zero dependencies.**

[简体中文](README_ZH.md)

Writing release notes by hand is tedious, standup updates are easy to forget, and `git log` output is hard to read. `git-recap` reads your history, understands [Conventional Commits](https://www.conventionalcommits.org/) (and guesses categories when you don't use them), and renders polished Markdown or JSON.

```console
$ git-recap changelog --from-last-tag
## Unreleased (2026-12-17)

### Features

- Add dark mode | with "quotes" & pipes (009398b)
```

## Features

- 📦 **Zero dependencies** — pure Python 3.9+ standard library; only needs `git` on your `PATH`.
- 🧭 **Smart categorisation** — parses `feat(scope): …`, `fix!: …`, `BREAKING CHANGE:` footers and `#123` issue/PR references; falls back to keyword heuristics (`Add …`, `Fixed …`, `Update README`…) for repos without a convention.
- 📝 **Four output formats**
  - `changelog` — Keep-a-Changelog style Markdown grouped into *Breaking Changes*, *Features*, *Bug Fixes*, *Performance*, *Documentation*, and more.
  - `standup` — concise bullets grouped by day or by author, for daily standups and weekly reports.
  - `stats` — commits, contributors, categories, top scopes, files and lines changed, busiest day.
  - `json` — machine-readable output for automation and CI.
- 🔎 **Flexible filters** — `--since`, `--until`, `--author`, `--branch`, `--range v1.0.0..HEAD`, `--from-last-tag`, `--no-merges`, `--path`, `-n`, plus presets `--today`, `--yesterday`, `--week`, `--month`.
- 📄 **Write straight to `CHANGELOG.md`** with `--output`, and `--prepend` to insert the new release above existing entries.
- 🎨 **Readable terminal output** with ANSI colors that respect `NO_COLOR` and `--no-color`.
- 🖥️ Works on Linux, macOS and Windows.

## Installation

Requires Python 3.9+ and Git.

```bash
# From a clone
git clone https://github.com/Mahoro-Kano/git-recap.git
cd git-recap
pip install .

# Or run without installing
PYTHONPATH=src python -m git_recap --help

# Or with pipx straight from GitHub
pipx install git+https://github.com/Mahoro-Kano/git-recap.git
```

## Quick start

```bash
cd your-project

git-recap changelog                  # everything, grouped by category
git-recap changelog --from-last-tag  # changes since the latest tag (great for release notes)
git-recap standup --yesterday        # what did I do yesterday?
git-recap standup --week --group-by author
git-recap stats --month              # activity summary for this month
git-recap --json --range v1.0.0..HEAD
```

## CLI reference

```text
usage: git-recap [-h] [-V] [-C PATH] [-r REV] [-b BRANCH] [--from-last-tag]
                 [-a PATTERN] [--no-merges] [-n N] [-p PATH] [--since DATE]
                 [--until DATE] [--today | --yesterday | --week | --month]
                 [-f {changelog,standup,stats,json}] [--json] [-o FILE]
                 [--prepend] [--title TEXT] [--group-by {day,author}]
                 [--no-hash] [--show-authors] [--no-heuristics] [--no-color | --color]
                 {changelog,standup,stats,json} ...
```

| Option | Description |
| --- | --- |
| `changelog`, `standup`, `stats`, `json` | Output mode (default: `changelog`). Options may appear before or after the subcommand. |
| `-C, --repo PATH` | Repository to inspect (default: current directory). |
| `-r, --range REV` | Revision or range, e.g. `v1.0.0..HEAD`, `main..feature`. |
| `-b, --branch BRANCH` | Branch or ref to read history from. |
| `--from-last-tag` | Only commits since the most recent tag. |
| `-a, --author PATTERN` | Filter by author name or email (repeatable). |
| `--no-merges` | Exclude merge commits. |
| `-n, --max-count N` | Limit to the N newest commits. |
| `-p, --path PATH` | Only commits touching PATH (repeatable). |
| `--since DATE`, `--until DATE` | Any date format Git understands (`2026-12-01`, `"2 weeks ago"`). |
| `--today`, `--yesterday`, `--week`, `--month` | Presets: since local midnight / previous day / Monday of this week / first day of this month. |
| `-f, --format FORMAT`, `--json` | Choose the output format explicitly. |
| `-o, --output FILE` | Write to a file instead of stdout (never colored). |
| `--prepend` | With `--output`: insert the new section before the first `##` heading of an existing changelog. |
| `--title TEXT` | Custom heading, e.g. `"v1.2.0 - 2026-12-17"`. |
| `--group-by {day,author}` | Grouping for `standup` (default: `day`). |
| `--no-hash`, `--show-authors` | Tweak changelog entries. |
| `--no-heuristics` | Put non-conventional commits under *Other Changes* instead of guessing. |
| `--no-color`, `--color` | Disable / force ANSI colors (`NO_COLOR` is always respected). |
| `-V, --version` | Print version. |

Exit codes: `0` success, `1` Git or file error, `2` invalid usage.

### Maintaining CHANGELOG.md

```bash
git-recap changelog --from-last-tag --no-merges \
  --title "[1.3.0] - $(date +%F)" \
  -o CHANGELOG.md --prepend
```

### Weekly report

```bash
git-recap standup --since "last monday" --group-by day -o weekly-report.md
```

## Example output

```markdown
## Unreleased (2026-12-01 to 2026-12-17)

### Breaking Changes

- drop python 3.8 — requires 3.9+ (405c080)

### Features

- Add dark mode (009398b)
- **cli:** add changelog command (#12) (f817797)

### Bug Fixes

- crash on empty repo (#7) (22268b0)

### Performance

- **parser:** speed up parsing (b7d8026)
```

```markdown
# Standup summary (2026-12-14 to 2026-12-17)

## 2026-12-17 (Thu) — 1 commit

- [feature] Add dark mode — Alice (009398b)

## 2026-12-15 (Tue) — 2 commits

- [chore] Merge branch 'feature' — Alice (47581e8)
- [perf(parser)] speed up parsing — Alice (b7d8026)
```

## GitHub Actions: automatic release notes

Generate release notes from the commits since the previous tag whenever a tag is pushed:

```yaml
name: Release notes

on:
  push:
    tags: ["v*"]

permissions:
  contents: write

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install git-recap
        run: pip install git+https://github.com/Mahoro-Kano/git-recap.git
      - name: Generate release notes
        run: |
          git-recap changelog --from-last-tag --no-merges \
            --title "$GITHUB_REF_NAME" -o release-notes.md
      - name: Create GitHub Release
        env:
          GH_TOKEN: ${{ github.token }}
        run: gh release create "$GITHUB_REF_NAME" --notes-file release-notes.md --verify-tag
```

## How it works

1. **Collect** — runs `git log` with ASCII control-character delimiters, so commit subjects and multi-line bodies containing pipes or quotes parse reliably, and gathers `--numstat` for file and line counts.
2. **Parse** — recognises Conventional Commits, breaking-change markers and issue references, and categorises everything else heuristically.
3. **Render** — formats the result as Markdown, plain text or JSON.

## Development

```bash
git clone https://github.com/Mahoro-Kano/git-recap.git
cd git-recap
PYTHONPATH=src python -m unittest discover -s tests -v
```

The test suite creates real temporary Git repositories, so Git must be installed. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © 2026 git-recap contributors
