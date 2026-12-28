from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import pyzet.constants as const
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


def test_add_with_template_and_title(tmp_path, capsys):
    repo = Path(tmp_path, 'repo')
    Path(repo, const.ZETDIR).mkdir(parents=True)
    template = Path(tmp_path, 'template.md')
    template.write_text('# {title}\n\nIdentifier: {id}\n', encoding='utf-8')
    config = Path(tmp_path, const.CONFIG_FILE)
    config.write_text(
        f'repo: {repo.as_posix()}\n'
        f'editor: editor\ntemplate: {template.name}\n',
        encoding='utf-8',
    )

    def edit_file(path, _config):
        initial = path.read_text(encoding='utf-8')
        assert initial.startswith('# A template note')
        assert '{id}' not in initial

    with (
        mock.patch('pyzet.ops._open_file', side_effect=edit_file),
        mock.patch('pyzet.ops._commit_zettel'),
    ):
        main(['-c', config.as_posix(), 'add', '--title', 'A template note'])

    out, err = capsys.readouterr()
    assert err == ''
    assert out.endswith(' was created\n')
    created = next(Path(repo, const.ZETDIR).iterdir()) / const.ZETTEL_FILENAME
    assert created.read_text(encoding='utf-8') == (
        '# A template note\n\nIdentifier: ' + created.parent.name + '\n'
    )


def test_add_applies_title_after_editing_template(tmp_path):
    repo = Path(tmp_path, 'repo')
    Path(repo, const.ZETDIR).mkdir(parents=True)
    template = Path(tmp_path, 'template.md')
    template.write_text(
        '# {title}\n\nTitle: {title}\nIdentifier: {id}\n',
        encoding='utf-8',
    )
    config = Path(tmp_path, const.CONFIG_FILE)
    config.write_text(
        f'repo: {repo.as_posix()}\n'
        f'editor: editor\ntemplate: {template.name}\n',
        encoding='utf-8',
    )

    def edit_file(path, _config):
        path.write_text(
            path.read_text(encoding='utf-8').replace(
                '# {title}', '# Entered in the editor'
            ),
            encoding='utf-8',
        )

    with (
        mock.patch('pyzet.ops._open_file', side_effect=edit_file),
        mock.patch('pyzet.ops._commit_zettel'),
    ):
        main(['-c', config.as_posix(), 'add'])

    created = next(Path(repo, const.ZETDIR).iterdir()) / const.ZETTEL_FILENAME
    assert created.read_text(encoding='utf-8') == (
        '# Entered in the editor\n\n'
        'Title: Entered in the editor\n'
        f'Identifier: {created.parent.name}\n'
    )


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
    with open(Path(zettel2, const.ZETTEL_FILENAME), 'w') as file:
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
