"""Logic for downloading remote images referenced by zettels."""

from __future__ import annotations

import http.client
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

import pyzet.constants as const

if TYPE_CHECKING:
    from collections.abc import Iterator
    from collections.abc import Mapping

    from pyzet.zettel import Zettel

# Inline Markdown image, e.g. `![alt](https://example.com/image.png)`.
# The URL can be wrapped in angle brackets and followed by a title.
_IMAGE = re.compile(
    r'!\[(?P<alt>[^\]\n]*)\]\(\s*'
    r'(?P<url><[^>\n]*>|[^)\s]+)'
    r'(?P<title>\s+(?:"[^"\n]*"|\'[^\'\n]*\'))?'
    r'\s*\)'
)
_FENCE = re.compile(r' {0,3}(?P<marker>`{3,}|~{3,})(?P<rest>.*)')
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\s]')

_USER_AGENT = f'pyzet/{const.VERSION}'
_TIMEOUT = 30
MAX_NAME_LEN = 100
_EXTENSIONS = {
    'image/avif': '.avif',
    'image/bmp': '.bmp',
    'image/gif': '.gif',
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/svg+xml': '.svg',
    'image/tiff': '.tiff',
    'image/webp': '.webp',
}


def fetch(zet: Zettel) -> list[Path]:
    """Download remote images referenced by a zettel and link them locally.

    Images are saved in the zettel's folder, and their URLs are replaced
    with relative links to the downloaded files. Nothing is changed if any
    of the images cannot be downloaded. Returns the created files.
    """
    with zet.path.open(encoding='utf-8', newline='') as file:
        text = file.read()

    urls = find_remote_urls(text)
    if not urls:
        return []

    downloads = {url: _download(url) for url in urls}

    links: dict[str, str] = {}
    created: list[Path] = []
    for url, (content, content_type) in downloads.items():
        folder = zet.path.parent
        name = _unique_name(_get_image_name(url, content_type), folder)
        path = Path(folder, name)
        path.write_bytes(content)
        links[url] = f'./{name}'
        created.append(path)
        logging.info(f"fetch: downloaded '{url}' to '{path.absolute()}'")

    with zet.path.open('w', encoding='utf-8', newline='') as file:
        file.write(replace_remote_images(text, links))

    return created


def find_remote_urls(text: str) -> list[str]:
    """Return unique URLs of remote images referenced in Markdown text."""
    urls: list[str] = []
    for _, match in _iter_matches(text):
        url = _get_url(match)
        if _is_remote(url) and url not in urls:
            urls.append(url)
    return urls


def replace_remote_images(text: str, links: Mapping[str, str]) -> str:
    """Replace URLs of remote images with the given local links."""
    parts: list[str] = []
    last = 0
    for offset, match in _iter_matches(text):
        link = links.get(_get_url(match))
        if link is None:
            continue
        parts.append(text[last : offset + match.start()])
        parts.append(_format_image(match, link))
        last = offset + match.end()
    parts.append(text[last:])
    return ''.join(parts)


def _iter_matches(text: str) -> Iterator[tuple[int, re.Match[str]]]:
    """Yield image matches that are outside code blocks and code spans.

    Each match is returned together with the offset of its line in text.
    """
    fence: str | None = None
    offset = 0
    for line in text.splitlines(keepends=True):
        fence_line = _get_fence(line)
        if fence is None:
            if fence_line is not None:
                fence = fence_line[0]
            else:
                yield from _iter_line_matches(line, offset)
        elif fence_line is not None and _closes_fence(fence_line, fence):
            fence = None
        offset += len(line)


def _get_fence(line: str) -> tuple[str, str] | None:
    """Return the code fence marker and the rest of the line, if any."""
    match = _FENCE.match(line)
    if match is None:
        return None
    return match.group('marker'), match.group('rest').strip()


def _closes_fence(fence_line: tuple[str, str], fence: str) -> bool:
    """Return True if a fence line closes the currently opened fence."""
    marker, rest = fence_line
    return marker[0] == fence[0] and len(marker) >= len(fence) and rest == ''


def _iter_line_matches(
    line: str, offset: int
) -> Iterator[tuple[int, re.Match[str]]]:
    spans = _get_code_spans(line)
    for match in _IMAGE.finditer(line):
        if not any(start <= match.start() < end for start, end in spans):
            yield offset, match


def _get_code_spans(line: str) -> list[tuple[int, int]]:
    """Return ranges of inline code spans in a line."""
    spans: list[tuple[int, int]] = []
    idx = 0
    while (start := line.find('`', idx)) != -1:
        end_of_ticks = start
        while end_of_ticks < len(line) and line[end_of_ticks] == '`':
            end_of_ticks += 1
        ticks = line[start:end_of_ticks]
        close = line.find(ticks, end_of_ticks)
        if close == -1:
            break
        spans.append((start, close + len(ticks)))
        idx = close + len(ticks)
    return spans


def _get_url(match: re.Match[str]) -> str:
    """Extract the image URL from a Markdown image match."""
    url = match.group('url')
    if url.startswith('<') and url.endswith('>'):
        return url[1:-1]
    return url


def _is_remote(url: str) -> bool:
    """Return True if the URL points to a remote resource."""
    return urllib.parse.urlsplit(url).scheme in {'http', 'https'}


def _format_image(match: re.Match[str], link: str) -> str:
    """Build a Markdown image with a new link, keeping alt text and title."""
    return f'![{match.group("alt")}]({link}{match.group("title") or ""})'


def _download(url: str) -> tuple[bytes, str | None]:
    """Download a file from a URL and return its content and type."""
    request = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            return response.read(), response.headers.get('Content-Type')
    except (http.client.HTTPException, OSError, ValueError) as err:
        raise SystemExit(
            f"ERROR: cannot download '{url}': {_get_err_reason(err)}"
        ) from err


def _get_err_reason(err: Exception) -> str:
    """Return a short, human readable reason of a download error."""
    if isinstance(err, urllib.error.HTTPError):
        return f'{err.code} {err.reason}'
    if isinstance(err, urllib.error.URLError):
        return str(err.reason)
    return str(err)


def _get_image_name(url: str, content_type: str | None) -> str:
    """Derive a file name for an image from its URL and content type."""
    path = urllib.parse.urlsplit(url).path
    name = urllib.parse.unquote(path.rsplit('/', 1)[-1])
    name = _UNSAFE_CHARS.sub('_', name).strip(' .')
    if not name:
        name = 'image'
    if not Path(name).suffix:
        name += _EXTENSIONS.get(_get_media_type(content_type), '')
    return _shorten(name)


def _get_media_type(content_type: str | None) -> str:
    """Return the media type from a Content-Type header value."""
    if content_type is None:
        return ''
    return content_type.partition(';')[0].strip().lower()


def _shorten(name: str) -> str:
    """Limit the length of a file name, keeping its extension."""
    if len(name) <= MAX_NAME_LEN:
        return name
    suffix = Path(name).suffix
    if len(suffix) >= MAX_NAME_LEN:
        return name[:MAX_NAME_LEN]
    return name[: MAX_NAME_LEN - len(suffix)] + suffix


def _unique_name(name: str, folder: Path) -> str:
    """Return a file name that doesn't collide with existing files."""
    suffix = Path(name).suffix
    stem = name[: -len(suffix)] if suffix else name
    candidate = name
    counter = 1
    while Path(folder, candidate).exists():
        candidate = f'{stem}-{counter}{suffix}'
        counter += 1
    return candidate
