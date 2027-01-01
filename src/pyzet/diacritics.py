"""Accent- and diacritic-insensitive pattern expansion for git grep."""

from __future__ import annotations

import functools
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


class AccentMode(StrEnum):
    """Direction of ASCII / non-ASCII equivalence during grep expansion."""

    BOTH = 'both'
    TO_NON_ASCII = 'to-non-ascii'
    TO_ASCII = 'to-ascii'


# Built-in language mappings as (non_ascii, ascii_equivalent) lowercase pairs.
BUILTIN_LANGUAGES: dict[str, tuple[tuple[str, str], ...]] = {
    'pl': (
        ('ą', 'a'),
        ('ć', 'c'),
        ('ę', 'e'),
        ('ł', 'l'),
        ('ń', 'n'),
        ('ó', 'o'),
        ('ś', 's'),
        ('ź', 'z'),
        ('ż', 'z'),
    ),
    'de': (
        ('ä', 'a'),
        ('ö', 'o'),
        ('ü', 'u'),
        ('ß', 'ss'),
    ),
    'fr': (
        ('à', 'a'),
        ('â', 'a'),
        ('ç', 'c'),
        ('é', 'e'),
        ('è', 'e'),
        ('ê', 'e'),
        ('ë', 'e'),
        ('î', 'i'),
        ('ï', 'i'),
        ('ô', 'o'),
        ('ù', 'u'),
        ('û', 'u'),
        ('ü', 'u'),
        ('ÿ', 'y'),
        ('œ', 'oe'),
        ('æ', 'ae'),
    ),
    'es': (
        ('á', 'a'),
        ('é', 'e'),
        ('í', 'i'),
        ('ñ', 'n'),
        ('ó', 'o'),
        ('ú', 'u'),
        ('ü', 'u'),
    ),
    'cs': (
        ('á', 'a'),
        ('č', 'c'),
        ('ď', 'd'),
        ('é', 'e'),
        ('ě', 'e'),
        ('í', 'i'),
        ('ň', 'n'),
        ('ó', 'o'),
        ('ř', 'r'),
        ('š', 's'),
        ('ť', 't'),
        ('ú', 'u'),
        ('ů', 'u'),
        ('ý', 'y'),
        ('ž', 'z'),
    ),
}

# Latin letters that do not decompose into ASCII + combining marks under NFKD.
_NON_DECOMPOSING_LATIN: tuple[tuple[str, str], ...] = (
    ('ł', 'l'),
    ('ß', 'ss'),
    ('ø', 'o'),
    ('đ', 'd'),
    ('ð', 'd'),
    ('þ', 'th'),
    ('æ', 'ae'),
    ('œ', 'oe'),
)

# Uppercase variants that differ from str.upper() (e.g. 'ß'.upper() == 'SS').
_EXTRA_UPPER: dict[str, tuple[str, ...]] = {
    'ß': ('ẞ',),
}

# Latin-1 letters, Latin Extended-A/B, and Latin Extended Additional.
_LATIN_RANGES: tuple[tuple[int, int], ...] = (
    (0x00C0, 0x0250),
    (0x1E00, 0x1F00),
)

_BRE_SPECIAL = frozenset(r'\.^$[*')


@dataclass(frozen=True)
class _Expansion:
    """Lookup tables and direction used while rewriting a BRE pattern."""

    expand_ascii: bool
    expand_non_ascii: bool
    ascii_to_non: dict[str, list[str]]
    non_ascii_to_ascii: dict[str, list[str]]
    multi_ascii_keys: tuple[str, ...]


@functools.lru_cache(maxsize=1)
def get_default_latin_pairs() -> tuple[tuple[str, str], ...]:
    """Build Latin diacritic pairs via NFKD.

    The default table covers Latin-1 letters, Latin Extended-A and
    Latin Extended-B, and Latin Extended Additional, plus a few
    letters that do not decompose to ASCII under NFKD.
    """
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for start, end in _LATIN_RANGES:
        for codepoint in range(start, end):
            char = chr(codepoint)
            if not char.islower():
                continue
            decomposed = unicodedata.normalize('NFKD', char)
            base = ''.join(
                ch for ch in decomposed if unicodedata.category(ch) != 'Mn'
            )
            if base.isascii() and base.isalpha() and len(base) == 1:
                pair = (char, base)
                if pair not in seen:
                    seen.add(pair)
                    pairs.append(pair)
    for pair in _NON_DECOMPOSING_LATIN:
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)
    return tuple(pairs)


def resolve_pairs(
    languages: Iterable[str] = (),
    custom_mappings: Mapping[str, str] | Iterable[tuple[str, str]] = (),
) -> tuple[tuple[str, str], ...]:
    """Combine configured languages and custom mappings into canonical pairs.

    When no languages are configured, starts from the default Latin
    diacritic table and extends it with any custom mappings.
    """
    lang_list = [lang.lower() for lang in languages]
    if isinstance(custom_mappings, Mapping):
        raw_custom: list[tuple[str, str]] = [
            (str(k), str(v)) for k, v in custom_mappings.items()
        ]
    else:
        raw_custom = list(custom_mappings)

    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    if lang_list:
        for lang in lang_list:
            if lang not in BUILTIN_LANGUAGES:
                supported = ', '.join(sorted(BUILTIN_LANGUAGES))
                raise SystemExit(
                    f"ERROR: unsupported grep language '{lang}'. "
                    f'Supported built-in languages: {supported}.'
                )
            for pair in BUILTIN_LANGUAGES[lang]:
                if pair not in seen:
                    seen.add(pair)
                    pairs.append(pair)
    else:
        for pair in get_default_latin_pairs():
            seen.add(pair)
            pairs.append(pair)

    for non_ascii, ascii_eq in raw_custom:
        pair = _validated_mapping(non_ascii, ascii_eq)
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)

    return tuple(pairs)


def _validated_mapping(non_ascii: str, ascii_eq: str) -> tuple[str, str]:
    """Return a lowercase mapping, or exit on an unsupported key or value."""
    if len(non_ascii) != 1 or not non_ascii.isalpha() or non_ascii.isascii():
        raise SystemExit(
            'ERROR: grep_mappings keys must be a single non-ASCII letter.'
        )
    if not ascii_eq or not ascii_eq.isascii() or not ascii_eq.isalpha():
        raise SystemExit(
            'ERROR: grep_mappings values must be one or more ASCII letters.'
        )
    return non_ascii.lower(), ascii_eq.lower()


def expand_pattern(
    pattern: str,
    *,
    mode: AccentMode = AccentMode.BOTH,
    pairs: tuple[tuple[str, str], ...] | None = None,
) -> str:
    r"""Expand a POSIX basic regex so ASCII and accented letters match.

    Accent mode always uses basic regex, so groups are written as
    ``\(z\|ź\|ż\)``. Escapes such as ``\s`` and ``\b``, bracket
    expressions, and backreferences are preserved.
    """
    active_pairs = get_default_latin_pairs() if pairs is None else pairs
    ctx = _build_expansion(active_pairs, mode)
    return _expand_bre(pattern, ctx)


def _build_expansion(
    pairs: tuple[tuple[str, str], ...],
    mode: AccentMode,
) -> _Expansion:
    ascii_to_non: dict[str, list[str]] = {}
    non_ascii_to_ascii: dict[str, list[str]] = {}
    for non_ascii, ascii_eq in pairs:
        non_low = non_ascii.lower()
        asc_low = ascii_eq.lower()
        ascii_to_non.setdefault(asc_low, [])
        if non_low not in ascii_to_non[asc_low]:
            ascii_to_non[asc_low].append(non_low)
        non_ascii_to_ascii.setdefault(non_low, [])
        if asc_low not in non_ascii_to_ascii[non_low]:
            non_ascii_to_ascii[non_low].append(asc_low)
    multi_ascii_keys = tuple(
        sorted(
            (key for key in ascii_to_non if len(key) > 1),
            key=len,
            reverse=True,
        )
    )
    return _Expansion(
        expand_ascii=mode in {AccentMode.BOTH, AccentMode.TO_NON_ASCII},
        expand_non_ascii=mode in {AccentMode.BOTH, AccentMode.TO_ASCII},
        ascii_to_non=ascii_to_non,
        non_ascii_to_ascii=non_ascii_to_ascii,
        multi_ascii_keys=multi_ascii_keys,
    )


def _expand_bre(pattern: str, ctx: _Expansion) -> str:
    """Rewrite a basic regex, inserting BRE groups for mapped letters."""
    out: list[str] = []
    idx = 0
    length = len(pattern)
    user_groups = 0
    emitted_groups = 0
    group_map: dict[int, int] = {}

    while idx < length:
        ch = pattern[idx]

        if ch == '[':
            chunk, idx = _consume_bracket(pattern, idx)
            out.append(chunk)
            continue

        if ch == '\\':
            if idx + 1 >= length:
                out.append('\\')
                break
            nxt = pattern[idx + 1]
            if nxt == '(':
                user_groups += 1
                emitted_groups += 1
                group_map[user_groups] = emitted_groups
                out.append(r'\(')
            elif nxt in '123456789':
                out.append(_remap_backref(nxt, group_map))
            else:
                out.append(pattern[idx : idx + 2])
            idx += 2
            continue

        expanded = _expand_letter_at(pattern, idx, ctx)
        if expanded is not None:
            chunk, idx = expanded
            emitted_groups += chunk.count(r'\(')
            out.append(chunk)
            continue

        out.append(ch)
        idx += 1

    return ''.join(out)


def _expand_letter_at(
    pattern: str,
    idx: int,
    ctx: _Expansion,
) -> tuple[str, int] | None:
    """Expand an ASCII or non-ASCII letter at pattern[idx], or return None."""
    ch = pattern[idx]
    if ch.isascii() and ch.isalpha():
        if not ctx.expand_ascii:
            return ch, idx + 1
        for key in ctx.multi_ascii_keys:
            end = idx + len(key)
            if (
                end <= len(pattern)
                and pattern[idx:end].lower() == key
                and not _starts_with_bre_quantifier(pattern, end)
            ):
                return _expand_multi_ascii(pattern[idx:end], ctx), end
        return _expand_single_ascii(ch, ctx), idx + 1

    if not ch.isascii() and ch.isalpha():
        if ctx.expand_non_ascii:
            return _expand_non_ascii(ch, ctx), idx + 1
        return _format_bre_group(_case_variants(ch)), idx + 1

    return None


def _expand_single_ascii(char: str, ctx: _Expansion) -> str:
    non_list = ctx.ascii_to_non.get(char.lower(), [])
    if not non_list:
        return char
    alts = [char]
    for non_ascii in non_list:
        alts.extend(_escape_bre(v) for v in _case_variants(non_ascii))
    return _format_bre_group(alts)


def _expand_multi_ascii(segment: str, ctx: _Expansion) -> str:
    non_list = ctx.ascii_to_non.get(segment.lower(), [])
    per_char = ''.join(_expand_single_ascii(ch, ctx) for ch in segment)
    alts = [per_char]
    for non_ascii in non_list:
        alts.extend(_escape_bre(v) for v in _case_variants(non_ascii))
    return _format_bre_group(alts)


def _expand_non_ascii(char: str, ctx: _Expansion) -> str:
    alts = [_escape_bre(v) for v in _case_variants(char)]
    alts.extend(
        _escape_bre(ascii_eq)
        for ascii_eq in ctx.non_ascii_to_ascii.get(char.lower(), [])
    )
    return _format_bre_group(alts)


def _case_variants(text: str) -> list[str]:
    """Return lower- and upper-case forms; git -i may fold only ASCII."""
    variants = [text.lower()]
    upper = text.upper()
    if not upper.isascii() and upper not in variants:
        variants.append(upper)
    for extra in _EXTRA_UPPER.get(text.lower(), ()):
        if extra not in variants:
            variants.append(extra)
    return variants


def _starts_with_bre_quantifier(pattern: str, idx: int) -> bool:
    """Return True if a BRE quantifier begins at pattern[idx:]."""
    if idx >= len(pattern):
        return False
    if pattern[idx] == '*':
        return True
    return pattern[idx : idx + 2] in {r'\?', r'\+', r'\{'}


def _consume_bracket(pattern: str, idx: int) -> tuple[str, int]:
    """Consume a [...] bracket expression starting at idx."""
    length = len(pattern)
    pos = idx + 1
    if pos < length and pattern[pos] == '^':
        pos += 1
    if pos < length and pattern[pos] == ']':
        pos += 1
    while pos < length:
        if pattern[pos : pos + 2] in {'[:', '[.', '[='}:
            closer = pattern[pos + 1] + ']'
            close_pos = pattern.find(closer, pos + 2)
            if close_pos != -1:
                pos = close_pos + 2
                continue
        if pattern[pos] == ']':
            return pattern[idx : pos + 1], pos + 1
        pos += 1
    return pattern[idx:], length


def _remap_backref(digit: str, group_map: dict[int, int]) -> str:
    """Remap a BRE backreference after extra capturing groups are inserted."""
    orig = int(digit)
    mapped = group_map.get(orig)
    if mapped is None:
        return f'\\{digit}'
    if mapped > 9:
        raise SystemExit(
            f"ERROR: accent-insensitive search cannot remap '\\{orig}' "
            'past group 9.'
        )
    return f'\\{mapped}'


def _escape_bre(text: str) -> str:
    return ''.join(f'\\{ch}' if ch in _BRE_SPECIAL else ch for ch in text)


def _format_bre_group(alternatives: list[str]) -> str:
    unique = list(dict.fromkeys(alternatives))
    if len(unique) == 1:
        return unique[0]
    return r'\(' + r'\|'.join(unique) + r'\)'
