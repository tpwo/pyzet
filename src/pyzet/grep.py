"""Logic for searching zettels with 'git grep'."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pyzet.constants as const
from pyzet.diacritics import AccentMode
from pyzet.diacritics import PatternDialect
from pyzet.diacritics import expand_pattern
from pyzet.diacritics import resolve_pairs
from pyzet.utils import call_git

if TYPE_CHECKING:
    from pyzet.cli import AppState
    from pyzet.config import Config

_LONG_ENGINE_FLAGS: dict[str, PatternDialect] = {
    '--extended-regexp': PatternDialect.ERE,
    '--basic-regexp': PatternDialect.BRE,
    '--fixed-strings': PatternDialect.FIXED,
    '--perl-regexp': PatternDialect.PCRE,
    '--no-extended-regexp': PatternDialect.BRE,
    '--no-basic-regexp': PatternDialect.BRE,
    '--no-fixed-strings': PatternDialect.BRE,
    '--no-perl-regexp': PatternDialect.BRE,
}

_SHORT_ENGINE_FLAGS: dict[str, PatternDialect] = {
    'E': PatternDialect.ERE,
    'G': PatternDialect.BRE,
    'F': PatternDialect.FIXED,
    'P': PatternDialect.PCRE,
}

_LONG_VALUE_FLAGS = frozenset(
    {
        '--max-depth',
        '--context',
        '--before-context',
        '--after-context',
        '--threads',
        '--max-count',
    }
)

_SHORT_VALUE_FLAGS = frozenset({'f', 'A', 'B', 'C', 'm'})


@dataclass(frozen=True)
class _ExtraArgToken:
    kind: str
    value: str
    stripped: str = ''


@dataclass(frozen=True)
class _ParsedExtraFlags:
    dialect: PatternDialect
    tokens: list[_ExtraArgToken]
    has_pattern_file: bool
    ignore_case: bool


def grep(args: AppState, config: Config) -> int:
    """Run 'git grep' on the folder with zettels."""
    accent_mode = _resolve_accent_mode(args, config)
    patterns, extra_flags = _split_grep_patterns(args.patterns)

    if accent_mode is None:
        grep_opts = _build_grep_options(
            line_number=args.line_number,
            title=args.title,
        )
        for pat in patterns:
            grep_opts.extend(_add_git_grep_pattern(pat))
        grep_opts.extend(extra_flags)
    else:
        pairs = resolve_pairs(config.grep_languages, config.grep_mappings)
        parsed = _parse_extra_flags(
            extra_flags,
            has_positional_patterns=bool(patterns) or args.title,
        )
        if parsed.has_pattern_file:
            raise SystemExit(
                "ERROR: accent-insensitive search cannot be used with '-f'."
            )
        rewrite_to_ere = parsed.dialect in {
            PatternDialect.BRE,
            PatternDialect.FIXED,
        }
        grep_opts = _build_grep_options(
            line_number=args.line_number,
            title=args.title,
            extended_regexp=rewrite_to_ere,
        )
        for pat in patterns:
            expanded = expand_pattern(
                pat,
                mode=accent_mode,
                pairs=pairs,
                dialect=parsed.dialect,
                ignore_case=parsed.ignore_case,
            )
            grep_opts.extend(_add_git_grep_pattern(expanded))
        grep_opts.extend(
            _render_extra_tokens(
                parsed.tokens,
                mode=accent_mode,
                pairs=pairs,
                dialect=parsed.dialect,
                strip_engine_flags=rewrite_to_ere,
                ignore_case=parsed.ignore_case,
            )
        )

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
    extended_regexp: bool = False,
) -> list[str]:
    opts = ['-I', '--heading', '--break', '--all-match', '--ignore-case']
    if extended_regexp:
        opts.append('--extended-regexp')
    if line_number:
        opts.append('--line-number')
    if title:
        zettel_title_pattern = r'^#\s.*'
        opts.extend(_add_git_grep_pattern(zettel_title_pattern))
    return opts


def _parse_extra_flags(
    extra_flags: list[str],
    *,
    has_positional_patterns: bool,
) -> _ParsedExtraFlags:
    """Parse git-grep extra flags to detect dialect and embedded patterns."""
    dialect = PatternDialect.BRE
    tokens: list[_ExtraArgToken] = []
    has_pattern_file = False
    ignore_case = True
    seen_pattern = has_positional_patterns

    idx = 0
    length = len(extra_flags)
    while idx < length:
        arg = extra_flags[idx]

        if arg == '--':
            tokens.extend(
                _ExtraArgToken('raw', rest) for rest in extra_flags[idx:]
            )
            break

        if arg.startswith('--'):
            if arg in _LONG_ENGINE_FLAGS:
                dialect = _LONG_ENGINE_FLAGS[arg]
                tokens.append(_ExtraArgToken('engine', arg))
                idx += 1
                continue
            if arg == '--no-ignore-case':
                ignore_case = False
            elif arg == '--ignore-case':
                ignore_case = True
            tokens.append(_ExtraArgToken('raw', arg))
            if arg in _LONG_VALUE_FLAGS and idx + 1 < length:
                tokens.append(_ExtraArgToken('raw', extra_flags[idx + 1]))
                idx += 2
                continue
            idx += 1
            continue

        if arg.startswith('-') and len(arg) > 1:
            if arg[1:].isdigit():
                tokens.append(_ExtraArgToken('raw', arg))
                idx += 1
                continue

            (
                dialect,
                idx,
                has_file_flag,
                found_pattern,
                seen_short_i,
            ) = _parse_short_arg(
                extra_flags,
                idx,
                dialect=dialect,
                tokens=tokens,
            )
            has_pattern_file = has_pattern_file or has_file_flag
            seen_pattern = seen_pattern or found_pattern
            if seen_short_i:
                ignore_case = True
            continue

        if not seen_pattern and arg not in {'(', ')'}:
            tokens.append(_ExtraArgToken('pattern', arg))
            seen_pattern = True
        else:
            tokens.append(_ExtraArgToken('raw', arg))
        idx += 1

    return _ParsedExtraFlags(
        dialect=dialect,
        tokens=tokens,
        has_pattern_file=has_pattern_file,
        ignore_case=ignore_case,
    )


def _parse_short_arg(
    extra_flags: list[str],
    idx: int,
    *,
    dialect: PatternDialect,
    tokens: list[_ExtraArgToken],
) -> tuple[PatternDialect, int, bool, bool, bool]:
    """Parse a short-option token (including clusters and attached values)."""
    arg = extra_flags[idx]
    kept_all: list[str] = []
    kept_non_engine: list[str] = []
    has_pattern_file = False
    found_pattern = False
    seen_short_i = False

    pos = 1
    while pos < len(arg):
        ch = arg[pos]

        if ch == 'e':
            if kept_all:
                tokens.append(
                    _ExtraArgToken(
                        'short',
                        '-' + ''.join(kept_all),
                        '-' + ''.join(kept_non_engine)
                        if kept_non_engine
                        else '',
                    )
                )
            tokens.append(_ExtraArgToken('raw', '-e'))
            attached = arg[pos + 1 :]
            if attached:
                tokens.append(_ExtraArgToken('pattern', attached))
                return dialect, idx + 1, has_pattern_file, True, seen_short_i
            if idx + 1 < len(extra_flags):
                tokens.append(_ExtraArgToken('pattern', extra_flags[idx + 1]))
                return dialect, idx + 2, has_pattern_file, True, seen_short_i
            return dialect, idx + 1, has_pattern_file, True, seen_short_i

        if ch in _SHORT_VALUE_FLAGS:
            if ch == 'f':
                has_pattern_file = True
            tail = arg[pos:]
            kept_all.append(tail)
            kept_non_engine.append(tail)
            tokens.append(
                _ExtraArgToken(
                    'short',
                    '-' + ''.join(kept_all),
                    '-' + ''.join(kept_non_engine),
                )
            )
            if pos + 1 == len(arg) and idx + 1 < len(extra_flags):
                tokens.append(_ExtraArgToken('raw', extra_flags[idx + 1]))
                return (
                    dialect,
                    idx + 2,
                    has_pattern_file,
                    found_pattern,
                    seen_short_i,
                )
            return (
                dialect,
                idx + 1,
                has_pattern_file,
                found_pattern,
                seen_short_i,
            )

        if ch == 'O':
            tail = arg[pos:]
            kept_all.append(tail)
            kept_non_engine.append(tail)
            tokens.append(
                _ExtraArgToken(
                    'short',
                    '-' + ''.join(kept_all),
                    '-' + ''.join(kept_non_engine),
                )
            )
            return (
                dialect,
                idx + 1,
                has_pattern_file,
                found_pattern,
                seen_short_i,
            )

        kept_all.append(ch)
        if ch in _SHORT_ENGINE_FLAGS:
            dialect = _SHORT_ENGINE_FLAGS[ch]
        else:
            if ch == 'i':
                seen_short_i = True
            kept_non_engine.append(ch)
        pos += 1

    tokens.append(
        _ExtraArgToken(
            'short',
            '-' + ''.join(kept_all),
            '-' + ''.join(kept_non_engine) if kept_non_engine else '',
        )
    )
    return dialect, idx + 1, has_pattern_file, found_pattern, seen_short_i


def _render_extra_tokens(
    tokens: list[_ExtraArgToken],
    *,
    mode: AccentMode,
    pairs: tuple[tuple[str, str], ...],
    dialect: PatternDialect,
    strip_engine_flags: bool,
    ignore_case: bool,
) -> list[str]:
    rendered: list[str] = []
    for token in tokens:
        if token.kind == 'pattern':
            rendered.append(
                expand_pattern(
                    token.value,
                    mode=mode,
                    pairs=pairs,
                    dialect=dialect,
                    ignore_case=ignore_case,
                )
            )
        elif token.kind == 'engine':
            if not strip_engine_flags:
                rendered.append(token.value)
        elif token.kind == 'short':
            value = token.stripped if strip_engine_flags else token.value
            if value:
                rendered.append(value)
        else:
            rendered.append(token.value)
    return rendered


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
