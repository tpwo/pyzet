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


def test_find_remote_urls_alt_with_brackets():
    text = (
        '![a [1]](https://example.com/a.png)\n'
        '![b [c [d]]](https://example.com/b.png "Title")\n'
        '![escaped \\] bracket](https://example.com/c.png)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/a.png',
        'https://example.com/b.png',
        'https://example.com/c.png',
    ]


def test_replace_remote_images_keeps_alt_with_brackets():
    text = '![a [1]](https://example.com/a.png "Title")\n'
    links = {'https://example.com/a.png': './a.png'}
    assert images.replace_remote_images(text, links) == (
        '![a [1]](./a.png "Title")\n'
    )


def test_find_remote_urls_with_parentheses_in_url():
    text = (
        '![pic](https://example.com/A_(b).png)\n'
        '![pic](https://example.com/x_(y_(z)).png)\n'
        '![pic](<https://example.com/a)b.png>)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/A_(b).png',
        'https://example.com/x_(y_(z)).png',
        'https://example.com/a)b.png',
    ]


def test_fetch_quotes_link_to_image_with_parentheses(tmp_path):
    zet = _make_zettel(
        tmp_path, '# Note\n\n![pic](https://example.com/A_(b).png)\n'
    )

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    assert created == [zet.path.parent / 'A_(b).png']
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![pic](./A_%28b%29.png)\n'
    )
    assert images.find_remote_urls(zet.path.read_text(encoding='utf-8')) == []


@pytest.mark.parametrize(
    ('url', 'name', 'link'),
    [
        pytest.param(
            'https://example.com/a%23b.png',
            'a#b.png',
            './a%23b.png',
            id='hash',
        ),
        pytest.param(
            'https://example.com/a%29.png',
            'a).png',
            './a%29.png',
            id='closing paren',
        ),
        pytest.param(
            'https://example.com/a%20b.png',
            'a_b.png',
            './a_b.png',
            id='space',
        ),
    ],
)
def test_fetch_percent_encoded_name(tmp_path, url, name, link):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic](<{url}>)\n')

    with mock.patch('urllib.request.urlopen', return_value=_response()):
        created = images.fetch(zet)

    assert created == [zet.path.parent / name]
    assert zet.path.read_text(encoding='utf-8') == (
        f'# Note\n\n![pic]({link})\n'
    )


def test_find_remote_urls_skips_indented_code():
    text = (
        '    ![spaces](https://example.com/spaces.png)\n'
        '\n'
        '\t![tab](https://example.com/tab.png)\n'
        '\n'
        '![real](https://example.com/real.png)\n'
        '\n'
        '    code after a paragraph is not a code block\n'
        '![also real](https://example.com/also.png)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/real.png',
        'https://example.com/also.png',
    ]


def test_find_remote_urls_skips_multiline_code_span():
    text = (
        'Use `some\n'
        '![inline](https://example.com/inline.png)\n'
        'code` here.\n'
        '\n'
        '![real](https://example.com/real.png)\n'
        '\n'
        'Double ``ticks\n'
        '![double](https://example.com/double.png)`` span.\n'
    )
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_find_remote_urls_skips_fences_in_containers():
    text = (
        '> ```markdown\n'
        '> ![quote](https://example.com/quote.png)\n'
        '> ```\n'
        '> ![real quote](https://example.com/real-quote.png)\n'
        '\n'
        '- ```markdown\n'
        '  ![list](https://example.com/list.png)\n'
        '  ```\n'
        '- ![real list](https://example.com/real-list.png)\n'
        '\n'
        '1. ~~~\n'
        '   ![ordered](https://example.com/ordered.png)\n'
        '   ~~~\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/real-quote.png',
        'https://example.com/real-list.png',
    ]


def test_find_remote_urls_skips_fence_after_paragraph():
    text = (
        'Some text\n'
        '```markdown\n'
        '![fenced](https://example.com/fenced.png)\n'
        '```\n'
        '![real](https://example.com/real.png)\n'
    )
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_find_remote_urls_backtick_in_info_string_is_not_fence():
    text = '``` not `a` fence\n![real](https://example.com/real.png)\n'
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_find_remote_urls_skips_html_comments():
    text = (
        '<!-- ![single](https://example.com/single.png) -->\n'
        '<!--\n'
        '![multi](https://example.com/multi.png)\n'
        '\n'
        '![after blank line](https://example.com/blank.png)\n'
        '-->\n'
        '![real](https://example.com/real.png)\n'
        '<!-- comment --> ![after comment](https://example.com/after.png)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/real.png',
        'https://example.com/after.png',
    ]


def test_find_remote_urls_skips_escaped_image():
    text = (
        '\\![escaped](https://example.com/escaped.png)\n'
        '\\\\![real](https://example.com/real.png)\n'
    )
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_replace_remote_images_keeps_escaped_image():
    text = '\\![escaped](https://example.com/escaped.png)\n'
    links = {'https://example.com/escaped.png': './escaped.png'}
    assert images.replace_remote_images(text, links) == text


def test_find_remote_urls_skips_malformed_url(caplog):
    text = '![bad](http://[bad/x.png)\n![real](https://example.com/real.png)\n'
    assert images.find_remote_urls(text) == ['https://example.com/real.png']
    assert "skipping malformed URL 'http://[bad/x.png'" in caplog.text


def test_fetch_non_image_content_type(tmp_path):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL})\n')
    response = _response(b'<html>login</html>', content_type='text/html')

    with (
        mock.patch('urllib.request.urlopen', return_value=response),
        pytest.raises(SystemExit) as excinfo,
    ):
        images.fetch(zet)

    (msg,) = excinfo.value.args
    assert msg == (
        f"ERROR: cannot download '{URL}': unexpected content type 'text/html'"
    )
    assert [path.name for path in zet.path.parent.iterdir()] == ['README.md']
    assert zet.path.read_text(encoding='utf-8') == (
        f'# Note\n\n![pic]({URL})\n'
    )


@pytest.mark.parametrize(
    'content_type',
    [
        pytest.param('application/octet-stream', id='octet-stream'),
        pytest.param('binary/octet-stream', id='binary'),
        pytest.param(None, id='missing header'),
    ],
)
def test_fetch_generic_content_type_is_allowed(tmp_path, content_type):
    zet = _make_zettel(tmp_path, f'# Note\n\n![pic]({URL})\n')
    response = _response(content_type=content_type)

    with mock.patch('urllib.request.urlopen', return_value=response):
        created = images.fetch(zet)

    assert created == [zet.path.parent / 'pic.png']
    assert zet.path.read_text(encoding='utf-8') == (
        '# Note\n\n![pic](./pic.png)\n'
    )


def test_find_remote_urls_ignores_invalid_images():
    text = (
        '![ref][id]\n'
        '![shortcut]\n'
        '[id]: https://example.com/ref.png\n'
        '![empty]()\n'
        '![unclosed\n'
        '![angle](<https://example.com/angle.png)\n'
        '![unbalanced](https://example.com/a_(b.png)\n'
        '![bad title](https://example.com/title.png "unclosed)\n'
        '![trailing](https://example.com/trailing.png extra)\n'
        '![real](https://example.com/real.png)\n'
    )
    assert images.find_remote_urls(text) == ['https://example.com/real.png']


def test_find_remote_urls_unescapes_url():
    text = (
        '![esc](https://example.com/a\\(b\\).png)\n'
        '![esc](<https://example.com/a\\>b.png>)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/a(b).png',
        'https://example.com/a>b.png',
    ]


def test_find_remote_urls_comment_before_fence_like_lines():
    text = (
        'Text <!-- comment\n'
        '```\n'
        '![hidden](https://example.com/hidden.png)\n'
        '-->\n'
        '![real](https://example.com/real.png)\n'
        '\n'
        'Text <!-- comment\n'
        '``` -->\n'
        '![real after fence](https://example.com/real-after.png)\n'
        '\n'
        'Text <!-- comment\n'
        '``` --> ![after](https://example.com/after.png)\n'
        '![also real](https://example.com/also.png)\n'
    )
    assert images.find_remote_urls(text) == [
        'https://example.com/real.png',
        'https://example.com/real-after.png',
        'https://example.com/after.png',
        'https://example.com/also.png',
    ]


def test_find_remote_urls_unclosed_image_at_end_of_text():
    text = '![eof](https://example.com/eof.png'
    assert images.find_remote_urls(text) == []
