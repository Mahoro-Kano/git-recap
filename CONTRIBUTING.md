# Contributing to git-recap

Thanks for your interest in improving git-recap! Contributions of all kinds are welcome: bug reports, docs, tests and code.

## Getting started

```bash
git clone https://github.com/Mahoro-Kano/git-recap.git
cd git-recap
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
```

git-recap has **no runtime dependencies** and targets Python 3.9+. Please don't add third-party runtime dependencies.

## Running the tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The suite creates real temporary Git repositories, so make sure `git` is installed. Please add tests for any bug fix or feature.

## Guidelines

- Keep the code compatible with Python 3.9 (avoid syntax or stdlib features added later).
- Follow PEP 8 and keep functions small and documented.
- Update `README.md`, `README_ZH.md` and `CHANGELOG.md` when behavior changes.
- Use clear commit messages; Conventional Commits (`feat:`, `fix:`, …) are appreciated — git-recap can summarize them nicely!

## Pull requests

1. Fork the repository and create a branch: `git checkout -b my-feature`.
2. Make your change and run the tests.
3. Open a pull request describing the motivation and the change.

## Reporting bugs

Open an issue with your OS, Python and Git versions, the command you ran, and the expected vs. actual output.
