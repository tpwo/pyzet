from __future__ import annotations

import re

import pytest

from pyzet.diacritics import BUILTIN_LANGUAGES
from pyzet.diacritics import AccentMode
from pyzet.diacritics import PatternDialect
from pyzet.diacritics import expand_pattern
from pyzet.diacritics import resolve_pairs


def _matches(pattern: str, text: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def test_polish_two_way_matching():
    pairs = BUILTIN_LANGUAGES['pl']

    pat_from_ascii = expand_pattern(
        'zolta ges', mode=AccentMode.BOTH, pairs=pairs
    )
    assert _matches(pat_from_ascii, 'żółta gęś')
    assert _matches(pat_from_ascii, 'ŻÓŁTA GĘŚ')
    assert _matches(pat_from_ascii, 'zolta ges')

    pat_from_polish = expand_pattern(
        'żółta gęś', mode=AccentMode.BOTH, pairs=pairs
    )
    assert _matches(pat_from_polish, 'żółta gęś')
    assert _matches(pat_from_polish, 'ŻÓŁTA GĘŚ')
    assert _matches(pat_from_polish, 'zolta ges')
    assert _matches(pat_from_polish, 'ZOLTA GES')


def test_polish_distinct_diacritics_do_not_cross_match():
    pairs = BUILTIN_LANGUAGES['pl']

    # Searching ASCII 'z' matches z, ź and ż.
    pat_z = expand_pattern('z', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(pat_z, 'z')
    assert _matches(pat_z, 'ź')
    assert _matches(pat_z, 'ż')
    assert _matches(pat_z, 'Ź')
    assert _matches(pat_z, 'Ż')

    # Searching 'ż' matches ż and z, NOT ź.
    pat_z_dot = expand_pattern('ż', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(pat_z_dot, 'ż')
    assert _matches(pat_z_dot, 'Ż')
    assert _matches(pat_z_dot, 'z')
    assert not _matches(pat_z_dot, 'ź')
    assert not _matches(pat_z_dot, 'Ź')

    # Searching 'ź' matches ź and z, NOT ż.
    pat_z_acute = expand_pattern('ź', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(pat_z_acute, 'ź')
    assert _matches(pat_z_acute, 'Ź')
    assert _matches(pat_z_acute, 'z')
    assert not _matches(pat_z_acute, 'ż')
    assert not _matches(pat_z_acute, 'Ż')


def test_one_way_modes():
    pairs = BUILTIN_LANGUAGES['pl']

    # to-non-ascii: ASCII matches diacritics, diacritics stay strict.
    assert _matches(
        expand_pattern('zolta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'żółta',
    )
    assert not _matches(
        expand_pattern('żółta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'zolta',
    )
    assert _matches(
        expand_pattern('żółta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'ŻÓŁTA',
    )

    # to-ascii: diacritics match ASCII, ASCII stays strict.
    assert _matches(
        expand_pattern('żółta', mode=AccentMode.TO_ASCII, pairs=pairs),
        'zolta',
    )
    assert not _matches(
        expand_pattern('zolta', mode=AccentMode.TO_ASCII, pairs=pairs),
        'żółta',
    )


def test_german_multi_char_eszett_two_way():
    pairs = BUILTIN_LANGUAGES['de']

    pat_ss = expand_pattern('strasse', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(pat_ss, 'Straße')
    assert _matches(pat_ss, 'STRAẞE')
    assert _matches(pat_ss, 'strasse')
    assert _matches(pat_ss, 'STRASSE')

    pat_eszett = expand_pattern('straße', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(pat_eszett, 'Straße')
    assert _matches(pat_eszett, 'STRAẞE')
    assert _matches(pat_eszett, 'strasse')
    assert _matches(pat_eszett, 'STRASSE')


def test_default_latin_table_covers_multiple_languages():
    assert _matches(expand_pattern('zazolc gesla jazn'), 'Zażółć gęślą jaźń.')
    assert _matches(expand_pattern('strasse'), 'Straße')
    assert _matches(expand_pattern('cafe resume'), 'Café résumé')
    assert _matches(expand_pattern('manana'), 'mañana')


def test_preserves_regex_escapes_and_character_classes():
    pairs = BUILTIN_LANGUAGES['pl']
    expanded = expand_pattern(r'^zazolc\s+[a-z]+$', pairs=pairs)
    assert r'\s+' in expanded
    assert '[a-z]+' in expanded
    assert _matches(expanded, 'Zażółć   abc')


def test_resolve_pairs_custom_mapping_extends_default_table():
    pairs = resolve_pairs(custom_mappings={'ß': 'ss'})
    assert ('ż', 'z') in pairs
    assert ('ó', 'o') in pairs
    assert ('ł', 'l') in pairs
    assert ('ß', 'ss') in pairs
    assert _matches(expand_pattern('zolta', pairs=pairs), 'żółta')

    extended = resolve_pairs(custom_mappings={'ä': 'ae'})
    assert ('ä', 'ae') in extended
    assert ('ż', 'z') in extended
    assert _matches(expand_pattern('kaese', pairs=extended), 'Käse')
    assert _matches(expand_pattern('zolta', pairs=extended), 'żółta')


def test_resolve_pairs_combines_languages_and_custom():
    pairs = resolve_pairs(languages=('pl',), custom_mappings={'ß': 'ss'})
    assert ('ł', 'l') in pairs
    assert ('ß', 'ss') in pairs
    assert ('ñ', 'n') not in pairs


def test_resolve_pairs_unknown_language_exits():
    with pytest.raises(SystemExit, match="unsupported grep language 'xx'"):
        resolve_pairs(languages=('xx',))


def test_resolve_pairs_empty_custom_mapping_exits():
    with pytest.raises(SystemExit, match='must be non-empty'):
        resolve_pairs(custom_mappings={'': 'a'})
    with pytest.raises(SystemExit, match='must be non-empty'):
        resolve_pairs(custom_mappings={'ä': ''})


def test_multi_char_group_quantifiers_ere():
    pat_class_opt = expand_pattern('class?', dialect=PatternDialect.ERE)
    assert _matches(pat_class_opt, 'class')
    assert _matches(pat_class_opt, 'clasp')
    assert not _matches(pat_class_opt, 'clam')

    pat_ss_star = expand_pattern('^ss*$', dialect=PatternDialect.ERE)
    assert _matches(pat_ss_star, 's')
    assert _matches(pat_ss_star, 'ss')
    assert _matches(pat_ss_star, 'sss')
    assert not _matches(pat_ss_star, '')

    pat_ss_plus = expand_pattern('^ss+$', dialect=PatternDialect.ERE)
    assert _matches(pat_ss_plus, 'ss')
    assert _matches(pat_ss_plus, 'sss')
    assert not _matches(pat_ss_plus, 's')

    pat_ss_bound = expand_pattern('^ss{2}$', dialect=PatternDialect.ERE)
    assert _matches(pat_ss_bound, 'sss')
    assert not _matches(pat_ss_bound, 'ss')
    assert not _matches(pat_ss_bound, 'ßß')

    # Quantifier after a different character still allows 'ss' -> 'ß'.
    pat_classes = expand_pattern('classes?', dialect=PatternDialect.ERE)
    assert _matches(pat_classes, 'claße')
    assert _matches(pat_classes, 'claßes')


def test_multi_char_group_quantifiers_bre():
    pat_ss_star = expand_pattern('^ss*$', dialect=PatternDialect.BRE)
    assert _matches(pat_ss_star, 's')
    assert _matches(pat_ss_star, 'ss')
    assert not _matches(pat_ss_star, '')

    # In BRE, '?' is literal while '\?' is a quantifier.
    pat_literal_q = expand_pattern('class?', dialect=PatternDialect.BRE)
    assert _matches(pat_literal_q, 'class?')
    assert _matches(pat_literal_q, 'claß?')
    assert not _matches(pat_literal_q, 'clasp')

    pat_quant_q = expand_pattern(r'class\?', dialect=PatternDialect.BRE)
    assert _matches(pat_quant_q, 'class')
    assert _matches(pat_quant_q, 'clasp')
    assert not _matches(pat_quant_q, 'clam')


def test_bre_preserves_basic_regex_dialect():
    pat_paren = expand_pattern('foo(', dialect=PatternDialect.BRE)
    assert _matches(pat_paren, 'foo(bar)')
    assert _matches(pat_paren, 'fóó(bar)')

    pat_literals = expand_pattern('a+b?c|d{2}(x)', dialect=PatternDialect.BRE)
    assert _matches(pat_literals, 'a+b?c|d{2}(x)')
    assert _matches(pat_literals, 'ą+b?ć|d{2}(x)')
    assert not _matches(pat_literals, 'ab')

    pat_group = expand_pattern(r'\(zolta\|ges\)', dialect=PatternDialect.BRE)
    assert _matches(pat_group, 'żółta')
    assert _matches(pat_group, 'gęś')

    pat_anchors = expand_pattern('^zolta$', dialect=PatternDialect.BRE)
    assert _matches(pat_anchors, 'żółta')
    assert not _matches(pat_anchors, 'x żółta')

    pat_mid_caret_dollar = expand_pattern('a^b$c', dialect=PatternDialect.BRE)
    assert _matches(pat_mid_caret_dollar, 'ą^b$ć')

    pat_leading_star = expand_pattern('*zolta', dialect=PatternDialect.BRE)
    assert _matches(pat_leading_star, '*żółta')
    assert not _matches(pat_leading_star, 'żółta')

    # Backslash inside POSIX bracket expression is literal, not an escape,
    # so '[\]' closes the bracket and the following 'z' is expanded.
    pat_bracket = expand_pattern(r'[\]z', dialect=PatternDialect.BRE)
    assert pat_bracket.startswith(r'[\](')
    assert 'ż' in pat_bracket


def test_pcre_preserves_inline_flags_and_constructs():
    pairs = BUILTIN_LANGUAGES['pl']

    pat_flags = expand_pattern(
        '(?i)zolta', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_flags.startswith('(?i)')
    assert _matches(pat_flags, 'żółta')
    assert _matches(pat_flags, 'ŻÓŁTA')

    pat_scoped = expand_pattern(
        '(?i:zolta)', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_scoped.startswith('(?i:')
    assert _matches(pat_scoped, 'żółta')

    pat_named = expand_pattern(
        r'(?P<w>zolta)\s+(?P=w)', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert '(?P<w>' in pat_named
    assert '(?P=w)' in pat_named
    assert _matches(pat_named, 'żółta żółta')

    # Non-capturing expansion preserves numbered backreferences.
    pat_backref = expand_pattern(
        r'(zolta) \1', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert _matches(pat_backref, 'żółta żółta')

    pat_comment = expand_pattern(
        '(?#note about a)zolta', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_comment.startswith('(?#note about a)')
    assert _matches(pat_comment, 'żółta')

    pat_prop = expand_pattern(
        r'\p{Latin}+ zolta', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_prop.startswith(r'\p{Latin}+ ')

    pat_quote = expand_pattern(
        r'\Qzolta\E', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_quote == r'\Qzolta\E'

    pat_verb = expand_pattern(
        '(*UTF)zolta', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_verb.startswith('(*UTF)')

    pat_bracket = expand_pattern(
        r'[\]z]olta', pairs=pairs, dialect=PatternDialect.PCRE
    )
    assert pat_bracket.startswith(r'[\]z]')
    assert _matches(pat_bracket, ']ółta')


def test_fixed_dialect_escapes_all_metacharacters():
    pat = expand_pattern('zolta (a+b) [c]?', dialect=PatternDialect.FIXED)
    assert _matches(pat, 'żółta (ą+b) [ć]?')
    assert not _matches(pat, 'żółta a+b c')

    pat_class = expand_pattern('class?', dialect=PatternDialect.FIXED)
    assert _matches(pat_class, 'class?')
    assert _matches(pat_class, 'claß?')
    assert not _matches(pat_class, 'clasp')


def test_bre_and_ere_remap_backreferences():
    pairs = BUILTIN_LANGUAGES['pl']

    pat_bre = expand_pattern(
        r'a\(foo\)\1', pairs=pairs, dialect=PatternDialect.BRE
    )
    assert _matches(pat_bre, 'afoofoo')
    assert _matches(pat_bre, 'ąfóófóó')
    assert not _matches(pat_bre, 'afooa')

    pat_ere = expand_pattern(
        r'a(foo)\1', pairs=pairs, dialect=PatternDialect.ERE
    )
    assert _matches(pat_ere, 'afoofoo')
    assert _matches(pat_ere, 'ąfóófóó')
    assert not _matches(pat_ere, 'afooa')

    # Exceeding POSIX's single-digit backreference limit fails cleanly.
    with pytest.raises(SystemExit, match='group 9'):
        expand_pattern(
            r'aaaaaaaaa\(x\)\1', pairs=pairs, dialect=PatternDialect.BRE
        )


def test_case_sensitive_expansion_respects_case():
    pairs = BUILTIN_LANGUAGES['pl']

    pat_lower = expand_pattern(
        'zolta', pairs=pairs, dialect=PatternDialect.BRE, ignore_case=False
    )
    assert re.search(pat_lower, 'żółta') is not None
    assert re.search(pat_lower, 'Żółta') is None

    pat_upper = expand_pattern(
        'Zolta', pairs=pairs, dialect=PatternDialect.BRE, ignore_case=False
    )
    assert re.search(pat_upper, 'Żółta') is not None
    assert re.search(pat_upper, 'żółta') is None

    pat_non = expand_pattern(
        'Żółta', pairs=pairs, dialect=PatternDialect.BRE, ignore_case=False
    )
    assert re.search(pat_non, 'Zolta') is not None
    assert re.search(pat_non, 'zolta') is None
