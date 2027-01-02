# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

* Support for Python 3.15
* `pyzet list --links-to ID` to show other zettels that link to a given zettel (#22)
* `pyzet grep -a` / `--accent-insensitive` (with `--no-accent-insensitive` and `--accent-mode`) for two-way and one-way accent-insensitive search, plus optional `grep_languages`, `grep_mappings`, and `grep_accent_insensitive` config keys. Accent mode always uses basic regex and rejects `-E`, `-F`, `-G`, `-P`, `-e` and `-f` after `--` (#34)

### Removed

* Support for Python 3.10, which reached its end of life

### Fixed

* Show an error instead of a traceback when `--config` points to a directory
* Remove leftovers of the `pyzet print` command, which crashed and was still listed in `--help`
* Show the real commit message in the log when a zettel is committed
* Show an error instead of overwriting a zettel when `pyzet add` runs twice within the same second
* Show an error instead of a traceback when `pyzet url` does not support the git hosting of a remote
* Correct the order described in the help of `pyzet list --reverse`
* Show the correct link in `pyzet url` when the repository name contains `.git`, e.g. `alice.github.io` (#66)
* Convert `ssh://` remotes to HTTPS in `pyzet remote` and `pyzet url`

## [0.14.0] -- 2026-05-31

### Added

* Shell auto-completion for pyzet commands (#15)

### Changed

`pyproject.toml` syntax for license to avoid build warnings

## [0.13.0] -- 2026-05-31

### Added

* Long output of pyzet commands is now displayed via a pager. Default manpager is used for that (configured via `MANPAGER` env var).
* BREAKING CHANGE: because of the above, now the zettels are displayed with newest at the top, and tags are displayed with the most popular at the top. When pager is opened its cursor is at the top which was the reason for this change.

### Changed

* Default editor is no longer hard-coded, but it's taken from `EDITOR` or `VISUAL` env variables. It still can be overwritten using `editor` field in the config file.
* BREAKING CHANGE: `git grep` output is now reversed when selecting zettels using grep patterns. This causes newer notes to have lower IDs. They are also displayed at the top.
* Use `--pretty` output by default which now can be disabled with `--no-pretty` flag.
* Update formatting of `pyzet list --tags`. Tags are now displayed in a new line with 4 space of indentation.
* Reduce `confirmation_threshold` from 50 to 25 to trigger prompt for confirmation more frequently when performing bulk operations.
* Return status codes in top-level commands.

### Fixed

* Correctly handle `^C` interrupts by displaying `aborting` stdout for the user. Previously unhandled exceptions were sometimes displayed.
* Avoid confirmation in most cases when getting zettels from grep patterns, if there is only one found zettel. Now, confirmation to proceed is required only when external editor is opened, i.e. in `pyzet edit` command. All other commands are lightweight, so we proceed automatically. `pyzet remove` command has its own confirmation before deleting anything, so now we avoid double confirmations.

### Removed

* BREAKING CHANGE: remove `pyzet list --link` flag, as Markdown links can be generated with `pyzet mdlink` command.
* Support for Python 3.9

## [0.12.0] -- 2025-05-22

### Added

* `pyzet query` command which lists zettels which titles (not *contents*) match provided patterns.
* `pyzet url` command which prints remote URL to the given zettel (newer way of doing `pyzet show url`).
* `pyzet mdlink` command which prints Markdown link to the given zettel (newer way of doing `pyzet show mdlink`).

### Changed

* Make `--ignore-case` the default behavior and doesn't allow to change it. It may come back in the future, but for now it's a needless complication.

### Removed

* BREAKING CHANGE: `pyzet show` command and the concept of printing zettel. Instead, always open them in a configured editor.
* BREAKING CHANGE: `pyzet print` command which was a shorhand for `pyzet show text`.
* Support for Python 3.8

## [0.11.0] -- 2024-01-17

### Added

* `pyzet info` command which shows a bunch of stats about ZK repo

### Changed

* Ask directly to continue if only one match was found when using grep patterns.

### Removed

* `pyzet tags --count`, as number of tags is now showed in `pyzet info`.

## [0.10.0] -- 2024-01-17

### Added

* Ask to create a new zettel if none are found by grep in `pyzet edit` & `pyzet show`.
* Add `pyzet print` as a shorthand for `pyzet show text`.
* Ask whether to enter editor after showing output in `pyzet show` and `pyzet print` commands.

### Changed

* Zero-padding is used when displaying the list of matched zettels.
* BREAKING CHANGE: rename flag `--origin` to `--name` in `pyzet remote`
* BREAKING CHANGE: rename the folder in initialized zet repo from `zettels` to `docs`

### Removed

* No longer allow for passing Git options to `pyzet remote`. Since #20 from 0.9.0 this doesn't make sense anymore, as we're directly calling `git remote get-url`.

## Fixed

* Handle `BrokenPipeError` (#19).

## [0.9.0] -- 2023-11-08

### Added

* Display direct URL to zettels with `pyzet remote url <ID>` (#20).
* Add pattern-based interaction for `show` `edit`, and `rm` commands (#33).

### Changed

* Convert SSH urls into HTTPS urls in 'remote' command (#55).
* BREAKING CHANGE: add command subparser for `pyzet show <ID>` to support multiple types of output. The old behavior of showing zettel in plain text now requires `pyzet show text <ID>` (#20).
* BREAKING CHANGE: `pyzet show --link <ID>` is now `pyzet show link <ID>` (#20).
* BREAKING CHANGE: zettel ID is now treated as secondary way of providing input, and should be passed with `--id` flag. The primary interaction with zettels is now done via grep patterns (#33).

## [0.8.0] -- 2023-11-02

### Added

* Allow for passing editor CLI arguments (#54)

## [0.7.0] -- 2023-02-12

### Added

* Auto-squash commits after multiple edits to the same zettel in a row (#51)

### Changed

* Include `-v` flag in `pyzet remote` by default (#48).

### Removed

* Get rid of `git` config field, and just use Git from PATH (#53).

## [0.6.0] -- 2022-04-18

### Added

* Add pyzet remote command (#41).
* Allow for changing the initial branch name in `pyzet init` (#42).

### Changed

* Reorganization & update of the readme and tutorial (#36).
* Update URL formatting suggested in the docs (#30).
* Simplify zettel relative links by removing `--` from them (#31).
* Extend `pyzet sample-config` to provide sane defaults also for Windows (#38).

### Fixed

* Fix `pyzet init` when a custom target path was provided (#40).

## [0.5.0] -- 2022-04-04

### Added

* Add `--verbose` flag to control logging level (#28).

### Changed

* Use `print()` for all standard program output, and `logging` for displaying additional information. Logging level was changed to `WARNING`, so existing warnings will be showed by default.
* Switch to use single quotes over back quotes in the program output.
* Remove implicit `--ignore-case` option from `pyzet grep`; the flag with this name was created and it should be explicitly added to maintain the old behavior (#29).

## [0.4.0] -- 2022-04-03

### Added

* Add `--link` flag to `pyzet list` and `pyzet show` (#21).
* Add `--line-number` flag to `pyzet grep` which was previously applied automatically (#23).
* Add `--title` flag to `pyzet grep` which shows the title of matched zettel (#24).
* Allow for passing multiple patterns in `pyzet grep` (#25).
* Allow for passing custom options in `pyzet grep` (#27).

### Changed

* Use `--` in `pyzet list` and `pyzet list --pretty` output. Before, a single dash was used. The new syntax is in line with recommendations about including references in zettels that can be found in the readme.  It's also used in `pyzet list --link` and `pyzet show --link` output.
* Make output of `pyzet grep` more readable by using `--heading` and
  `--break` flags in `git grep` that is called by this command (#23).

## [0.3.0] -- 2022-02-18

Start using `git grep` rather than relying on availability of `grep`
executable which means even simpler config file.

### Changed

* Do not display binary files in `pyzet grep` output (#18).
* Use `git grep` over `grep` (#18).

## [0.2.0] -- 2022-01-27

Introduce YAML config file, some new features, and bug fixes.

### Added

* Add support for YAML config file (#13).
* Add `pyzet init` command that creates a git repo (#8).
* Add quick start tutorial (#12).

### Changed

* Order CLI commands in a more intuitive way (#11).
* Add `--force` flag to `pyzet clean` (#10).

### Fixed

* Fix `pyzet rm` so it also removes other files in the zettel folder
  (#9).

## [0.1.0] -- 2022-01-23

Initial release.

<!-- Links -->

[Unreleased]: https://github.com/tpwo/pyzet/compare/v0.14.0...HEAD
[0.14.0]: https://github.com/tpwo/pyzet/releases/tag/v0.14.0
[0.13.0]: https://github.com/tpwo/pyzet/releases/tag/v0.13.0
[0.12.0]: https://github.com/tpwo/pyzet/releases/tag/v0.12.0
[0.11.0]: https://github.com/tpwo/pyzet/releases/tag/v0.11.0
[0.10.0]: https://github.com/tpwo/pyzet/releases/tag/v0.10.0
[0.9.0]: https://github.com/tpwo/pyzet/releases/tag/v0.9.0
[0.8.0]: https://github.com/tpwo/pyzet/releases/tag/v0.8.0
[0.7.0]: https://github.com/tpwo/pyzet/releases/tag/v0.7.0
[0.6.0]: https://github.com/tpwo/pyzet/releases/tag/v0.6.0
[0.5.0]: https://github.com/tpwo/pyzet/releases/tag/v0.5.0
[0.4.0]: https://github.com/tpwo/pyzet/releases/tag/v0.4.0
[0.3.0]: https://github.com/tpwo/pyzet/releases/tag/v0.3.0
[0.2.0]: https://github.com/tpwo/pyzet/releases/tag/v0.2.0
[0.1.0]: https://github.com/tpwo/pyzet/releases/tag/v0.1.0
