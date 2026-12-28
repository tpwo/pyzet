"""Accent- and diacritic-insensitive pattern expansion for git grep."""

from __future__ import annotations

import functools
import re
import unicodedata
from collections.abc import Mapping
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


class AccentMode(StrEnum):
    """Direction of ASCII / non-ASCII equivalence during grep expansion."""

    BOTH = 'both'
    TO_NON_ASCII = 'to-non-ascii'
    TO_ASCII = 'to-ascii'


class PatternDialect(StrEnum):
    """Regex or fixed-string dialect of an input git-grep pattern."""

    BRE = 'bre'
    ERE = 'ere'
    PCRE = 'pcre'
    FIXED = 'fixed'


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

_REGEX_SPECIAL = frozenset(r'\.^$*+?()[]{}|')
_BRE_LITERAL_TO_ESCAPE = frozenset('()+?{}|')
_INTERVAL_RE = re.compile(r'\{(?:\d+(?:,\d*)?|,\d+)\}')

# PCRE escape & group-prefix patterns that contain non-literal letters/syntax.
_PCRE_HEX_RE = re.compile(r'\\x(?:\{[^}]*\}|[0-9A-Fa-f]{0,2})')
_PCRE_BRACED_ESC_RE = re.compile(r'\\[pPoNuUbB]\{[^}]*\}')
_PCRE_SHORT_PROP_RE = re.compile(r'\\[pP][A-Za-z]')
_PCRE_BACKREF_RE = re.compile(
    r'\\[gk](?:\{[^}]*\}|<[^>]*>|\'[^\']*\'|[+-]?\d+)'
)
_PCRE_GROUP_PREFIX_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r'\(\?#[^)]*\)'),
    re.compile(r'\(\?P<[^>]*>'),
    re.compile(r'\(\?P[=>][^)]*\)'),
    re.compile(r'\(\?<[=!]'),
    re.compile(r'\(\?<[^=!>][^>]*>'),
    re.compile(r"\(\?'[^']*'"),
    re.compile(r'\(\?[:=!>|]'),
    re.compile(r'\(\?[A-Za-z^-]+(?::|\))'),
    re.compile(r'\(\?(?:R|[+-]?\d+|&[^)]+)\)'),
)
_PCRE_STAR_GROUP_PREFIX_RE = re.compile(
    r'\(\*(?:pla|nla|plb|nlb|napla|naplb|'
    r'positive_lookahead|negative_lookahead|'
    r'positive_lookbehind|negative_lookbehind|'
    r'non_atomic_positive_lookahead|non_atomic_positive_lookbehind|'
    r'atomic|script_run|sr|atomic_script_run|asr):'
)


@functools.lru_cache(maxsize=1)
def get_default_latin_pairs() -> tuple[tuple[str, str], ...]:
    """Build universal Latin-1 + Latin Extended-A diacritic pairs via NFKD."""
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for codepoint in range(0x00C0, 0x0180):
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

    When no languages are configured, starts from the default universal Latin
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
        if not non_ascii or not ascii_eq:
            raise SystemExit(
                'ERROR: grep_mappings keys and values must be non-empty.'
            )
        pair = (non_ascii.lower(), ascii_eq.lower())
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)

    return tuple(pairs)


def _upper_variants(text: str) -> list[str]:
    """Return non-ASCII uppercase variants for a single character/string."""
    variants: list[str] = []
    upper = text.upper()
    if not upper.isascii():
        variants.append(upper)
    for extra in _EXTRA_UPPER.get(text.lower(), ()):
        if extra not in variants:
            variants.append(extra)
    return variants


def _case_variants(text: str, *, ignore_case: bool = True) -> list[str]:
    """Return case variants for regex engines where -i is ASCII-only."""
    if text.isascii():
        return [text]
    if not ignore_case:
        return [text]
    variants = [text.lower()]
    for upper in _upper_variants(text):
        if upper not in variants:
            variants.append(upper)
    return variants


def _count_capturing_groups(chunk: str) -> int:
    """Count unescaped '(' characters in an ERE fragment."""
    count = 0
    idx = 0
    length = len(chunk)
    while idx < length:
        if chunk[idx] == '\\':
            idx += 2
            continue
        if chunk[idx] == '(':
            count += 1
        idx += 1
    return count


def _remap_backref(digit: str, group_map: dict[int, int]) -> str:
    """Remap an ERE/BRE single-digit backreference after group insertion."""
    orig = int(digit)
    mapped = group_map.get(orig)
    if mapped is None:
        return f'\\{digit}'
    if mapped > 9:
        raise SystemExit(
            f"ERROR: accent-insensitive search cannot remap '\\{orig}' "
            "past group 9; pass '-- -P' for PCRE."
        )
    return f'\\{mapped}'


def _escape_regex(text: str) -> str:
    return ''.join(f'\\{ch}' if ch in _REGEX_SPECIAL else ch for ch in text)


def _format_group(
    alternatives: list[str],
    *,
    non_capturing: bool = False,
) -> str:
    unique = list(dict.fromkeys(alternatives))
    if len(unique) == 1:
        return unique[0]
    prefix = '(?:' if non_capturing else '('
    return prefix + '|'.join(unique) + ')'


def _build_lookup(
    pairs: tuple[tuple[str, str], ...],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Build ascii -> [non_ascii, ...] and non_ascii -> [ascii, ...] maps."""
    ascii_to_non: dict[str, list[str]] = {}
    non_to_ascii: dict[str, list[str]] = {}
    for non_ascii, ascii_eq in pairs:
        non_low = non_ascii.lower()
        asc_low = ascii_eq.lower()
        ascii_to_non.setdefault(asc_low, [])
        if non_low not in ascii_to_non[asc_low]:
            ascii_to_non[asc_low].append(non_low)
        non_to_ascii.setdefault(non_low, [])
        if asc_low not in non_to_ascii[non_low]:
            non_to_ascii[non_low].append(asc_low)
    return ascii_to_non, non_to_ascii


def _expand_single_ascii(
    char: str,
    ascii_to_non: dict[str, list[str]],
    *,
    non_capturing: bool = False,
    ignore_case: bool = True,
) -> str:
    non_list = ascii_to_non.get(char.lower(), [])
    if not non_list:
        return char
    alts = [char]
    for non_ascii in non_list:
        if ignore_case:
            variants = _case_variants(non_ascii, ignore_case=True)
        elif char.isupper():
            variants = _upper_variants(non_ascii)
        else:
            variants = [non_ascii.lower()]
        alts.extend(_escape_regex(v) for v in variants)
    return _format_group(alts, non_capturing=non_capturing)


def _expand_multi_ascii(
    segment: str,
    ascii_to_non: dict[str, list[str]],
    *,
    non_capturing: bool = False,
    ignore_case: bool = True,
) -> str:
    non_list = ascii_to_non.get(segment.lower(), [])
    per_char = ''.join(
        _expand_single_ascii(
            ch,
            ascii_to_non,
            non_capturing=non_capturing,
            ignore_case=ignore_case,
        )
        for ch in segment
    )
    alts = [per_char]
    for non_ascii in non_list:
        if ignore_case:
            variants = _case_variants(non_ascii, ignore_case=True)
        elif segment.isupper():
            variants = _upper_variants(non_ascii)
        elif segment.islower():
            variants = [non_ascii.lower()]
        else:
            variants = []
        alts.extend(_escape_regex(v) for v in variants)
    return _format_group(alts, non_capturing=non_capturing)


def _expand_non_ascii(
    char: str,
    non_to_ascii: dict[str, list[str]],
    *,
    non_capturing: bool = False,
    ignore_case: bool = True,
) -> str:
    asc_list = non_to_ascii.get(char.lower(), [])
    alts = [
        _escape_regex(v) for v in _case_variants(char, ignore_case=ignore_case)
    ]
    for asc in asc_list:
        if ignore_case:
            alts.append(_escape_regex(asc))
        else:
            alts.append(_escape_regex(asc.upper() if char.isupper() else asc))
    return _format_group(alts, non_capturing=non_capturing)


def _starts_with_quantifier(
    pattern: str,
    idx: int,
    dialect: PatternDialect,
) -> bool:
    """Return True if a quantifier for the dialect begins at pattern[idx:]."""
    if idx >= len(pattern) or dialect is PatternDialect.FIXED:
        return False
    if dialect is PatternDialect.BRE:
        return pattern[idx] == '*' or pattern[idx : idx + 2] in {
            r'\?',
            r'\+',
            r'\{',
        }
    if pattern[idx] in {'*', '+', '?'}:
        return True
    return pattern[idx] == '{' and _INTERVAL_RE.match(pattern, idx) is not None


def _consume_bracket(
    pattern: str,
    idx: int,
    *,
    allow_escape: bool = False,
) -> tuple[str, int]:
    """Consume a [...] bracket expression starting at idx."""
    length = len(pattern)
    pos = idx + 1
    if pos < length and pattern[pos] == '^':
        pos += 1
    if pos < length and pattern[pos] == ']':
        pos += 1
    while pos < length:
        if allow_escape and pattern[pos] == '\\' and pos + 1 < length:
            pos += 2
            continue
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


def _consume_pcre_escape(pattern: str, idx: int) -> tuple[str, int]:
    """Consume a PCRE escape sequence starting with backslash at idx."""
    length = len(pattern)
    if idx + 1 >= length:
        return '\\', length
    nxt = pattern[idx + 1]
    if nxt == 'Q':
        end_q = pattern.find(r'\E', idx + 2)
        if end_q != -1:
            return pattern[idx : end_q + 2], end_q + 2
        return pattern[idx:], length
    if nxt == 'c' and idx + 2 < length:
        return pattern[idx : idx + 3], idx + 3
    for regex in (
        _PCRE_HEX_RE,
        _PCRE_BRACED_ESC_RE,
        _PCRE_SHORT_PROP_RE,
        _PCRE_BACKREF_RE,
    ):
        match = regex.match(pattern, idx)
        if match is not None:
            return match.group(0), match.end()
    return pattern[idx : idx + 2], idx + 2


def _consume_pcre_group_prefix(pattern: str, idx: int) -> tuple[str, int]:
    """Consume a PCRE (?...) or (*...) syntax prefix starting at idx."""
    if pattern[idx : idx + 2] == '(?':
        if pattern[idx + 2 : idx + 3] == '(':
            if pattern[idx + 3 : idx + 4] in {'?', '*'}:
                return '(?(', idx + 3
            close_pos = pattern.find(')', idx + 3)
            if close_pos != -1:
                return pattern[idx : close_pos + 1], close_pos + 1
            return '(?(', idx + 3
        for regex in _PCRE_GROUP_PREFIX_RES:
            match = regex.match(pattern, idx)
            if match is not None:
                return match.group(0), match.end()
        return '(?', idx + 2

    match = _PCRE_STAR_GROUP_PREFIX_RE.match(pattern, idx)
    if match is not None:
        return match.group(0), match.end()
    close_pos = pattern.find(')', idx + 2)
    if close_pos != -1:
        return pattern[idx : close_pos + 1], close_pos + 1
    return '(*', idx + 2


def _expand_letter_at(
    pattern: str,
    idx: int,
    *,
    expand_ascii: bool,
    expand_non: bool,
    ascii_to_non: dict[str, list[str]],
    non_to_ascii: dict[str, list[str]],
    multi_ascii_keys: list[str],
    dialect: PatternDialect,
    non_capturing: bool,
    ignore_case: bool,
) -> tuple[str, int] | None:
    """Expand an ASCII or non-ASCII letter at pattern[idx], or return None."""
    ch = pattern[idx]
    length = len(pattern)
    if ch.isascii() and ch.isalpha():
        if not expand_ascii:
            return ch, idx + 1
        for key in multi_ascii_keys:
            end = idx + len(key)
            if (
                end <= length
                and pattern[idx:end].lower() == key
                and not _starts_with_quantifier(pattern, end, dialect)
            ):
                return (
                    _expand_multi_ascii(
                        pattern[idx:end],
                        ascii_to_non,
                        non_capturing=non_capturing,
                        ignore_case=ignore_case,
                    ),
                    end,
                )
        return (
            _expand_single_ascii(
                ch,
                ascii_to_non,
                non_capturing=non_capturing,
                ignore_case=ignore_case,
            ),
            idx + 1,
        )

    if not ch.isascii() and ch.isalpha():
        if expand_non:
            return (
                _expand_non_ascii(
                    ch,
                    non_to_ascii,
                    non_capturing=non_capturing,
                    ignore_case=ignore_case,
                ),
                idx + 1,
            )
        return (
            _format_group(
                [
                    _escape_regex(v)
                    for v in _case_variants(ch, ignore_case=ignore_case)
                ],
                non_capturing=non_capturing,
            ),
            idx + 1,
        )

    return None


def _expand_fixed(
    pattern: str,
    *,
    expand_ascii: bool,
    expand_non: bool,
    ascii_to_non: dict[str, list[str]],
    non_to_ascii: dict[str, list[str]],
    multi_ascii_keys: list[str],
    ignore_case: bool,
) -> str:
    out: list[str] = []
    idx = 0
    length = len(pattern)
    while idx < length:
        expanded = _expand_letter_at(
            pattern,
            idx,
            expand_ascii=expand_ascii,
            expand_non=expand_non,
            ascii_to_non=ascii_to_non,
            non_to_ascii=non_to_ascii,
            multi_ascii_keys=multi_ascii_keys,
            dialect=PatternDialect.FIXED,
            non_capturing=False,
            ignore_case=ignore_case,
        )
        if expanded is not None:
            chunk, idx = expanded
            out.append(chunk)
        else:
            out.append(_escape_regex(pattern[idx]))
            idx += 1
    return ''.join(out)


def _expand_bre(
    pattern: str,
    *,
    expand_ascii: bool,
    expand_non: bool,
    ascii_to_non: dict[str, list[str]],
    non_to_ascii: dict[str, list[str]],
    multi_ascii_keys: list[str],
    ignore_case: bool,
) -> str:
    """Translate a POSIX/GNU BRE pattern to ERE while expanding diacritics."""
    out: list[str] = []
    idx = 0
    length = len(pattern)
    at_subexpr_start = True
    after_caret_anchor = False
    user_groups = 0
    emitted_groups = 0
    group_map: dict[int, int] = {}

    while idx < length:
        ch = pattern[idx]

        if ch == '[':
            chunk, idx = _consume_bracket(pattern, idx, allow_escape=False)
            out.append(chunk)
            at_subexpr_start = False
            after_caret_anchor = False
            continue

        if ch == '\\':
            if idx + 1 >= length:
                out.append('\\')
                idx += 1
                continue
            nxt = pattern[idx + 1]
            if nxt == '(':
                user_groups += 1
                emitted_groups += 1
                group_map[user_groups] = emitted_groups
                out.append('(')
                at_subexpr_start = True
                after_caret_anchor = False
            elif nxt == '|':
                out.append('|')
                at_subexpr_start = True
                after_caret_anchor = False
            elif nxt in {')', '+', '?', '{', '}'}:
                out.append(nxt)
                at_subexpr_start = False
                after_caret_anchor = False
            elif nxt in '123456789':
                out.append(_remap_backref(nxt, group_map))
                at_subexpr_start = False
                after_caret_anchor = False
            else:
                out.append(pattern[idx : idx + 2])
                at_subexpr_start = False
                after_caret_anchor = False
            idx += 2
            continue

        if ch == '^':
            if at_subexpr_start:
                out.append('^')
                after_caret_anchor = True
            else:
                out.append(r'\^')
                after_caret_anchor = False
            at_subexpr_start = False
            idx += 1
            continue

        if ch == '$':
            is_anchor = idx + 1 == length or pattern[idx + 1 : idx + 3] in {
                r'\)',
                r'\|',
            }
            out.append('$' if is_anchor else r'\$')
            at_subexpr_start = False
            after_caret_anchor = False
            idx += 1
            continue

        if ch == '*':
            out.append(
                r'\*' if at_subexpr_start or after_caret_anchor else '*'
            )
            at_subexpr_start = False
            after_caret_anchor = False
            idx += 1
            continue

        if ch in _BRE_LITERAL_TO_ESCAPE:
            out.append(f'\\{ch}')
            at_subexpr_start = False
            after_caret_anchor = False
            idx += 1
            continue

        expanded = _expand_letter_at(
            pattern,
            idx,
            expand_ascii=expand_ascii,
            expand_non=expand_non,
            ascii_to_non=ascii_to_non,
            non_to_ascii=non_to_ascii,
            multi_ascii_keys=multi_ascii_keys,
            dialect=PatternDialect.BRE,
            non_capturing=False,
            ignore_case=ignore_case,
        )
        if expanded is not None:
            chunk, idx = expanded
            emitted_groups += _count_capturing_groups(chunk)
            out.append(chunk)
        else:
            out.append(ch)
            idx += 1
        at_subexpr_start = False
        after_caret_anchor = False

    return ''.join(out)


def _expand_ere_or_pcre(
    pattern: str,
    *,
    dialect: PatternDialect,
    expand_ascii: bool,
    expand_non: bool,
    ascii_to_non: dict[str, list[str]],
    non_to_ascii: dict[str, list[str]],
    multi_ascii_keys: list[str],
    ignore_case: bool,
) -> str:
    is_pcre = dialect is PatternDialect.PCRE
    out: list[str] = []
    idx = 0
    length = len(pattern)
    user_groups = 0
    emitted_groups = 0
    group_map: dict[int, int] = {}

    while idx < length:
        ch = pattern[idx]

        if ch == '[':
            chunk, idx = _consume_bracket(pattern, idx, allow_escape=is_pcre)
            out.append(chunk)
            continue

        if ch == '\\':
            if is_pcre:
                chunk, idx = _consume_pcre_escape(pattern, idx)
                out.append(chunk)
            elif idx + 1 < length:
                nxt = pattern[idx + 1]
                if nxt in '123456789':
                    out.append(_remap_backref(nxt, group_map))
                else:
                    out.append(pattern[idx : idx + 2])
                idx += 2
            else:
                out.append('\\')
                idx += 1
            continue

        if is_pcre and pattern[idx : idx + 2] in {'(?', '(*'}:
            chunk, idx = _consume_pcre_group_prefix(pattern, idx)
            out.append(chunk)
            continue

        if not is_pcre and ch == '(':
            user_groups += 1
            emitted_groups += 1
            group_map[user_groups] = emitted_groups
            out.append('(')
            idx += 1
            continue

        expanded = _expand_letter_at(
            pattern,
            idx,
            expand_ascii=expand_ascii,
            expand_non=expand_non,
            ascii_to_non=ascii_to_non,
            non_to_ascii=non_to_ascii,
            multi_ascii_keys=multi_ascii_keys,
            dialect=dialect,
            non_capturing=is_pcre,
            ignore_case=ignore_case,
        )
        if expanded is not None:
            chunk, idx = expanded
            if not is_pcre:
                emitted_groups += _count_capturing_groups(chunk)
            out.append(chunk)
        else:
            out.append(ch)
            idx += 1

    return ''.join(out)


def expand_pattern(
    pattern: str,
    *,
    mode: AccentMode = AccentMode.BOTH,
    pairs: tuple[tuple[str, str], ...] | None = None,
    dialect: PatternDialect = PatternDialect.ERE,
    ignore_case: bool = True,
) -> str:
    r"""Expand a pattern to match ASCII/non-ASCII equivalents.

    Respects the input regex or fixed-string dialect:

    - ``BRE`` and ``FIXED`` patterns are converted into equivalent POSIX ERE
      patterns so alternation groups work portably without changing BRE or
      fixed-string semantics.
    - ``ERE`` patterns stay POSIX ERE.
    - ``PCRE`` patterns stay PCRE2, using non-capturing ``(?:...)`` groups and
      preserving PCRE syntax such as ``(?i)``, ``(?P<name>...)``, ``\p{...}``,
      and ``\Q...\E``.
    """
    active_pairs = get_default_latin_pairs() if pairs is None else pairs
    ascii_to_non, non_to_ascii = _build_lookup(active_pairs)

    expand_ascii = mode in {AccentMode.BOTH, AccentMode.TO_NON_ASCII}
    expand_non = mode in {AccentMode.BOTH, AccentMode.TO_ASCII}
    multi_ascii_keys = sorted(
        (k for k in ascii_to_non if len(k) > 1),
        key=len,
        reverse=True,
    )

    if dialect is PatternDialect.FIXED:
        return _expand_fixed(
            pattern,
            expand_ascii=expand_ascii,
            expand_non=expand_non,
            ascii_to_non=ascii_to_non,
            non_to_ascii=non_to_ascii,
            multi_ascii_keys=multi_ascii_keys,
            ignore_case=ignore_case,
        )
    if dialect is PatternDialect.BRE:
        return _expand_bre(
            pattern,
            expand_ascii=expand_ascii,
            expand_non=expand_non,
            ascii_to_non=ascii_to_non,
            non_to_ascii=non_to_ascii,
            multi_ascii_keys=multi_ascii_keys,
            ignore_case=ignore_case,
        )
    return _expand_ere_or_pcre(
        pattern,
        dialect=dialect,
        expand_ascii=expand_ascii,
        expand_non=expand_non,
        ascii_to_non=ascii_to_non,
        non_to_ascii=non_to_ascii,
        multi_ascii_keys=multi_ascii_keys,
        ignore_case=ignore_case,
    )
