from __future__ import annotations

import logging
import subprocess
import urllib.error
from datetime import UTC
from datetime import datetime
from email.message import Message
from pathlib import Path
from unittest import mock

import pytest

import pyzet.constants as const
from pyzet import ops
from pyzet.main import main
from pyzet.zettel import Zettel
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
        mock.patch.object(ops, 'call_git', return_value=0),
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
        mock.patch.object(ops, 'call_git', return_value=0),
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'rm', '--id', id_])

    assert "with message 'RM: Test'" in caplog.text


@pytest.mark.usefixtures('_set_info_lvl')
def test_rm_commits_files_inside_zettel_folder(tmp_path):
    id_ = '20211016205158'
    folder = Path(tmp_path, const.ZETDIR, id_)
    folder.mkdir(parents=True)
    zettel_path = folder / const.ZETTEL_FILENAME
    zettel_path.write_text('# Test')
    image_path = folder / 'image.png'
    image_path.write_bytes(b'\x89PNG\r\n\x1a\n')

    with (
        mock.patch('builtins.input', return_value='y'),
        mock.patch.object(ops, 'call_git', return_value=0) as call_git,
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'rm', '--id', id_])

    assert [call.args[1:3] for call in call_git.call_args_list] == [
        ('add', ('-u', '--', folder.as_posix())),
        ('commit', ('-m', 'RM: Test')),
    ]
    assert not zettel_path.exists()
    assert not image_path.exists()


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


IMAGE_URL = 'https://example.com/image.png'
IMAGE_CONTENT = b'\x89PNG\r\n\x1a\n fake image data'


def _image_response(content=IMAGE_CONTENT, content_type='image/png'):
    response = mock.MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = content
    response.headers = {'Content-Type': content_type}
    return response


def _make_zettel(tmp_path, id_, body):
    folder = Path(tmp_path, const.ZETDIR, id_)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / const.ZETTEL_FILENAME
    path.write_text(body)
    return path


@pytest.mark.usefixtures('_set_info_lvl')
def test_fetch_images_by_id(tmp_path, capsys, caplog):
    id_ = '20211016205158'
    zettel_path = _make_zettel(
        tmp_path, id_, f'# Note\n\n![pic]({IMAGE_URL})\n'
    )

    with (
        mock.patch('urllib.request.urlopen', return_value=_image_response()),
        mock.patch.object(ops, 'call_git', return_value=0) as call_git,
    ):
        main(
            [
                *TEST_CFG,
                '--repo',
                tmp_path.as_posix(),
                'fetch-images',
                '--id',
                id_,
            ]
        )

    out, err = capsys.readouterr()
    image = Path(zettel_path.parent, 'image.png')
    assert out.splitlines() == [
        f'{image} was downloaded',
        f'{id_} was updated',
    ]
    assert err == ''
    assert image.read_bytes() == IMAGE_CONTENT
    assert zettel_path.read_text() == '# Note\n\n![pic](./image.png)\n'
    paths = (
        f':(literal)docs/{id_}/README.md',
        f':(literal)docs/{id_}/image.png',
    )
    assert [call.args[1:3] for call in call_git.call_args_list] == [
        ('add', ('-N', '--', *paths)),
        ('commit', ('-m', 'FETCH: Note', '--only', '--', *paths)),
    ]
    assert "with message 'FETCH: Note'" in caplog.text


@pytest.mark.usefixtures('_set_info_lvl')
def test_fetch_images_newest_zettel_by_default(tmp_path, capsys):
    old_path = _make_zettel(
        tmp_path, '20211016205158', f'# Old\n\n![pic]({IMAGE_URL})\n'
    )
    new_path = _make_zettel(
        tmp_path, '20211016205159', f'# New\n\n![pic]({IMAGE_URL})\n'
    )

    with (
        mock.patch('urllib.request.urlopen', return_value=_image_response()),
        mock.patch.object(ops, 'call_git', return_value=0),
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images'])

    out = capsys.readouterr().out.splitlines()
    assert out == [
        f'{Path(new_path.parent, "image.png")} was downloaded',
        '20211016205159 was updated',
    ]
    assert Path(new_path.parent, 'image.png').exists()
    assert not Path(old_path.parent, 'image.png').exists()


@pytest.mark.usefixtures('_set_info_lvl')
def test_fetch_images_all(tmp_path, capsys):
    zettel_path = _make_zettel(
        tmp_path, '20211016205158', f'# Note\n\n![pic]({IMAGE_URL})\n'
    )
    _make_zettel(tmp_path, '20211016205159', '# Empty\n\nNo images here.\n')

    with (
        mock.patch('urllib.request.urlopen', return_value=_image_response()),
        mock.patch.object(ops, 'call_git', return_value=0),
    ):
        main(
            [*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images', '--all']
        )

    out = capsys.readouterr().out.splitlines()
    assert out == [
        f'{Path(zettel_path.parent, "image.png")} was downloaded',
        '20211016205158 was updated',
    ]


@pytest.mark.parametrize(
    'opts',
    [
        pytest.param(('--all', '--id', '20211016205158'), id='id'),
        pytest.param(('--all', 'some-pattern'), id='patterns'),
    ],
)
def test_fetch_images_all_conflict(tmp_path, opts):
    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images', *opts])

    (msg,) = excinfo.value.args
    assert msg == "ERROR: '--all' cannot be used with patterns or '--id'."


@pytest.mark.usefixtures('_set_info_lvl')
def test_fetch_images_with_patterns(tmp_path, capsys):
    id_ = '20211016205158'
    zettel_path = _make_zettel(
        tmp_path, id_, f'# Note\n\n![pic]({IMAGE_URL})\n'
    )
    zet = Zettel(title='Note', id=id_, tags=(), path=zettel_path)

    with (
        mock.patch('urllib.request.urlopen', return_value=_image_response()),
        mock.patch.object(ops, 'call_git', return_value=0),
        mock.patch(
            'pyzet.zettel.get_from_grep', return_value={1: zet}
        ) as get_from_grep,
    ):
        main(
            [
                *TEST_CFG,
                '--repo',
                tmp_path.as_posix(),
                'fetch-images',
                'some-pattern',
            ]
        )

    out = capsys.readouterr().out.splitlines()
    assert out == [
        f'{Path(zettel_path.parent, "image.png")} was downloaded',
        f'{id_} was updated',
    ]
    assert get_from_grep.call_args.args[0].patterns == ['some-pattern']
    assert zettel_path.read_text() == '# Note\n\n![pic](./image.png)\n'


def test_fetch_images_nothing_to_do(tmp_path, capsys):
    zettel_path = _make_zettel(
        tmp_path, '20211016205158', '# Note\n\n![pic](./local.png)\n'
    )

    with (
        mock.patch('urllib.request.urlopen') as urlopen,
        mock.patch.object(ops, 'call_git', return_value=0) as call_git,
    ):
        assert (
            main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images'])
            == 0
        )

    out, err = capsys.readouterr()
    assert out == ''
    assert err == ''
    urlopen.assert_not_called()
    call_git.assert_not_called()
    assert zettel_path.read_text() == '# Note\n\n![pic](./local.png)\n'


def test_fetch_images_error_stops_without_all(tmp_path):
    _make_zettel(
        tmp_path, '20211016205158', f'# Note\n\n![pic]({IMAGE_URL})\n'
    )
    error = urllib.error.HTTPError(
        IMAGE_URL, 404, 'Not Found', Message(), None
    )

    with (
        mock.patch('urllib.request.urlopen', side_effect=error),
        mock.patch.object(ops, 'call_git', return_value=0),
        pytest.raises(SystemExit) as excinfo,
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images'])

    (msg,) = excinfo.value.args
    assert msg == f"ERROR: cannot download '{IMAGE_URL}': 404 Not Found"


@pytest.mark.usefixtures('_set_info_lvl')
def test_fetch_images_all_continues_after_failure(tmp_path, capsys):
    good_path = _make_zettel(
        tmp_path, '20211016205158', f'# Good\n\n![pic]({IMAGE_URL})\n'
    )
    bad_id = '20211016205159'
    bad_url = 'https://example.com/missing.png'
    bad_path = _make_zettel(tmp_path, bad_id, f'# Bad\n\n![pic]({bad_url})\n')
    error = urllib.error.HTTPError(bad_url, 404, 'Not Found', Message(), None)

    with (
        mock.patch(
            'urllib.request.urlopen',
            side_effect=[error, _image_response()],
        ),
        mock.patch.object(ops, 'call_git', return_value=0),
    ):
        exit_code = main(
            [*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images', '--all']
        )

    out, err = capsys.readouterr()
    assert exit_code == 1
    assert err == (
        f"{bad_id}: ERROR: cannot download '{bad_url}': 404 Not Found\n"
    )
    assert out.splitlines() == [
        f'{Path(good_path.parent, "image.png")} was downloaded',
        '20211016205158 was updated',
    ]
    assert bad_path.read_text() == f'# Bad\n\n![pic]({bad_url})\n'
    assert not Path(bad_path.parent, 'missing.png').exists()
    assert good_path.read_text() == '# Good\n\n![pic](./image.png)\n'


@pytest.mark.parametrize(
    ('failed_command', 'verb', 'expected'),
    [('add', 'stage', ['add']), ('commit', 'commit', ['add', 'commit'])],
)
def test_fetch_images_git_failure(tmp_path, failed_command, verb, expected):
    zettel_path = _make_zettel(
        tmp_path, '20211016205158', f'# Note\n\n![pic]({IMAGE_URL})\n'
    )
    git_calls: list[str] = []

    def fake_git(_config, command, _options=(), _path=None):
        git_calls.append(command)
        return 1 if command == failed_command else 0

    with (
        mock.patch('urllib.request.urlopen', return_value=_image_response()),
        mock.patch.object(ops, 'call_git', side_effect=fake_git),
        pytest.raises(SystemExit) as excinfo,
    ):
        main([*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images'])

    (msg,) = excinfo.value.args
    folder = zettel_path.parent.as_posix()
    assert msg == f"ERROR: cannot {verb} changes in '{folder}'."
    assert git_calls == expected


def test_fetch_images_all_keeps_git_commits_separate(tmp_path):
    def git(*args):
        return subprocess.check_output(
            ['git', '-C', str(tmp_path), *args], text=True
        ).strip()

    git('init', '-q')
    git('config', 'user.name', 'Test')
    git('config', 'user.email', 'test@example.invalid')
    good = _make_zettel(
        tmp_path, '20211016205158', f'# Good\n\n![pic]({IMAGE_URL})\n'
    )
    bad = _make_zettel(
        tmp_path, '20211016205159', f'# Bad\n\n![pic]({IMAGE_URL})\n'
    )
    (bad.parent / '.gitignore').write_text('image.png\n')
    git('add', '.')
    git('commit', '-qm', 'Initial notes')
    (tmp_path / 'unrelated').write_text('Keep staged')
    git('add', 'unrelated')

    with mock.patch('urllib.request.urlopen', return_value=_image_response()):
        result = main(
            [*TEST_CFG, '--repo', tmp_path.as_posix(), 'fetch-images', '--all']
        )

    assert result == 1
    folder = good.parent.relative_to(tmp_path).as_posix()
    assert git('diff', '--name-only', 'HEAD^', 'HEAD').splitlines() == [
        f'{folder}/README.md',
        f'{folder}/image.png',
    ]
    assert git('diff', '--cached', '--name-only') == 'unrelated'
