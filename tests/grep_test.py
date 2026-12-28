from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import pyzet.constants as const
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


def _git_supports_pcre(repo: Path) -> bool:
    res = subprocess.run(
        ['git', '-C', repo.as_posix(), 'grep', '-P', '-e', 'foo'],
        capture_output=True,
        check=False,
    )
    return res.returncode in {0, 1}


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

    # Multi-char 'ss' with quantifier must not match 'clam' or empty lines.
    rc = main(['--config', cfg.as_posix(), 'grep', 'class?', '--', '-E'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'class' in out
    assert 'clasp' in out
    assert 'clam' not in out
    assert err == ''

    rc = main(['--config', cfg.as_posix(), 'grep', 'ss*', '--', '-E'])
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'class' in out
    assert 'hello' not in out
    assert err == ''


def test_grep_accent_with_extra_flags_and_patterns_after_separator(
    tmp_path, pyzet_init, capfd
):
    repo = _init_note_repo(
        pyzet_init,
        '# Notes\n\nżółta\ngęś\nGdańsk\nżółta (a+b)\nfóó(bar)\n',
    )
    capfd.readouterr()

    cfg = tmp_path / 'pyzet.yaml'
    cfg.write_text(
        f'repo: {repo.as_posix()}\neditor: vim\n',
        encoding='utf-8',
    )

    # Patterns passed after '--' with '-e' are also expanded.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta',
            '--',
            '--or',
            '-e',
            'ges',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta' in out
    assert 'gęś' in out
    assert err == ''

    # Attached '-eGdansk' must not trigger '-G' and must expand 'Gdansk'.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta',
            '--',
            '--or',
            '-eGdansk',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta' in out
    assert 'Gdańsk' in out
    assert err == ''

    # Fixed-strings '-F' works with '-a' and keeps metacharacters literal.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta (a+b)',
            '--',
            '-F',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta (a+b)' in out
    assert err == ''

    # Basic-regexp '-G' works with '-a' and keeps '(' literal.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'foo(',
            '--',
            '-G',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'fóó(bar)' in out
    assert err == ''

    # Patterns only after '--' are expanded too.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            '--',
            '-e',
            'ges',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'gęś' in out
    assert err == ''

    # '-f' is rejected explicitly instead of misinterpreting the file.
    with pytest.raises(SystemExit, match='-f'):
        main(
            [
                '--config',
                cfg.as_posix(),
                'grep',
                '-a',
                'zolta',
                '--',
                '-f',
                'patterns.txt',
            ]
        )

    # Clustered flags, context/value options, engine overrides, and '--' paths.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta (a+b)',
            '--',
            '-nF',
            '--max-count',
            '1',
            '--',
            '20261228120000/README.md',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta (a+b)' in out
    assert err == ''

    # Last regex engine flag wins: '-P -G' resolves to BRE.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'foo(',
            '--',
            '-P',
            '-G',
            '-A',
            '0',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'fóó(bar)' in out
    assert err == ''

    # Long '--fixed-strings' and '--no-extended-regexp' work with '-a'.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'zolta (a+b)',
            '--',
            '--fixed-strings',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'żółta (a+b)' in out
    assert err == ''

    # Bare positional pattern after flags when no positional pattern precedes.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            '--',
            '-n',
            'ges',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'gęś' in out
    assert err == ''

    # Case-sensitive '--no-ignore-case' keeps accent matching case-accurate.
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'Gdansk',
            '--',
            '--no-ignore-case',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 0
    assert 'Gdańsk' in out
    assert err == ''

    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            'gdansk',
            '--',
            '--no-ignore-case',
        ]
    )
    out, err = capfd.readouterr()
    assert rc == 1
    assert out == ''
    assert err == ''


def test_grep_accent_with_pcre_flag(tmp_path, pyzet_init, capfd, monkeypatch):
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

    if _git_supports_pcre(repo):
        rc = main(
            [
                '--config',
                cfg.as_posix(),
                'grep',
                '-a',
                '(?i)zolta',
                '--',
                '-P',
            ]
        )
        out, err = capfd.readouterr()
        assert rc == 0
        assert 'żółta gęś' in out
        assert err == ''

    # Always verify git-grep arguments even if host git lacks PCRE2 support.
    captured: list[tuple[str, ...]] = []

    def fake_call_git(_config, _cmd, opts, **_kwargs):
        captured.append(opts)
        return 0

    monkeypatch.setattr('pyzet.grep.call_git', fake_call_git)
    rc = main(
        [
            '--config',
            cfg.as_posix(),
            'grep',
            '-a',
            '(?i)zolta',
            '--',
            '-P',
        ]
    )
    assert rc == 0
    assert len(captured) == 1
    opts = captured[0]
    assert '--extended-regexp' not in opts
    assert '-P' in opts
    pat_idx = opts.index('-e') + 1
    assert opts[pat_idx].startswith('(?i)')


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
