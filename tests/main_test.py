from __future__ import annotations

import logging
import subprocess
from datetime import UTC
from datetime import datetime
from pathlib import Path
from unittest import mock

import pytest

import pyzet.constants as const
from pyzet import ops
from pyzet.main import main
from tests.conftest import TEST_CFG


@pytest.fixture
def _set_info_lvl(caplog):
    caplog.set_level(logging.INFO)


def test_no_argv(capsys):
    # It should just print the usage help
    main([])
    out, err = capsys.readouterr()
    assert out.startswith('usage: pyzet')
    assert err == ''


def test_help(capsys):
    with pytest.raises(SystemExit):
        main([*TEST_CFG, '--help'])

    out, err = capsys.readouterr()
    assert out.startswith('usage: pyzet')
    assert err == ''


def test_print_command_is_removed(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, 'print'])

    assert excinfo.value.code == 2
    _, err = capsys.readouterr()
    assert "invalid choice: 'print'" in err


@pytest.mark.parametrize(
    ('opts', 'branch'),
    [
        pytest.param((), 'main', id='default branch'),
        pytest.param(('-b', 'foobar'), 'foobar', id='custom branch'),
    ],
)
@pytest.mark.usefixtures('_set_info_lvl')
def test_init_repo_flag(tmp_path, capfd, caplog, opts, branch):
    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'init', *opts])

    out, err = capfd.readouterr()
    assert tmp_path.name in out
    assert err == ''
    assert f"init: create git repo '{tmp_path}'" in caplog.text
    assert Path(tmp_path, const.ZETDIR).exists()

    # Verify if the branch name was assigned correctly
    # by checking `pyzet status` output.
    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'status'])
    out, err = capfd.readouterr()
    assert out.startswith(f'On branch {branch}')
    assert err == ''


@pytest.mark.parametrize(
    ('opts', 'branch'),
    [
        pytest.param((), 'main', id='default branch'),
        pytest.param(('-b', 'foobar'), 'foobar', id='custom branch'),
    ],
)
@pytest.mark.usefixtures('_set_info_lvl')
def test_init_custom_target(tmp_path, capfd, caplog, opts, branch):
    main([*TEST_CFG, 'init', tmp_path.as_posix(), *opts])

    out, err = capfd.readouterr()
    assert tmp_path.name in out
    assert err == ''
    assert f"init: create git repo '{tmp_path}'" in caplog.text
    assert Path(tmp_path, const.ZETDIR).exists()

    # Verify if the branch name was assigned correctly
    # by checking `pyzet status` output.
    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'status'])
    out, err = capfd.readouterr()
    assert out.startswith(f'On branch {branch}')
    assert err == ''


@pytest.mark.usefixtures('_set_info_lvl')
def test_init_repo_flag_and_custom_target(tmp_path, capfd, caplog):
    # Custom target should be preferred over repo passed with '--repo'
    repo_dir = Path(tmp_path, 'repo-dir')
    init_dir = Path(tmp_path, 'init-dir')
    main([*TEST_CFG, '-r', repo_dir.as_posix(), 'init', init_dir.as_posix()])

    out, err = capfd.readouterr()
    assert init_dir.name in out
    assert err == ''
    assert f"init: create git repo '{init_dir}'" in caplog.text
    assert Path(init_dir, const.ZETDIR).exists()
    assert not Path(repo_dir, const.ZETDIR).exists()


def test_init_error_folder_exists():
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, 'init'])
    (msg,) = excinfo.value.args
    assert msg == "ERROR: 'testing/zet' folder exists and it's not empty."


def test_init_error_file_exists_at_path():
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '-r', 'README.md', 'init'])
    (msg,) = excinfo.value.args
    assert msg == "ERROR: 'README.md' exists and is a file."


def test_init_error_config_file_missing():
    with pytest.raises(SystemExit) as excinfo:
        main(['-c', 'some/nonexistent/path', 'init'])
    (msg,) = excinfo.value.args
    assert (
        msg == "ERROR: config file at 'some/nonexistent/path' not found.\n"
        "Add it or use '--config' flag."
    )


@pytest.mark.parametrize(
    ('config_path', 'shown_path'), [('', '.'), ('testing', 'testing')]
)
def test_config_error_path_is_directory(config_path: str, shown_path: str):
    with pytest.raises(SystemExit) as excinfo:
        main(['--config', config_path, 'list'])
    (msg,) = excinfo.value.args
    assert (
        msg == f"ERROR: config path '{shown_path}' is a directory.\n"
        "Use '--config' flag with a path to a file."
    )


def test_edit_error_editor_not_found():
    with (
        pytest.raises(SystemExit) as excinfo,
        mock.patch('builtins.input', return_value='1'),
    ):
        main(['-c', 'testing/pyzet-wrong.yaml', 'edit', 'zet test entry'])
    (msg,) = excinfo.value.args
    assert msg == "ERROR: editor 'not-vim' cannot be found."


def test_edit_error_missing_repo_in_yaml():
    with pytest.raises(SystemExit) as excinfo:
        main(['-c', 'testing/pyzet-missing-repo.yaml', 'edit', 'foo-pattern'])
    (msg,) = excinfo.value.args
    assert (
        msg == "ERROR: field 'repo' missing from"
        " 'testing/pyzet-missing-repo.yaml'."
    )


@pytest.mark.parametrize('root_commit', [True, False], ids=['root', 'later'])
@pytest.mark.parametrize(
    'mixed_commit', [False, True], ids=['single', 'mixed']
)
def test_edit_note_in_last_commit(
    pyzet_init, tmp_path, monkeypatch, capfd, root_commit, mixed_commit
):
    def git(*args):
        return subprocess.run(
            ('git', '-C', pyzet_init, *args),
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git('config', 'user.name', 'Pyzet Test')
    git('config', 'user.email', 'pyzet-test@example.invalid')
    if not root_commit:
        git('commit', '--allow-empty', '-m', 'Initialize')

    id_ = '20211016205158'
    zettel_path = tmp_path / const.ZETDIR / id_ / const.ZETTEL_FILENAME
    zettel_path.parent.mkdir()
    zettel_path.write_text('# First zettel\n', encoding='utf-8')
    if mixed_commit:
        (tmp_path / 'README.md').write_text('Notebook\n', encoding='utf-8')
    git('add', '.')
    git('commit', '-m', 'First zettel')
    before = int(git('rev-list', '--count', 'HEAD'))

    def edit(path, _config):
        path.write_text('# First zettel\n\nUpdated.\n', encoding='utf-8')

    monkeypatch.setattr(ops, '_open_file', edit)
    assert main([*TEST_CFG, '--repo', pyzet_init, 'edit']) == 0
    out = capfd.readouterr().out
    assert 'was edited' in out
    assert ('auto-squashed' in out) is not mixed_commit
    assert int(git('rev-list', '--count', 'HEAD')) == before + int(
        mixed_commit
    )
    assert git('log', '-1', '--format=%s') == (
        'ED: First zettel' if mixed_commit else 'First zettel'
    )
    assert git(
        'show', f'HEAD:{const.ZETDIR}/{id_}/{const.ZETTEL_FILENAME}'
    ) == ('# First zettel\n\nUpdated.')
    assert git('status', '--porcelain') == ''


def test_add_error_keeps_zettel_with_same_id(tmp_path):
    zettel_path = Path(
        tmp_path, const.ZETDIR, '20211016205158', const.ZETTEL_FILENAME
    )
    zettel_path.parent.mkdir(parents=True)
    zettel_path.write_text('# Test')

    now = datetime(2021, 10, 16, 20, 51, 58, tzinfo=UTC)
    with (
        mock.patch.object(ops, 'datetime', **{'now.return_value': now}),
        mock.patch.object(ops, '_open_file'),
        mock.patch.object(ops, 'call_git'),
        pytest.raises(SystemExit) as excinfo,
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'add'])

    (msg,) = excinfo.value.args
    assert msg == (
        "ERROR: zettel '20211016205158' already exists.\n"
        'Wait a second and try again.'
    )
    assert zettel_path.read_text() == '# Test'


@pytest.mark.usefixtures('_set_info_lvl')
def test_rm_logs_commit_message(tmp_path, caplog):
    id_ = '20211016205158'
    zettel_path = Path(tmp_path, const.ZETDIR, id_, const.ZETTEL_FILENAME)
    zettel_path.parent.mkdir(parents=True)
    zettel_path.write_text('# Test')

    with (
        mock.patch('builtins.input', return_value='y'),
        mock.patch.object(ops, 'call_git'),
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'rm', '--id', id_])

    assert "with message 'RM: Test'" in caplog.text


def test_list(capsys):
    main([*TEST_CFG, 'list'])

    out, err = capsys.readouterr()
    assert out == (
        '2022-01-01 22:08:52 -- Zettel with UTF-8\n'
        '2021-10-16 22:36:43 -- Another zet test entry\n'
        '2021-10-16 20:51:58 -- Zet test entry\n'
    )
    assert err == ''


def test_list_pretty(capsys):
    main([*TEST_CFG, 'list', '--pretty'])

    out, err = capsys.readouterr()
    assert out == (
        '2022-01-01 22:08:52 -- Zettel with UTF-8\n'
        '2021-10-16 22:36:43 -- Another zet test entry\n'
        '2021-10-16 20:51:58 -- Zet test entry\n'
    )
    assert err == ''


def test_list_no_pretty(capsys):
    main([*TEST_CFG, 'list', '--no-pretty'])

    out, err = capsys.readouterr()
    assert out == (
        '20220101220852 -- Zettel with UTF-8\n'
        '20211016223643 -- Another zet test entry\n'
        '20211016205158 -- Zet test entry\n'
    )
    assert err == ''


def test_list_reverse(capsys):
    main([*TEST_CFG, 'list', '--reverse'])

    out, err = capsys.readouterr()
    assert out == (
        '2021-10-16 20:51:58 -- Zet test entry\n'
        '2021-10-16 22:36:43 -- Another zet test entry\n'
        '2022-01-01 22:08:52 -- Zettel with UTF-8\n'
    )
    assert err == ''


def test_list_reverse_pretty(capsys):
    main([*TEST_CFG, 'list', '--reverse', '--pretty'])

    out, err = capsys.readouterr()
    assert out == (
        '2021-10-16 20:51:58 -- Zet test entry\n'
        '2021-10-16 22:36:43 -- Another zet test entry\n'
        '2022-01-01 22:08:52 -- Zettel with UTF-8\n'
    )
    assert err == ''


def test_list_reverse_no_pretty(capsys):
    main([*TEST_CFG, 'list', '--reverse', '--no-pretty'])

    out, err = capsys.readouterr()
    assert out == (
        '20211016205158 -- Zet test entry\n'
        '20211016223643 -- Another zet test entry\n'
        '20220101220852 -- Zettel with UTF-8\n'
    )
    assert err == ''


def test_list_pretty_reverse(capsys):
    main([*TEST_CFG, 'list', '--pretty', '--reverse'])

    out, err = capsys.readouterr()
    assert out == (
        '2021-10-16 20:51:58 -- Zet test entry\n'
        '2021-10-16 22:36:43 -- Another zet test entry\n'
        '2022-01-01 22:08:52 -- Zettel with UTF-8\n'
    )
    assert err == ''


def test_list_tags_no_pretty(capsys):
    main([*TEST_CFG, 'list', '--tags', '--no-pretty'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
20220101220852 -- Zettel with UTF-8
20211016223643 -- Another zet test entry
    #test-tag
20211016205158 -- Zet test entry
    #another-tag #tag-after-two-spaces #test-tag
"""
    )
    assert err == ''


def test_list_tags_reverse_no_pretty(capsys):
    main([*TEST_CFG, 'list', '--tags', '--reverse', '--no-pretty'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
20211016205158 -- Zet test entry
    #another-tag #tag-after-two-spaces #test-tag
20211016223643 -- Another zet test entry
    #test-tag
20220101220852 -- Zettel with UTF-8
"""
    )
    assert err == ''


def test_list_tags(capsys):
    main([*TEST_CFG, 'list', '--tags'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
2022-01-01 22:08:52 -- Zettel with UTF-8
2021-10-16 22:36:43 -- Another zet test entry
    #test-tag
2021-10-16 20:51:58 -- Zet test entry
    #another-tag #tag-after-two-spaces #test-tag
"""
    )
    assert err == ''


def test_list_tags_pretty(capsys):
    main([*TEST_CFG, 'list', '--pretty', '--tags'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
2022-01-01 22:08:52 -- Zettel with UTF-8
2021-10-16 22:36:43 -- Another zet test entry
    #test-tag
2021-10-16 20:51:58 -- Zet test entry
    #another-tag #tag-after-two-spaces #test-tag
"""
    )
    assert err == ''


def test_list_warning_empty_folder(tmp_path, caplog):
    id_ = '20211016205158'
    Path(tmp_path, const.ZETDIR, id_).mkdir(parents=True)

    zettel2 = Path(tmp_path, const.ZETDIR, '20211016205159')
    zettel2.mkdir(parents=True)
    with Path(zettel2, const.ZETTEL_FILENAME).open('w') as file:
        file.write('# Test')

    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'list'])
    assert f"empty zet folder '{id_}' detected" in caplog.text


def test_list_error_no_zettels(tmp_path):
    Path(tmp_path, const.ZETDIR).mkdir(parents=True)
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'list'])
    (msg,) = excinfo.value.args
    assert msg == 'ERROR: there are no zettels at given repo.'


def test_list_wrong_alternative_repo():
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '--repo', 'some/nonexistent/path', 'list'])
    (msg,) = excinfo.value.args
    assert msg.startswith('ERROR: wrong repo path')


def test_tags(capsys):
    main([*TEST_CFG, 'tags'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
2\t#test-tag
1\t#another-tag
1\t#tag-after-two-spaces
"""
    )
    assert err == ''


def test_tags_reverse(capsys):
    main([*TEST_CFG, 'tags', '--reverse'])

    out, err = capsys.readouterr()
    assert (
        out
        == """\
1\t#another-tag
1\t#tag-after-two-spaces
2\t#test-tag
"""
    )
    assert err == ''


def test_clean(tmp_path, capsys):
    id_ = '20211016205158'
    Path(tmp_path, const.ZETDIR, id_).mkdir(parents=True)

    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'clean'])

    out, err = capsys.readouterr()
    assert (
        out == f"will delete {id_}\nuse '--force' to proceed with deletion\n"
    )
    assert err == ''
    assert not Path(tmp_path, id_).exists()


def test_clean_force(tmp_path, capsys):
    id_ = '20211016205158'
    Path(tmp_path, const.ZETDIR, id_).mkdir(parents=True)

    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'clean', '--force'])

    out, err = capsys.readouterr()
    assert out == f'deleting {id_}\n'
    assert err == ''
    assert not Path(tmp_path, id_).exists()


def test_clean_dry_run(tmp_path, capsys):
    id_ = '20211016205158'
    Path(tmp_path, const.ZETDIR, id_).mkdir(parents=True)

    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'clean', '--dry-run'])

    out, err = capsys.readouterr()
    assert (
        out == f"will delete {id_}\nuse '--force' to proceed with deletion\n"
    )
    assert err == ''
    assert Path(tmp_path, const.ZETDIR, id_).exists()


def test_clean_dry_run_and_force(tmp_path, capsys):
    id_ = '20211016205158'
    Path(tmp_path, const.ZETDIR, id_).mkdir(parents=True)

    main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'clean', '-df'])

    out, err = capsys.readouterr()
    assert out == f'will delete {id_}\n'
    assert err == ''
    assert Path(tmp_path, const.ZETDIR, id_).exists()


remotes = (
    ('https://github.com/tpwo/pyzet', 'https://github.com/tpwo/pyzet'),
    ('https://github.com/tpwo/pyzet.git', 'https://github.com/tpwo/pyzet.git'),
    ('git@github.com:tpwo/pyzet.git', 'https://github.com/tpwo/pyzet.git'),
    ('git@github.com:tpwo/pyzet', 'https://github.com/tpwo/pyzet'),
    (
        'ssh://git@github.com/tpwo/pyzet.git',
        'https://github.com/tpwo/pyzet.git',
    ),
    ('ssh://gitlab.com:22/group/notes', 'https://gitlab.com/group/notes'),
    ('ssh://git@[2001:db8::1]:2222/notes', 'https://[2001:db8::1]/notes'),
    ('git@gitlab.com:user/repo.git', 'https://gitlab.com/user/repo.git'),
    ('git@bitbucket.org:user/repo.git', 'https://bitbucket.org/user/repo.git'),
)


@pytest.mark.parametrize(('raw', 'output'), remotes)
def test_remote(raw, output, pyzet_init, capfd):
    subprocess.run(
        ('git', '-C', pyzet_init, 'remote', 'add', 'origin', raw), check=True
    )

    main([*TEST_CFG, '--repo', pyzet_init, 'remote'])

    out, err = capfd.readouterr()
    expected = output + '\n'
    assert out == expected
    assert err == ''


@pytest.mark.parametrize(('raw', 'output'), remotes)
def test_remote_custom_origin(raw, output, pyzet_init, capfd):
    subprocess.run(
        ('git', '-C', pyzet_init, 'remote', 'add', 'foo', raw), check=True
    )

    test_cmd = [*TEST_CFG, '--repo', pyzet_init, 'remote', '--name', 'foo']
    main(test_cmd)

    out, err = capfd.readouterr()
    expected = output + '\n'
    assert out == expected
    assert err == ''


def test_remote_wrong_name(pyzet_init):
    subprocess.run(
        ('git', '-C', pyzet_init, 'remote', 'add', 'origin', 'foo'), check=True
    )
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '--repo', pyzet_init, 'remote', '--name', 'FOOBAR'])
    (msg,) = excinfo.value.args
    assert msg == "GIT ERROR:\nerror: No such remote 'FOOBAR'"


def test_list_links_to(tmp_path, capsys):
    target = '20211016205158'
    notes = {
        target: f'[self](../{target})',
        '20211016205159': f'[a](../{target}) and [b](../{target})',
        '20211016205200': f'[c](../{target}/README.md#heading)',
        '20211016205201': f'{target} [other](../{target}0)',
    }
    for id_, body in notes.items():
        folder = tmp_path / const.ZETDIR / id_
        folder.mkdir(parents=True)
        (folder / const.ZETTEL_FILENAME).write_text(f'# Note\n\n{body}\n')

    argv = [*TEST_CFG, '--repo', str(tmp_path), 'list', '--no-pretty']
    main([*argv, '--links-to', target])
    assert capsys.readouterr().out.splitlines() == [
        '20211016205200 -- Note',
        '20211016205159 -- Note',
    ]
    main([*argv, '--links-to', target, '--reverse'])
    assert capsys.readouterr().out.splitlines() == [
        '20211016205159 -- Note',
        '20211016205200 -- Note',
    ]
    main([*argv, '--links-to', '20211016205159'])
    assert capsys.readouterr().out == ''


def test_list_links_to_unknown_id():
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, 'list', '--links-to', '20220126232605'])
    (msg,) = excinfo.value.args
    assert msg == "ERROR: zettel '20220126232605' doesn't exist."


def test_list_links_to_non_utf8_body(tmp_path, capsys):
    target = '20211016205158'
    source = '20211016205159'
    for id_, content in (
        (target, b'# Target\n'),
        (source, b'# Source\n\n\xff\n[link](../20211016205158)\n'),
    ):
        folder = tmp_path / const.ZETDIR / id_
        folder.mkdir(parents=True)
        (folder / const.ZETTEL_FILENAME).write_bytes(content)

    argv = [*TEST_CFG, '--repo', str(tmp_path), 'list', '--no-pretty']
    assert main([*argv, '--links-to', target]) == 0
    assert capsys.readouterr().out == f'{source} -- Source\n'
