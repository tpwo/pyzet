from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from pyzet import constants as const
from pyzet.main import main
from tests.conftest import TEST_CFG


def test_mdlink(capsys):
    main([*TEST_CFG, 'mdlink', '--id', '20211016205158'])

    out, err = capsys.readouterr()
    assert out == '* [20211016205158](../20211016205158) Zet test entry\n'
    assert err == ''


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        (
            'https://github.com/tpwo/pyzet',
            'https://github.com/tpwo/pyzet/tree/main/docs/20211016205159',
        ),
        (
            'https://github.com/tpwo/pyzet.git',
            'https://github.com/tpwo/pyzet/tree/main/docs/20211016205159',
        ),
        (
            'git@github.com:tpwo/pyzet',
            'https://github.com/tpwo/pyzet/tree/main/docs/20211016205159',
        ),
        (
            'git@github.com:tpwo/pyzet.git',
            'https://github.com/tpwo/pyzet/tree/main/docs/20211016205159',
        ),
        (
            'git@github.com:alice/alice.github.io.git',
            'https://github.com/alice/alice.github.io/tree/main/docs/20211016205159',
        ),
        (
            'https://github.com/alice/alice.github.io',
            'https://github.com/alice/alice.github.io/tree/main/docs/20211016205159',
        ),
        (
            'https://github.com/tpwo/pyzet.git/',
            'https://github.com/tpwo/pyzet/tree/main/docs/20211016205159',
        ),
        (
            'https://gitlab.com/alice/alice.gitlab.io',
            'https://gitlab.com/alice/alice.gitlab.io/-/tree/main/docs/20211016205159',
        ),
        (
            'git@gitlab.com:user/repo.git',
            'https://gitlab.com/user/repo/-/tree/main/docs/20211016205159',
        ),
        (
            'ssh://git@gitlab.com:22/group/team/notes.git',
            'https://gitlab.com/group/team/notes/-/tree/main/docs/20211016205159',
        ),
        (
            'git@bitbucket.org:user/repo.git',
            'https://bitbucket.org/user/repo/src/main/docs/20211016205159',
        ),
    ],
)
def test_url(raw, expected, pyzet_init, capsys):
    subprocess.run(
        ('git', '-C', pyzet_init, 'remote', 'add', 'origin', raw), check=True
    )
    id_ = '20211016205159'
    test_zettel = Path(pyzet_init, const.ZETDIR, id_)
    test_zettel.mkdir(parents=True)
    with Path(test_zettel, const.ZETTEL_FILENAME).open('w') as file:
        file.write('# Test')

    main([*TEST_CFG, '--repo', pyzet_init, 'url', '--id', id_])

    out, err = capsys.readouterr()
    assert out == expected + '\n'
    assert err == ''


def test_url_error_unsupported_hosting(pyzet_init):
    remote = 'https://example.com/user/repo'
    subprocess.run(
        ('git', '-C', pyzet_init, 'remote', 'add', 'origin', remote),
        check=True,
    )
    id_ = '20211016205159'
    zettel_path = Path(pyzet_init, const.ZETDIR, id_, const.ZETTEL_FILENAME)
    zettel_path.parent.mkdir(parents=True)
    zettel_path.write_text('# Test')

    with pytest.raises(SystemExit) as excinfo:
        main([*TEST_CFG, '--repo', pyzet_init, 'url', '--id', id_])

    (msg,) = excinfo.value.args
    assert msg == (
        f"ERROR: cannot get zettel URL for remote '{remote}'.\n"
        'Only GitHub, GitLab and Bitbucket are supported.'
    )
