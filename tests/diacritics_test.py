from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

import pytest

from pyzet.diacritics import BUILTIN_LANGUAGES
from pyzet.diacritics import AccentMode
from pyzet.diacritics import expand_pattern
from pyzet.diacritics import get_default_latin_pairs
from pyzet.diacritics import resolve_pairs

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def grep_repo(tmp_path: Path) -> Path:
    subprocess.run(
        ['git', 'init', '-q', tmp_path.as_posix()],
        check=True,
    )
    return tmp_path


def _matches(repo: Path, pattern: str, text: str) -> bool:
    note = repo / 'note.txt'
    # A CR before the newline would change what '$' matches on Windows.
    note.write_text(text + '\n', encoding='utf-8', newline='\n')
    subprocess.run(
        ['git', '-C', repo.as_posix(), 'add', 'note.txt'],
        check=True,
    )
    res = subprocess.run(
        [
            'git',
            '-C',
            repo.as_posix(),
            'grep',
            '-I',
            '--ignore-case',
            '--basic-regexp',
            '-e',
            pattern,
            '--',
            'note.txt',
        ],
        capture_output=True,
        check=False,
    )
    assert res.returncode in (0, 1), res.stderr
    return res.returncode == 0


def test_expand_pattern_uses_basic_regex_groups():
    pairs = BUILTIN_LANGUAGES['pl']
    expanded = expand_pattern('z', pairs=pairs)
    assert expanded.startswith(r'\(')
    assert r'\|' in expanded
    assert '(' not in expanded.replace(r'\(', '')
    assert r'\s' in expand_pattern(r'^#\s.*', pairs=pairs)
    assert r'\b' in expand_pattern(r'\bz', pairs=pairs)


def test_polish_two_way_matching(grep_repo):
    pairs = BUILTIN_LANGUAGES['pl']

    pat_from_ascii = expand_pattern(
        'zolta ges', mode=AccentMode.BOTH, pairs=pairs
    )
    assert _matches(grep_repo, pat_from_ascii, 'żółta gęś')
    assert _matches(grep_repo, pat_from_ascii, 'ŻÓŁTA GĘŚ')
    assert _matches(grep_repo, pat_from_ascii, 'zolta ges')

    pat_from_polish = expand_pattern(
        'żółta gęś', mode=AccentMode.BOTH, pairs=pairs
    )
    assert _matches(grep_repo, pat_from_polish, 'żółta gęś')
    assert _matches(grep_repo, pat_from_polish, 'ŻÓŁTA GĘŚ')
    assert _matches(grep_repo, pat_from_polish, 'zolta ges')
    assert _matches(grep_repo, pat_from_polish, 'ZOLTA GES')


def test_polish_distinct_diacritics_do_not_cross_match(grep_repo):
    pairs = BUILTIN_LANGUAGES['pl']

    pat_z = expand_pattern('z', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(grep_repo, pat_z, 'z')
    assert _matches(grep_repo, pat_z, 'ź')
    assert _matches(grep_repo, pat_z, 'ż')
    assert _matches(grep_repo, pat_z, 'Ź')
    assert _matches(grep_repo, pat_z, 'Ż')

    pat_z_dot = expand_pattern('ż', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(grep_repo, pat_z_dot, 'ż')
    assert _matches(grep_repo, pat_z_dot, 'Ż')
    assert _matches(grep_repo, pat_z_dot, 'z')
    assert not _matches(grep_repo, pat_z_dot, 'ź')
    assert not _matches(grep_repo, pat_z_dot, 'Ź')

    pat_z_acute = expand_pattern('ź', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(grep_repo, pat_z_acute, 'ź')
    assert _matches(grep_repo, pat_z_acute, 'Ź')
    assert _matches(grep_repo, pat_z_acute, 'z')
    assert not _matches(grep_repo, pat_z_acute, 'ż')
    assert not _matches(grep_repo, pat_z_acute, 'Ż')


def test_one_way_modes(grep_repo):
    pairs = BUILTIN_LANGUAGES['pl']

    assert _matches(
        grep_repo,
        expand_pattern('zolta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'żółta',
    )
    assert not _matches(
        grep_repo,
        expand_pattern('żółta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'zolta',
    )
    assert _matches(
        grep_repo,
        expand_pattern('żółta', mode=AccentMode.TO_NON_ASCII, pairs=pairs),
        'ŻÓŁTA',
    )

    assert _matches(
        grep_repo,
        expand_pattern('żółta', mode=AccentMode.TO_ASCII, pairs=pairs),
        'zolta',
    )
    assert not _matches(
        grep_repo,
        expand_pattern('zolta', mode=AccentMode.TO_ASCII, pairs=pairs),
        'żółta',
    )


def test_german_multi_char_eszett_two_way(grep_repo):
    pairs = BUILTIN_LANGUAGES['de']

    pat_ss = expand_pattern('strasse', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(grep_repo, pat_ss, 'Straße')
    assert _matches(grep_repo, pat_ss, 'STRAẞE')
    assert _matches(grep_repo, pat_ss, 'strasse')
    assert _matches(grep_repo, pat_ss, 'STRASSE')

    pat_eszett = expand_pattern('straße', mode=AccentMode.BOTH, pairs=pairs)
    assert _matches(grep_repo, pat_eszett, 'Straße')
    assert _matches(grep_repo, pat_eszett, 'STRAẞE')
    assert _matches(grep_repo, pat_eszett, 'strasse')
    assert _matches(grep_repo, pat_eszett, 'STRASSE')


def test_default_latin_table_covers_multiple_languages(grep_repo):
    assert _matches(
        grep_repo, expand_pattern('zazolc gesla jazn'), 'Zażółć gęślą jaźń.'
    )
    assert _matches(grep_repo, expand_pattern('strasse'), 'Straße')
    assert _matches(grep_repo, expand_pattern('cafe resume'), 'Café résumé')
    assert _matches(grep_repo, expand_pattern('manana'), 'mañana')
    assert _matches(grep_repo, expand_pattern('si'), 'și')
    assert _matches(grep_repo, expand_pattern('ti'), 'ți')
    assert _matches(grep_repo, expand_pattern('e'), 'ế')


def test_default_latin_table_includes_romanian_and_vietnamese():
    pairs = get_default_latin_pairs()
    assert ('ș', 's') in pairs
    assert ('ț', 't') in pairs
    assert ('ế', 'e') in pairs


def test_preserves_regex_escapes_and_character_classes(grep_repo):
    pairs = BUILTIN_LANGUAGES['pl']
    expanded = expand_pattern(r'^zazolc\s[a-z][a-z]*$', pairs=pairs)
    assert r'\s' in expanded
    assert '[a-z]' in expanded
    assert _matches(grep_repo, expanded, 'Zażółć abc')


def test_resolve_pairs_custom_mapping_extends_default_table(grep_repo):
    pairs = resolve_pairs(custom_mappings={'ß': 'ss'})
    assert ('ż', 'z') in pairs
    assert ('ó', 'o') in pairs
    assert ('ł', 'l') in pairs
    assert ('ß', 'ss') in pairs
    assert _matches(grep_repo, expand_pattern('zolta', pairs=pairs), 'żółta')

    extended = resolve_pairs(custom_mappings={'ä': 'ae'})
    assert ('ä', 'ae') in extended
    assert ('ż', 'z') in extended
    assert _matches(grep_repo, expand_pattern('kaese', pairs=extended), 'Käse')
    assert _matches(
        grep_repo, expand_pattern('zolta', pairs=extended), 'żółta'
    )


def test_resolve_pairs_combines_languages_and_custom():
    pairs = resolve_pairs(languages=('pl',), custom_mappings={'ß': 'ss'})
    assert ('ł', 'l') in pairs
    assert ('ß', 'ss') in pairs
    assert ('ñ', 'n') not in pairs


def test_resolve_pairs_unknown_language_exits():
    with pytest.raises(SystemExit, match="unsupported grep language 'xx'"):
        resolve_pairs(languages=('xx',))


@pytest.mark.parametrize(
    'mappings',
    [
        {'': 'a'},
        {'ä': ''},
        {'’': "'"},
        {'€': 'eur'},
        {'ss': 'ß'},
        {'a': 'ä'},
    ],
)
def test_resolve_pairs_unsupported_custom_mapping_exits(mappings):
    with pytest.raises(SystemExit, match='grep_mappings'):
        resolve_pairs(custom_mappings=mappings)


def test_multi_char_group_quantifiers_bre(grep_repo):
    pat_ss_star = expand_pattern('^ss*$')
    assert _matches(grep_repo, pat_ss_star, 's')
    assert _matches(grep_repo, pat_ss_star, 'ss')
    assert not _matches(grep_repo, pat_ss_star, '')

    # In BRE, '?' is literal while '\?' is a quantifier.
    pat_literal_q = expand_pattern('class?')
    assert _matches(grep_repo, pat_literal_q, 'class?')
    assert _matches(grep_repo, pat_literal_q, 'claß?')
    assert not _matches(grep_repo, pat_literal_q, 'clasp')

    pat_quant_q = expand_pattern(r'class\?')
    assert _matches(grep_repo, pat_quant_q, 'class')
    assert _matches(grep_repo, pat_quant_q, 'clasp')
    assert not _matches(grep_repo, pat_quant_q, 'clam')


def test_bre_preserves_basic_regex_dialect(grep_repo):
    pat_paren = expand_pattern('foo(')
    assert _matches(grep_repo, pat_paren, 'foo(bar)')
    assert _matches(grep_repo, pat_paren, 'fóó(bar)')

    pat_literals = expand_pattern('a+b?c|d{2}(x)')
    assert _matches(grep_repo, pat_literals, 'a+b?c|d{2}(x)')
    assert _matches(grep_repo, pat_literals, 'ą+b?ć|d{2}(x)')
    assert not _matches(grep_repo, pat_literals, 'ab')

    pat_group = expand_pattern(r'\(zolta\|ges\)')
    assert _matches(grep_repo, pat_group, 'żółta')
    assert _matches(grep_repo, pat_group, 'gęś')

    pat_anchors = expand_pattern('^zolta$')
    assert _matches(grep_repo, pat_anchors, 'żółta')
    assert not _matches(grep_repo, pat_anchors, 'x żółta')

    pat_mid_caret_dollar = expand_pattern('a^b$c')
    assert _matches(grep_repo, pat_mid_caret_dollar, 'ą^b$ć')

    pat_leading_star = expand_pattern('*zolta')
    assert _matches(grep_repo, pat_leading_star, '*żółta')
    assert not _matches(grep_repo, pat_leading_star, 'żółta')

    pat_bracket = expand_pattern(r'[\]z')
    assert pat_bracket.startswith(r'[\]')
    assert 'ż' in pat_bracket


def test_bre_remap_backreferences(grep_repo):
    pairs = BUILTIN_LANGUAGES['pl']

    pat_bre = expand_pattern(r'a\(foo\)\1', pairs=pairs)
    assert _matches(grep_repo, pat_bre, 'afoofoo')
    assert _matches(grep_repo, pat_bre, 'ąfóófóó')
    assert not _matches(grep_repo, pat_bre, 'afooa')

    with pytest.raises(SystemExit, match='group 9'):
        expand_pattern('a' * 9 + r'\(x\)\1', pairs=pairs)
