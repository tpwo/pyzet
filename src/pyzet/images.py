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
from typing import NamedTuple

import pyzet.constants as const

if TYPE_CHECKING:
    from collections.abc import Iterator
    from collections.abc import Mapping

    from pyzet.zettel import Zettel

_FENCE = re.compile(r' {0,3}(?P<marker>`{3,}|~{3,})(?P<rest>.*)')
_BLOCK_QUOTE = re.compile(r'[ \t]*(?:>[ \t]*)+')
_LIST_MARKER = re.compile(r'[ \t]*(?:[-+*]|\d{1,9}[.)])[ \t]+')
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\s]')
_ESCAPE = re.compile(r'\\([!-/:-@\[-`{-~])')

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
# Content types that don't tell whether the file is an image. Some servers
# send them for images, so they're accepted as well.
_GENERIC_MEDIA_TYPES = frozenset(
    {'', 'application/octet-stream', 'binary/octet-stream'}
)


class Image(NamedTuple):
    """An inline Markdown image found in a text.

    `start` and `end` are offsets of the image in the text, and `title`
    keeps the whitespace that separates it from the URL.
    """

    start: int
    end: int
    alt: str
    url: str
    title: str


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
    folder = zet.path.parent
    for url, (content, content_type) in downloads.items():
        name = _unique_name(_get_image_name(url, content_type), folder)
        path = Path(folder, name)
        path.write_bytes(content)
        links[url] = f'./{urllib.parse.quote(name)}'
        created.append(path)
        logging.info(f"fetch: downloaded '{url}' to '{path.absolute()}'")

    with zet.path.open('w', encoding='utf-8', newline='') as file:
        file.write(replace_remote_images(text, links))

    return created


def find_remote_urls(text: str) -> list[str]:
    """Return unique URLs of remote images referenced in Markdown text."""
    urls: list[str] = []
    for image in _iter_images(text):
        scheme = _get_url_scheme(image.url)
        if scheme is None:
            logging.warning("fetch: skipping malformed URL '%s'", image.url)
            continue
        if scheme in {'http', 'https'} and image.url not in urls:
            urls.append(image.url)
    return urls


def replace_remote_images(text: str, links: Mapping[str, str]) -> str:
    """Replace URLs of remote images with the given local links."""
    parts: list[str] = []
    last = 0
    for image in _iter_images(text):
        link = links.get(image.url)
        if link is None:
            continue
        parts.append(text[last : image.start])
        parts.append(f'![{image.alt}]({link}{image.title})')
        last = image.end
    parts.append(text[last:])
    return ''.join(parts)


def _iter_images(text: str) -> Iterator[Image]:
    """Yield images that are not in code blocks, code spans or comments.

    Consecutive lines of inline content are scanned together, as code spans
    and HTML comments can span multiple lines. Chunks of inline content are
    separated by blank lines, code blocks and comments, which is how
    Markdown is parsed.
    """
    fence: str | None = None
    in_comment = False
    chunk_start = 0
    chunk: list[str] = []
    offset = 0

    for line in text.splitlines(keepends=True):
        line_offset = offset
        offset += len(line)
        rest = line
        content = line.rstrip('\r\n')

        if fence is not None:
            fence_line = _get_fence(_strip_container(content))
            if fence_line is not None and _closes_fence(fence_line, fence):
                fence = None
            continue

        if in_comment:
            tail = _strip_comment_remainder(line, content, line_offset)
            if tail is None:
                continue
            rest, content, line_offset = tail
            in_comment = False

        if not content.strip():
            if chunk:
                images, in_comment = _scan_inline(''.join(chunk), chunk_start)
                yield from images
                chunk = []
            continue

        fence_line = _get_fence(_strip_container(content))
        if fence_line is not None:
            if chunk:
                # A fence can interrupt a paragraph, but not a comment.
                images, in_comment = _scan_inline(''.join(chunk), chunk_start)
                yield from images
                chunk = []
                if in_comment:
                    tail = _strip_comment_remainder(line, content, line_offset)
                    if tail is None:
                        continue
                    rest, content, line_offset = tail
                    in_comment = False
                    if not content.strip():
                        continue
                    fence_line = None
            if fence_line is not None:
                fence = fence_line[0]
                continue

        if not chunk:
            if _get_indent(content) >= 4:
                # An indented code block.
                continue
            chunk_start = line_offset
        chunk.append(rest)

    if chunk:
        images, _ = _scan_inline(''.join(chunk), chunk_start)
        yield from images


def _strip_comment_remainder(
    line: str, content: str, line_offset: int
) -> tuple[str, str, int] | None:
    """Return the text after `-->` on a line inside an HTML comment.

    Returns None if the comment continues on the next line.
    """
    end = content.find('-->')
    if end == -1:
        return None
    rest = line[end + 3 :]
    return rest, rest.rstrip('\r\n'), line_offset + end + 3


def _scan_inline(chunk: str, offset: int) -> tuple[list[Image], bool]:
    """Find images in a chunk of inline Markdown.

    Returns the images and whether the chunk ends inside an HTML comment.
    """
    images: list[Image] = []
    idx = 0
    length = len(chunk)
    while idx < length:
        char = chunk[idx]
        if char == '\\':
            idx += 2
            continue
        if char == '`':
            ticks = _count_ticks(chunk, idx)
            close = _find_closing_ticks(chunk, idx + ticks, ticks)
            idx = idx + ticks if close == -1 else close + ticks
            continue
        if chunk.startswith('<!--', idx):
            end = chunk.find('-->', idx + 4)
            if end == -1:
                return images, True
            idx = end + 3
            continue
        if char == '!' and chunk.startswith('![', idx):
            image = _parse_image(chunk, idx)
            if image is not None:
                images.append(
                    Image(
                        offset + image.start,
                        offset + image.end,
                        image.alt,
                        image.url,
                        image.title,
                    )
                )
                idx = image.end
                continue
        idx += 1
    return images, False


def _strip_container(line: str) -> str:
    """Strip block quote and list markers from the start of a line."""
    rest = _BLOCK_QUOTE.sub('', line, count=1)
    return _LIST_MARKER.sub('', rest, count=1)


def _get_indent(line: str) -> int:
    """Return the number of columns of whitespace at the line start."""
    indent = 0
    spaces = len(line) - len(line.lstrip(' \t'))
    for char in line[:spaces]:
        indent += 1 if char == ' ' else 4 - indent % 4
    return indent


def _get_fence(line: str) -> tuple[str, str] | None:
    """Return the code fence marker and the rest of the line, if any."""
    match = _FENCE.match(line)
    if match is None:
        return None
    marker = match.group('marker')
    rest = match.group('rest').strip()
    if marker[0] == '`' and '`' in rest:
        return None
    return marker, rest


def _closes_fence(fence_line: tuple[str, str], fence: str) -> bool:
    """Return True if a fence line closes the currently opened fence."""
    marker, rest = fence_line
    return marker[0] == fence[0] and len(marker) >= len(fence) and rest == ''


def _count_ticks(text: str, idx: int) -> int:
    """Return the number of backticks in a run starting at `idx`."""
    end = idx
    while end < len(text) and text[end] == '`':
        end += 1
    return end - idx


def _find_closing_ticks(text: str, start: int, ticks: int) -> int:
    """Return the index of a run of exactly `ticks` backticks, or -1."""
    idx = start
    while (idx := text.find('`', idx)) != -1:
        run = _count_ticks(text, idx)
        if run == ticks:
            return idx
        idx += run
    return -1


def _parse_image(text: str, start: int) -> Image | None:
    """Parse an inline image starting at `start`, if it's valid Markdown."""
    alt_end = _find_closing_bracket(text, start + 2)
    if alt_end == -1:
        return None
    idx = alt_end + 1
    if idx >= len(text) or text[idx] != '(':
        return None
    url, idx = _parse_url(text, _skip_spaces(text, idx + 1))
    if url is None:
        return None
    title, idx = _parse_title(text, idx)
    idx = _skip_spaces(text, idx)
    if idx >= len(text) or text[idx] != ')':
        return None
    return Image(start, idx + 1, text[start + 2 : alt_end], url, title)


def _find_closing_bracket(text: str, start: int) -> int:
    """Return the index of the bracket that closes the alt text."""
    depth = 1
    idx = start
    while idx < len(text):
        char = text[idx]
        if char == '\\':
            idx += 2
            continue
        if char == '[':
            depth += 1
        elif char == ']':
            depth -= 1
            if depth == 0:
                return idx
        idx += 1
    return -1


def _skip_spaces(text: str, idx: int) -> int:
    """Return the index of the first non-whitespace character."""
    while idx < len(text) and text[idx] in ' \t\r\n':
        idx += 1
    return idx


def _parse_url(text: str, idx: int) -> tuple[str | None, int]:
    """Parse an image destination and return it with the new index."""
    if idx < len(text) and text[idx] == '<':
        end = idx + 1
        while end < len(text) and text[end] not in '>\n':
            end += 2 if text[end] == '\\' else 1
        if end >= len(text) or text[end] != '>':
            return None, idx
        return _unescape(text[idx + 1 : end]), end + 1

    depth = 0
    end = idx
    while end < len(text):
        char = text[end]
        if char == '\\' and end + 1 < len(text):
            end += 2
            continue
        if char in ' \t\r\n' or ord(char) < 0x20:
            break
        if char == '(':
            depth += 1
        elif char == ')':
            if depth == 0:
                break
            depth -= 1
        end += 1
    if end == idx or depth != 0:
        return None, idx
    return _unescape(text[idx:end]), end


def _parse_title(text: str, idx: int) -> tuple[str, int]:
    """Parse an optional image title and return it with the new index."""
    start = idx
    idx = _skip_spaces(text, idx)
    if idx == start or idx >= len(text) or text[idx] not in '"\'':
        return '', start
    quote = text[idx]
    end = idx + 1
    while end < len(text) and text[end] != quote:
        end += 2 if text[end] == '\\' else 1
    if end >= len(text):
        return '', start
    return text[start : end + 1], end + 1


def _unescape(text: str) -> str:
    """Replace backslash escapes with the escaped character."""
    return _ESCAPE.sub(r'\1', text)


def _get_url_scheme(url: str) -> str | None:
    """Return the scheme of a URL, or None if the URL is malformed."""
    try:
        return urllib.parse.urlsplit(url).scheme
    except ValueError:
        return None


def _download(url: str) -> tuple[bytes, str | None]:
    """Download a file from a URL and return its content and type."""
    request = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            content_type = response.headers.get('Content-Type')
            if not _is_image_type(content_type):
                raise SystemExit(
                    f"ERROR: cannot download '{url}': unexpected content"
                    f" type '{_get_media_type(content_type)}'"
                )
            return response.read(), content_type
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


def _is_image_type(content_type: str | None) -> bool:
    """Return False if the content type clearly isn't an image."""
    media_type = _get_media_type(content_type)
    return (
        media_type.startswith('image/') or media_type in _GENERIC_MEDIA_TYPES
    )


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
