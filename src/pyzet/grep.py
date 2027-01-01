"""Logic for searching zettels with 'git grep'."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pyzet.constants as const
from pyzet.diacritics import AccentMode
from pyzet.diacritics import expand_pattern
from pyzet.diacritics import resolve_pairs
from pyzet.utils import call_git

if TYPE_CHECKING:
    from pyzet.cli import AppState
    from pyzet.config import Config

_REJECTED_LONG_FLAGS = frozenset(
    {
        '--extended-regexp',
        '--basic-regexp',
        '--fixed-strings',
        '--perl-regexp',
        '--regexp',
        '--file',
        '--no-extended-regexp',
        '--no-basic-regexp',
        '--no-fixed-strings',
        '--no-perl-regexp',
    }
)
# Exact long options from 'git grep -h' that accent mode still allows.
_ALLOWED_LONG_FLAGS = frozenset(
    {
        '--after-context',
        '--all-match',
        '--and',
        '--before-context',
        '--break',
        '--cached',
        '--color',
        '--column',
        '--context',
        '--count',
        '--exclude-standard',
        '--ext-grep',
        '--files-with-matches',
        '--files-without-match',
        '--full-name',
        '--function-context',
        '--heading',
        '--ignore-case',
        '--index',
        '--invert-match',
        '--line-number',
        '--max-count',
        '--max-depth',
        '--name-only',
        '--no-after-context',
        '--no-all-match',
        '--no-before-context',
        '--no-break',
        '--no-cached',
        '--no-color',
        '--no-column',
        '--no-context',
        '--no-count',
        '--no-exclude-standard',
        '--no-ext-grep',
        '--no-files-with-matches',
        '--no-files-without-match',
        '--no-full-name',
        '--no-function-context',
        '--no-heading',
        '--no-ignore-case',
        '--no-index',
        '--no-invert-match',
        '--no-line-number',
        '--no-max-count',
        '--no-name-only',
        '--no-null',
        '--no-only-matching',
        '--no-open-files-in-pager',
        '--no-quiet',
        '--no-recurse-submodules',
        '--no-recursive',
        '--no-show-function',
        '--no-text',
        '--no-textconv',
        '--no-threads',
        '--no-untracked',
        '--no-word-regexp',
        '--not',
        '--null',
        '--only-matching',
        '--open-files-in-pager',
        '--or',
        '--quiet',
        '--recurse-submodules',
        '--recursive',
        '--show-function',
        '--text',
        '--textconv',
        '--threads',
        '--untracked',
        '--word-regexp',
    }
)
_REJECTED_SHORT_FLAGS = frozenset('EFGPef')
# Short git-grep options whose remainder is a value, not more flags.
_SHORT_VALUE_FLAGS = frozenset('ABCmO')


def grep(args: AppState, config: Config) -> int:
    """Run 'git grep' on the folder with zettels."""
    accent_mode = _resolve_accent_mode(args, config)
    grep_opts = _build_grep_options(
        line_number=args.line_number,
        title=args.title,
        basic_regexp=accent_mode is not None,
    )
    if accent_mode is None:
        grep_opts.extend(parse_grep_patterns(args.patterns))
    else:
        patterns, extra_flags = _split_grep_patterns(args.patterns)
        _reject_accent_incompatible_flags(extra_flags)
        pairs = resolve_pairs(config.grep_languages, config.grep_mappings)
        for pat in patterns:
            expanded = expand_pattern(pat, mode=accent_mode, pairs=pairs)
            grep_opts.extend(_add_git_grep_pattern(expanded))
        grep_opts.extend(extra_flags)

    return call_git(
        config,
        'grep',
        tuple(grep_opts),
        path=Path(config.repo, const.ZETDIR),
    )


def _resolve_accent_mode(
    args: AppState,
    config: Config,
) -> AccentMode | None:
    if args.accent_insensitive is False:
        if args.accent_mode is not None:
            raise SystemExit(
                "ERROR: '--no-accent-insensitive' cannot be used "
                "with '--accent-mode'."
            )
        return None
    if args.accent_mode is not None:
        return AccentMode(args.accent_mode)
    if args.accent_insensitive or config.grep_accent_insensitive:
        return AccentMode.BOTH
    return None


def _build_grep_options(
    *,
    line_number: bool,
    title: bool,
    basic_regexp: bool = False,
) -> list[str]:
    opts = ['-I', '--heading', '--break', '--all-match', '--ignore-case']
    if basic_regexp:
        # Override grep.patternType / grep.extendedRegexp: accent mode
        # always uses basic regex so that '\s', '\b' and backreferences
        # keep working on macOS.
        opts.append('--basic-regexp')
    if line_number:
        opts.append('--line-number')
    if title:
        zettel_title_pattern = r'^#\s.*'
        opts.extend(_add_git_grep_pattern(zettel_title_pattern))
    return opts


def _reject_accent_incompatible_flags(extra_flags: list[str]) -> None:
    """Reject git-grep flags that change pattern syntax in accent mode."""
    idx = 0
    length = len(extra_flags)
    while idx < length:
        arg = extra_flags[idx]
        if arg == '--':
            return
        if arg.startswith('--'):
            name = arg.split('=', 1)[0]
            if _is_rejected_long_flag(name):
                _raise_accent_flag_error(name)
            idx += 1
            continue
        if arg.startswith('-') and len(arg) > 1 and not arg[1:].isdigit():
            _reject_short_cluster(arg)
        idx += 1


def _is_rejected_long_flag(name: str) -> bool:
    """Return True if a long option changes pattern syntax in accent mode.

    Git accepts unambiguous abbreviations, so '--perl' means
    '--perl-regexp'. Exact allowed options stay accepted.
    """
    if name in _ALLOWED_LONG_FLAGS:
        return False
    return any(flag.startswith(name) for flag in _REJECTED_LONG_FLAGS)


def _reject_short_cluster(arg: str) -> None:
    for ch in arg[1:]:
        if ch in _REJECTED_SHORT_FLAGS:
            _raise_accent_flag_error(f'-{ch}')
        if ch in _SHORT_VALUE_FLAGS:
            return


def _raise_accent_flag_error(flag: str) -> None:
    raise SystemExit(
        f"ERROR: accent-insensitive search cannot be used with '{flag}'.\n"
        "Pass '--no-accent-insensitive' to use this 'git grep' option."
    )


def _split_grep_patterns(
    patterns: list[str],
) -> tuple[list[str], list[str]]:
    for idx, pat in enumerate(patterns):
        if pat.startswith('-'):
            return patterns[:idx], patterns[idx:]
    return patterns, []


def parse_grep_patterns(patterns: list[str]) -> list[str]:
    """Convert patterns to 'git grep' arguments.

    The first item that starts with '-', and everything after it, is passed
    to 'git grep' unchanged.
    """
    user_patterns, extra_flags = _split_grep_patterns(patterns)
    opts: list[str] = []
    for pat in user_patterns:
        opts.extend(_add_git_grep_pattern(pat))
    opts.extend(extra_flags)
    return opts


def _add_git_grep_pattern(pattern: str) -> tuple[str, str, str]:
    """Use 'git grep' syntax for including multiple patterns.

    This approach works only with --all-match, i.e. only a file that
    includes all of patterns will be matched.
    """
    return '--or', '-e', pattern
