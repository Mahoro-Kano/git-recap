# git-recap

[![CI](https://github.com/Mahoro-Kano/git-recap/actions/workflows/ci.yml/badge.svg)](https://github.com/Mahoro-Kano/git-recap/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**一条命令，把 Git 提交历史变成整洁的更新日志、发版说明、站会摘要和周报 —— 零依赖。**

[English](README.md)

手写发版说明很繁琐，站会内容容易忘，`git log` 的原始输出又不好读。`git-recap` 会读取提交历史，识别 [Conventional Commits](https://www.conventionalcommits.org/) 规范（没有遵循规范时也会自动猜测分类），并输出漂亮的 Markdown 或 JSON。

```console
$ git-recap changelog --from-last-tag
## Unreleased (2026-12-17)

### Features

- Add dark mode | with "quotes" & pipes (009398b)
```

## 特性

- 📦 **零依赖** —— 纯 Python 3.9+ 标准库实现，只需要系统中安装了 `git`。
- 🧭 **智能分类** —— 解析 `feat(scope): …`、`fix!: …`、`BREAKING CHANGE:` 脚注以及 `#123` 形式的 Issue/PR 引用；对不遵循规范的仓库，使用关键词启发式规则（`Add …`、`Fixed …`、`Update README` 等）进行分类。
- 📝 **四种输出格式**
  - `changelog` —— Keep-a-Changelog 风格的 Markdown，按 *Breaking Changes*、*Features*、*Bug Fixes*、*Performance*、*Documentation* 等分类分组。
  - `standup` —— 按日期或按作者分组的简洁列表，适合每日站会和周报。
  - `stats` —— 提交数、贡献者、分类、热门 scope、变更文件与行数、最忙碌的一天。
  - `json` —— 供自动化和 CI 使用的机器可读输出。
- 🔎 **灵活的筛选** —— `--since`、`--until`、`--author`、`--branch`、`--range v1.0.0..HEAD`、`--from-last-tag`、`--no-merges`、`--path`、`-n`，以及预设 `--today`、`--yesterday`、`--week`、`--month`。
- 📄 **直接写入 `CHANGELOG.md`** —— 使用 `--output`，配合 `--prepend` 可把新版本插入到已有日志的顶部。
- 🎨 **清晰的终端输出** —— ANSI 彩色输出，遵循 `NO_COLOR` 和 `--no-color`。
- 🖥️ 支持 Linux、macOS 和 Windows。

## 安装

需要 Python 3.9+ 和 Git。

```bash
# 从源码安装
git clone https://github.com/Mahoro-Kano/git-recap.git
cd git-recap
pip install .

# 或者不安装直接运行
PYTHONPATH=src python -m git_recap --help

# 或者用 pipx 直接从 GitHub 安装
pipx install git+https://github.com/Mahoro-Kano/git-recap.git
```

## 快速开始

```bash
cd your-project

git-recap changelog                  # 全部提交，按分类分组
git-recap changelog --from-last-tag  # 自最近一个 tag 以来的改动（适合生成发版说明）
git-recap standup --yesterday        # 昨天做了什么？
git-recap standup --week --group-by author
git-recap stats --month              # 本月活动统计
git-recap --json --range v1.0.0..HEAD
```

## 命令行参数

```text
usage: git-recap [-h] [-V] [-C PATH] [-r REV] [-b BRANCH] [--from-last-tag]
                 [-a PATTERN] [--no-merges] [-n N] [-p PATH] [--since DATE]
                 [--until DATE] [--today | --yesterday | --week | --month]
                 [-f {changelog,standup,stats,json}] [--json] [-o FILE]
                 [--prepend] [--title TEXT] [--group-by {day,author}]
                 [--no-hash] [--show-authors] [--no-heuristics] [--no-color | --color]
                 {changelog,standup,stats,json} ...
```

| 参数 | 说明 |
| --- | --- |
| `changelog`、`standup`、`stats`、`json` | 输出模式（默认 `changelog`）。选项可以写在子命令之前或之后。 |
| `-C, --repo PATH` | 要分析的仓库路径（默认当前目录）。 |
| `-r, --range REV` | 版本或范围，例如 `v1.0.0..HEAD`、`main..feature`。 |
| `-b, --branch BRANCH` | 从指定分支或引用读取历史。 |
| `--from-last-tag` | 只包含最近一个 tag 之后的提交。 |
| `-a, --author PATTERN` | 按作者名或邮箱筛选（可重复）。 |
| `--no-merges` | 排除合并提交。 |
| `-n, --max-count N` | 只取最新的 N 个提交。 |
| `-p, --path PATH` | 只包含修改了该路径的提交（可重复）。 |
| `--since DATE`、`--until DATE` | Git 支持的任意日期格式（`2026-12-01`、`"2 weeks ago"`）。 |
| `--today`、`--yesterday`、`--week`、`--month` | 预设：本地今天零点起 / 昨天 / 本周一零点起 / 本月一日零点起。 |
| `-f, --format FORMAT`、`--json` | 显式指定输出格式。 |
| `-o, --output FILE` | 写入文件而不是标准输出（文件中不会包含颜色）。 |
| `--prepend` | 配合 `--output`：把新内容插入到已有更新日志的第一个 `##` 标题之前。 |
| `--title TEXT` | 自定义标题，例如 `"v1.2.0 - 2026-12-17"`。 |
| `--group-by {day,author}` | `standup` 的分组方式（默认 `day`）。 |
| `--no-hash`、`--show-authors` | 调整更新日志条目的显示。 |
| `--no-heuristics` | 不猜测分类，把非规范提交归入 *Other Changes*。 |
| `--no-color`、`--color` | 关闭 / 强制 ANSI 颜色（始终遵循 `NO_COLOR`）。 |
| `-V, --version` | 显示版本号。 |

退出码：`0` 成功，`1` Git 或文件错误，`2` 参数用法错误。

### 维护 CHANGELOG.md

```bash
git-recap changelog --from-last-tag --no-merges \
  --title "[1.3.0] - $(date +%F)" \
  -o CHANGELOG.md --prepend
```

### 生成周报

```bash
git-recap standup --since "last monday" --group-by day -o weekly-report.md
```

## 输出示例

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

## GitHub Actions：自动生成发版说明

每当推送 tag 时，根据上一个 tag 之后的提交自动生成发版说明：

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

## 工作原理

1. **采集** —— 调用 `git log`，使用 ASCII 控制字符作为分隔符，因此包含竖线、引号的标题和多行正文也能可靠解析；同时通过 `--numstat` 获取文件与行数统计。
2. **解析** —— 识别 Conventional Commits、破坏性变更标记和 Issue 引用，其余提交通过启发式规则分类。
3. **渲染** —— 输出为 Markdown、纯文本或 JSON。

## 开发

```bash
git clone https://github.com/Mahoro-Kano/git-recap.git
cd git-recap
PYTHONPATH=src python -m unittest discover -s tests -v
```

测试会创建真实的临时 Git 仓库，因此需要安装 Git。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

[MIT](LICENSE) © 2026 git-recap contributors
