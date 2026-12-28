# AGENTS.md

## Project

`pyzet` is a CLI tool for taking notes (zettels) in Markdown, stored in a Git repo. Python 3.11+, runs on Unix and Windows, released to PyPI.

## Commands

- `just all` -- run everything below; do this before you finish a change
- `just pre-commit` -- lint, format and type-check (ruff, ty, codespell, markdownlint)
- `just test` -- run pytest against all supported Python versions
- `just coverage` -- run pytest and check the coverage threshold
- `just help` -- show all `just` commands

Requires `uv` and `just`. `just` drives `tox` commands with a standard `tox.ini` config file.

## Layout

- `src/pyzet` -- the package; `cli.py` defines the commands and `main.py` runs them, so a new command needs both
- `tests` -- unit tests
- `testing` -- sample config files and zettel repos used by the tests
- `docs` -- user docs, including the tutorial
- `.github/workflows` -- GitHub Actions workflows

## Conventions

- Standard Python 3 conventions, line length 79, single quotes
- Google style docstrings, validated with ruff `D` rules; tests need none
- Type annotations everywhere in `src`, validated with ruff `ANN` rules and ty

## Changelog and docs

Update both in the same PR as the code. A PR that changes what users see is not complete without them.

- `CHANGELOG.md` -- add an entry under `## [Unreleased]`, in the matching [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) section (`Added`, `Changed`, `Removed`, `Fixed`). Create the `[Unreleased]` heading if the last release removed it. Start a breaking change with `BREAKING CHANGE:`. Changes that users can't notice (refactoring, tests, CI) need no entry.
- `docs/tutorial.md` -- update when a command, a flag or its output changes; the examples must match what `pyzet` really prints
- `docs/zettel-formatting.md` -- update when the parsing of titles or tags changes
- `docs/supported-editors.md` -- update when the way editors are opened changes
- `README.md` -- update when installation, configuration or shell completion changes
