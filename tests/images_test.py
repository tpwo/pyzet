from __future__ import annotations

import urllib.error
from email.message import Message
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from pyzet import images
from pyzet.zettel import Zettel

if TYPE_CHECKING:
    from pathlib import Path

PNG = b'\x89PNG\r\n\x1a\n fake image data'
ID = '20211016205158'
URL = 'https://example.com/pic.png'


def _response(content: bytes = PNG, content_type: str | None = 'image/png'):
    response = mock.MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = content
    response.headers = (
        {} if content_type is None else {'Content-Type': content_type}
    )
    return response


def _make_zettel(tmp_path: Path, text: str) -> Zettel:
    folder = tmp_path / 'docs' / ID
    folder.mkdir(parents=True)
    path = folder / 'README.md'
    path.write_text(text, encoding='utf-8', newline='')
    return Zettel(title='Note', id=ID, tags=(), path=path)


def test_find_remote_urls():
    text = (
        '# Note\n\n'
        '![a](https://example.com/a.png)\n'
        '![b](http://example.com/b.jpg "Title")\n'
        '![a again](https://example.com/a.png)\n'
        '![angle](<https://example.com/c.gif>)\n'
        '![local](./local.png)\n'
        '![parent](../other/image.png)\n'
        '![data](data:image/png;base64,AAAA)\n'
        '[not an image](https://example.com/page.html)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/a.png',
        'http://example.com/b.jpg',
        'https://example.com/c.gif',
    ]


def test_find_remote_urls_skips_code():
    text = (
        '```markdown\n'
        '![backticks](https://example.com/backticks.png)\n'
        '```\n'
        '~~~\n'
        '![tildes](https://example.com/tildes.png)\n'
        '~~~\n'
        'Use `![inline](https://example.com/inline.png)` syntax.\n'
        '```markdown\n'
        'not a closing fence, as it has an info string\n'
        '![still fenced](https://example.com/still.png)\n'
        '```\n'
        '![real](https://example.com/real.png)\n'
    )
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_find_remote_urls_unclosed_backtick():
    text = 'Unclosed `tick ![real](https://example.com/real.png)\n'
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_replace_remote_images():
    text = (
        '# Note\n\n'
        '![alt](https://example.com/a.png)\n'
        '![alt](<https://example.com/a.png> "Title")\n'
        "![alt](https://example.com/a.png 'Title')\n"
        '![other](https://example.com/b.png)\n'
    )
    links = {'https://example.com/a.png': './a.png'}
    assert images.replace_remote_images(text, links) == (
        '# Note\n\n'
        '![alt](./a.png)\n'
        '![alt](./a.png "Title")\n'
        "![alt](./a.png 'Title')\n"
        '![other](https://example.com/b.png)\n'
    )


def test_fetch(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL}?raw=1)\n')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    image = zet.path.parent / 'pic.png'
    assert created == [image]
    assert image.read_bytes() == PNG
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![pic](./pic.png)\n'
    )


def test_fetch_two_images_with_the_same_name(tmp_path):
    zet = _make_zettel(
        tmp_path,
        '# Note\n\n'
        '![a](https://a.example.com/pic.png)\n'
        '![b](https://b.example.com/pic.png)\n',
    )
    responses = [_response(b'first'), _response(b'second')]

    with mock.patch('urllib.request.urlopen', side_effect=responses):
        created = images.fetch(zet)

    assert created == [
        zet.path.parent / 'pic.png',
        zet.path.parent / 'pic-1.png',
    ]
    assert created[0].read_bytes() == b'first'
    assert created[1].read_bytes() == b'second'
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![a](./pic.png)\n![b](./pic-1.png)\n'
    )


def test_fetch_does_not_overwrite_existing_file(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL})\n')
    existing = zet.path.parent / 'pic.png'
    existing.write_bytes(b'old')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    assert created == [zet.path.parent / 'pic-1.png']
    assert existing.read_bytes() == b'old'
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![pic](./pic-1.png)\n'
    )


def test_fetch_downloads_repeated_url_once(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![a]({URL})\n![b]({URL})\n')
    urlopen = mock.MagicMock(return_value=_response())

    with mock.patch('urllib.request.urlopen', urlopen):
        created = images.fetch(zet)

    assert created == [zet.path.parent / 'pic.png']
    assert urlopen.call_count == 1
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![a](./pic.png)\n![b](./pic.png)\n'
    )


def test_fetch_no_remote_images(tmp_path):
    zet = _make_zettel(tmp_path, '# Note\n\n![local](./local.png)\n')

    with mock.patch('urllib.request.urlopen') as urlopen:
        assert images.fetch(zet) == []

    urlopen.assert_not_called()
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![local](./local.png)\n'
    )


def test_fetch_preserves_line_endings(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\r\n\r\n![pic]({URL})\r\n')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        images.fetch(zet)

    assert zet.path.read_bytes() == b'# Note\r\n\r\n![pic](./pic.png)\r\n'


@pytest.mark.parametrize(
    ('url', 'content_type', 'expected'),
    [
        pytest.param(URL, None, 'pic.png', id='url with extension'),
        pytest.param(URL + '?size=2#top', None, 'pic.png', id='query'),
        pytest.param(
            'https://example.com/pic', 'image/png', 'pic.png', id='png'
        ),
        pytest.param(
            'https://example.com/pic',
            'image/jpeg; charset=binary',
            'pic.jpg',
            id='jpeg with params',
        ),
        pytest.param(
            'https://example.com/pic', None, 'pic', id='unknown type'
        ),
        pytest.param(
            'https://example.com/', 'image/gif', 'image.gif', id='empty name'
        ),
        pytest.param(
            'https://example.com/dir/', None, 'image', id='folder url'
        ),
        pytest.param(
            'https://example.com/Screen%20Shot%201.png',
            None,
            'Screen_Shot_1.png',
            id='percent encoding',
        ),
        pytest.param(
            'https://example.com/a%3Ab%2Fc.png',
            None,
            'a_b_c.png',
            id='unsafe chars',
        ),
        pytest.param(
            'https://example.com/.hidden.png',
            None,
            'hidden.png',
            id='leading dots',
        ),
    ],
)
def test_fetch_image_name(tmp_path, url, content_type, expected):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic](<{url}>)\n')
    response = _response(content_type=content_type)

    with mock.patch('urllib.request.urlopen', return_value=response):
        created = images.fetch(zet)

    assert created == [zet.path.parent / expected]
    assert zet.path.read_text(encoding='utf-8') == (
        f'# Note\n\n![pic](./{expected})\n'
    )


def test_fetch_shortens_long_image_name(tmp_path):
    name = 'a' * 200 + '.png'
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic](https://e.com/{name})\n')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    assert created == [zet.path.parent / ('a' * 96 + '.png')]


def test_fetch_shortens_long_image_extension(tmp_path):
    name = 'a' * 10 + '.' + 'b' * 100
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic](https://e.com/{name})\n')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    assert created == [zet.path.parent / name[:100]]


def test_fetch_http_error(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL})\n')
    error = urllib.error.HTTPError(URL, 404, 'Not Found', Message(), None)

    with (
        mock.patch('urllib.request.urlopen', side_effect=error),
        pytest.raises(SystemExit) as excinfo,
    ):
        images.fetch(zet)

    (msg,) = excinfo.value.args
    assert msg == f"ERROR: cannot download '{URL}': 404 Not Found"


def test_fetch_timeout_error(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL})\n')
    error = TimeoutError('timed out')

    with (
        mock.patch('urllib.request.urlopen', side_effect=error),
        pytest.raises(SystemExit) as excinfo,
    ):
        images.fetch(zet)

    (msg,) = excinfo.value.args
    assert msg == f"ERROR: cannot download '{URL}': timed out"


def test_fetch_error_leaves_zettel_untouched(tmp_path):
    zet = _make_zettel(
        tmp_path,
        '# Note\n\n'
        '![a](https://a.example.com/a.png)\n'
        '![b](https://b.example.com/b.png)\n',
    )
    error = urllib.error.URLError('connection refused')
    responses = [_response(), error]

    with (
        mock.patch('urllib.request.urlopen', side_effect=responses),
        pytest.raises(SystemExit) as excinfo,
    ):
        images.fetch(zet)

    (msg,) = excinfo.value.args
    assert msg == (
        "ERROR: cannot download 'https://b.example.com/b.png':"
        ' connection refused'
    )
    assert [path.name for path in zet.path.parent.iterdir()] == ['README.md']
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n'
        '![a](https://a.example.com/a.png)\n'
        '![b](https://b.example.com/b.png)\n'
    )
