from __future__ import annotations

import subprocess
from pathlib import Path
from unittest import mock

import pytest

import pyzet.constants as const
import pyzet.grep
from pyzet.main import main

GREP_CMD = ('--config', f'testing/{const.CONFIG_FILE}', 'grep')


def test_grep(capfd):
    main([*GREP_CMD, 'zet'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
# Zet test entry

20211016223643/README.md
# Another zet test entry

20220101220852/README.md
# Zettel with UTF-8
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_title(capfd):
    main([*GREP_CMD, '--title', 'Hello'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
# Zet test entry
Hello there!

20211016223643/README.md
# Another zet test entry
Hello everyone
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_line_number(capfd):
    main([*GREP_CMD, '--line-number', 'Hello'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
3:Hello there!

20211016223643/README.md
3:Hello everyone
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_title_and_line_number(capfd):
    main([*GREP_CMD, '--title', '--line-number', 'Hello'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
1:# Zet test entry
3:Hello there!

20211016223643/README.md
1:# Another zet test entry
3:Hello everyone
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_matches_in_file(capfd):
    main([*GREP_CMD, 'test'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
# Zet test entry
    #test-tag #another-tag  #tag-after-two-spaces

20211016223643/README.md
# Another zet test entry
    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_matches_in_file_title(capfd):
    # Title matches searched pattern, so --title doesn't make a difference.
    main([*GREP_CMD, '--title', 'test'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
# Zet test entry
    #test-tag #another-tag  #tag-after-two-spaces

20211016223643/README.md
# Another zet test entry
    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_matches_in_file_line_number(capfd):
    main([*GREP_CMD, '--line-number', 'test'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
1:# Zet test entry
7:    #test-tag #another-tag  #tag-after-two-spaces

20211016223643/README.md
1:# Another zet test entry
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_matches_in_file_title_and_line_number(capfd):
    # Title matches searched pattern, so --title doesn't make a difference.
    main([*GREP_CMD, '--title', '--line-number', 'test'])

    out, err = capfd.readouterr()
    expected = """\
20211016205158/README.md
1:# Zet test entry
7:    #test-tag #another-tag  #tag-after-two-spaces

20211016223643/README.md
1:# Another zet test entry
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_two_patterns(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
Hello everyone
    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_three_patterns(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', 'zet'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
# Another zet test entry
Hello everyone
    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_three_patterns_verbose(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', '--', '--or', '-e', 'zet'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
# Another zet test entry
Hello everyone
    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_two_patterns_line_number(capfd):
    main([*GREP_CMD, '--line-number', 'everyone', 'test-tag'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_two_patterns_line_number_last(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', '--line-number'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_two_patterns_error_argparse(capfd):
    with pytest.raises(SystemExit):
        main([*GREP_CMD, 'everyone', '--line-number', 'test-tag'])

    out, err = capfd.readouterr()
    assert out == ''
    assert err.endswith('pyzet: error: unrecognized arguments: test-tag\n')


def test_grep_two_patterns_error_argparse_weird(capfd):
    # I'm not sure why it fails, but it does, so this test confirms it.
    with pytest.raises(SystemExit):
        main([*GREP_CMD, 'everyone', 'test-tag', '-n', '--', '--no-color'])

    out, err = capfd.readouterr()
    assert out == ''
    assert err.endswith(
        'pyzet: error: unrecognized arguments: -- --no-color\n'
    )


def test_grep_title_with_options_error_weird(capfd):
    # I'm not sure why it fails, but it does, so this test confirms it.
    #
    # The only difference between this one and test_grep_title_with_options()
    # is the order of arguments.
    with pytest.raises(SystemExit):
        main([*GREP_CMD, 'everyone', '-t', '--', '--or', '-e', 'test-tag'])

    out, err = capfd.readouterr()
    assert out == ''
    assert err.endswith(
        'pyzet: error: unrecognized arguments: -- --or -e test-tag\n'
    )


def test_grep_two_patterns_line_number_verbose(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', '--', '--line-number'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_patterns_line_number(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', '--', '-n', '--or', '-e', 'zet'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
1:# Another zet test entry
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_multiple_patterns_line_number_different_order(capfd):
    main([*GREP_CMD, 'everyone', 'test-tag', '--', '--or', '-e', 'zet', '-n'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
1:# Another zet test entry
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_with_option_and_pattern(capfd):
    # --and means that matching line should always have its pattern
    main([*GREP_CMD, '-t', 'zet', '--', '--and', '-e', 'another'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
# Another zet test entry
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_line_number_with_options(capfd):
    main([*GREP_CMD, '-n', 'everyone', '--', '--or', '-e', 'test-tag'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_title_and_line_number_with_options(capfd):
    main([*GREP_CMD, '-tn', 'everyone', '--', '--or', '-e', 'test-tag'])

    out, err = capfd.readouterr()
    expected = """\
20211016223643/README.md
1:# Another zet test entry
3:Hello everyone
7:    #test-tag
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_accent_insensitive_ascii_finds_polish(capfd):
    main([*GREP_CMD, '-a', 'zazolc gesla jazn'])

    out, err = capfd.readouterr()
    expected = """\
20220101220852/README.md
Zażółć gęślą jaźń.
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def test_grep_accent_insensitive_respects_distinct_diacritics(capfd):
    # 'zaźółć' must not match 'Zażółć' because ź and ż are distinct letters.
    rc = main([*GREP_CMD, '-a', 'zaźółć'])
    out, err = capfd.readouterr()
    assert rc == 1
    assert out == ''
    assert err == ''


def test_grep_accent_insensitive_with_title(capfd):
    main([*GREP_CMD, '-ta', 'zazolc'])

    out, err = capfd.readouterr()
    expected = """\
20220101220852/README.md
# Zettel with UTF-8
Zażółć gęślą jaźń.
"""
    assert out.replace('\r', '') == expected
    assert err == ''


def _init_note_repo(pyzet_init: str, content: str) -> Path:
    repo = Path(pyzet_init)
    note_dir = repo / 'docs' / '20261228120000'
    note_dir.mkdir(parents=True)
    (note_dir / 'README.md').write_text(content, encoding='utf-8')
    subprocess.run(
        ['git', '-C', repo.as_posix(), 'add', '.'],
        check=True,
    )
    return repo


def test_grep_accent_insensitive_two_way_and_yaml_config(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nzolta ges\nStraße\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\n'
        'editor: vim\n'
        'grep_languages:\n'
        '  - pl\n'
        'grep_mappings:\n'
        '  ß: ss\n'
        'grep_accent_insensitive: true\n',
        encoding='utf-8',
    )

    # Non-ASCII query (both lower and upper) finds ASCII content via config.
    main(['--config', cfg.as_posix(), 'grep', 'żółta gęś'])
    out, err = capfd.readouterr()
    assert 'zolta ges' in out
    assert err == ''

    main(['--config', cfg.as_posix(), 'grep', 'ŻÓŁTA GĘŚ'])
    out, err = capfd.readouterr()
    assert 'zolta ges' in out
    assert err == ''

    # Multi-char custom YAML mapping (ß <-> ss) finds 'Straße' via 'strasse'.
    main(['--config', cfg.as_posix(), 'grep', 'strasse'])
    out, err = capfd.readouterr()
    assert 'Straße' in out
    assert err == ''

    # One-way mode 'to-non-ascii' does not match ASCII text for non-ASCII query.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '--accent-mode',
            'to-non-ascii',
            'żółta gęś',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 1
    assert out == ''
    assert err == ''


def test_grep_custom_mapping_extends_default_table(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nżółta gęś\nStraße\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n'
        'grep_languages:\n'
        'grep_mappings:\n'
        '  ß: ss\n',
        encoding='utf-8',
    )

    rc = main(['--config', cfg.as_posix(), 'grep', '-a', 'zolta'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta gęś' in out
    assert err == ''

    rc = main(['--config', cfg.as_posix(), 'grep', '-a', 'strasse'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'Straße' in out
    assert err == ''


@pytest.mark.parametrize(
    'mapping', ['{λ: null}', '{λ: true}', '{λ: false}', '[λ, l]']
)
def test_grep_rejects_non_string_yaml_mappings(tmp_path, mapping):
    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: testing/zet\neditor: vim\ngrep_mappings: {mapping}\n',
        encoding='utf-8',
    )

    with pytest.raises(SystemExit, match='grep_mappings'):
        main(['--config', cfg.as_posix(), 'grep', '-a', 'λ'])


def test_grep_accent_preserves_bre_and_quantifiers(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nfoo(bar)\nfóó(baz)\nclam\nclasp\nclass\nhello\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\n'
        'editor: vim\n'
        'grep_accent_insensitive: true\n',
        encoding='utf-8',
    )

    # Unbalanced '(' is literal in BRE and must not error in accent mode.
    rc = main(['--config', cfg.as_posix(), 'grep', 'foo('])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'foo(bar)' in out
    assert 'fóó(baz)' in out
    assert err == ''

    # In BRE, '?' is literal; '\?' is the optional quantifier.
    rc = main(['--config', cfg.as_posix(), 'grep', r'class\?'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'class' in out
    assert 'clasp' in out
    assert 'clam' not in out
    assert err == ''

    rc = main(['--config', cfg.as_posix(), 'grep', 'ss*'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'class' in out
    assert 'hello' not in out
    assert err == ''


@pytest.mark.parametrize(
    'flag',
    [
        '-E',
        '-F',
        '-G',
        '-P',
        '-e',
        '-f',
        '-nE',
        '-eGes',
        '-fpatterns',
        '--extended-regexp',
        '--fixed-strings',
        '--basic-regexp',
        '--perl-regexp',
        '--exte',
        '--no-perl',
        '--perl',
        '--fix',
        '--basic',
    ],
)
def test_grep_accent_rejects_pattern_syntax_flags(
    flag, tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(pyzet_init, '# Notes\n\nżółta gęś\n')
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    with pytest.raises(SystemExit, match='--no-accent-insensitive'):
        main(
            [
                '--config',
                cfg.as_posix(),
                'grep',
                '-a',
                'zolta',
                '--',
                flag,
            ]
        )


@pytest.mark.parametrize(
    'flag', ['-Oemacs', '-Ofile', '-nOfile', '-nC3', '-A1']
)
def test_grep_accent_accepts_value_taking_short_clusters(
    flag, tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(pyzet_init, '# Notes\n\nżółta gęś\n')
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    with mock.patch.object(pyzet.grep, 'call_git', return_value=0) as call_git:
        rc = main(
            [
                '--config',
                cfg.as_posix(),
                'grep',
                '-a',
                'zolta',
                '--',
                flag,
            ]
        )

    assert rc == 0
    assert flag in call_git.call_args.args[2]


@pytest.mark.parametrize(
    'flag',
    [
        '--full-name',
        '--files-with-matches',
        '--no-index',
    ],
)
def test_grep_accent_accepts_allowed_long_flags(
    flag, tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(pyzet_init, '# Notes\n\nżółta gęś\n')
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta',
            '--',
            flag,
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta gęś' in out or '20261228120000' in out
    assert err == ''


def test_grep_accent_keeps_other_git_grep_flags(tmp_path, pyzet_init, capfd):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nżółta gęś\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta',
            '--',
            '-n',
            '--max-count',
            '1',
            '--',
            '20261228120000/README.md',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta gęś' in out
    assert err == ''


def test_grep_accent_overrides_extended_pattern_type(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nfoo(bar)\nfóó(baz)\n',
    )
    capfd.readouterr()
    subprocess.run(
        [
            'git',
            '-C',
            repo.as_posix(),
            'config',
            'grep.patternType',
            'extended',
        ],
        check=True,
    )

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    rc = main(['--config', cfg.as_posix(), 'grep', '-a', 'foo('])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'foo(bar)' in out
    assert 'fóó(baz)' in out
    assert err == ''


@pytest.mark.parametrize(
    'pattern', [r'hello\sworld', r'\bhello\b', r'he\(l\)\1o']
)
def test_grep_accent_preserves_bre_escapes(
    tmp_path, pyzet_init, capfd, pattern
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nhello world\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    rc = main(['--config', cfg.as_posix(), 'grep', '-a', pattern])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'hello world' in out
    assert err == ''


def test_grep_no_accent_insensitive_overrides_config(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nżółta gęś\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\n'
        'editor: vim\n'
        'grep_accent_insensitive: true\n',
        encoding='utf-8',
    )

    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '--no-accent-insensitive',
            'zolta',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 1
    assert out == ''
    assert err == ''

    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '--no-accent-insensitive',
            'żółta',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta gęś' in out
    assert err == ''

    with pytest.raises(SystemExit, match='--no-accent-insensitive'):
        main(
            [
                '--config',
                cfg.as_posix(),
                'grep',
                '--no-accent-insensitive',
                '--accent-mode',
                'to-ascii',
                'zolta',
            ]
        )
