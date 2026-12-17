# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-17

### Added

- Collect commit history via `git log` with safe delimiters, including author, dates, refs/tags, bodies and `--numstat` file stats.
- Filters: `--since`, `--until`, `--author`, `--branch`, `--range`, `--repo`, `--no-merges`, `--path`, `--max-count`, `--from-last-tag`, and presets `--today`, `--yesterday`, `--week`, `--month`.
- Conventional Commits parser with scope, breaking-change (`!` and `BREAKING CHANGE:`) and issue/PR reference detection, plus heuristic categorisation for non-conventional repositories.
- Output formats: `changelog` (Keep-a-Changelog style), `standup` (grouped by day or author), `stats` and `json`.
- `--output` and `--prepend` to write or update `CHANGELOG.md`.
- ANSI-colored terminal output that respects `NO_COLOR` and `--no-color`.
- English and Simplified Chinese documentation, MIT license, and CI across Python 3.9–3.12.
