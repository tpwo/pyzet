"""Logic for finding, parsing and selecting zettels."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
from datetime import UTC
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING
from typing import NamedTuple

import pyzet.constants as const
from pyzet.config import Config
from pyzet.grep import parse_grep_patterns
from pyzet.utils import get_git_output

if TYPE_CHECKING:
    from pyzet.cli import AppState
    from pyzet.config import Config


class Zettel(NamedTuple):
    """Represents a single zettel.

    Zettel contents are skipped for performance reasons.
    """

    title: str
    id: str
    tags: tuple[str, ...]
    path: Path


# Define from which number we count zettels where user has to interactively
# provide a number to e.g. open a given zettel. Currently it's 1 which seems to
# be more user friendly.
START_COUNT_FROM = 1


def get_all(path: Path, *, is_reversed: bool = False) -> list[Zettel]:
    """Get all zettels from a given repo.

    First zettel in the list is the newest one (the last one added),
    but it can be reversed with `is_reversed`.
    """
    if not path.is_dir():
        raise SystemExit(f"ERROR: folder {path} doesn't exist.")
    items: list[Zettel] = []
    for item in sorted(path.iterdir(), reverse=not is_reversed):
        if item.is_dir():
            try:
                items.append(get_from_dir(item))
                logging.debug('get_all: found %s', items[-1])
            except FileNotFoundError:
                logging.warning("empty zet folder '%s' detected", item.name)
            except ValueError:
                # Skips dirs with different naming convention and skips
                # zettels without a text in the first line (i.e. during
                # editing).
                logging.debug("get_zettels: ValueError '%s'", item.absolute())
    if items == []:
        raise SystemExit('ERROR: there are no zettels at given repo.')
    return items


def select_from_grep(
    args: AppState, config: Config, *, skip_confirmation: bool = False
) -> Zettel:
    """Let the user select one of the zettels that match the patterns.

    With `skip_confirmation`, a single match is returned without asking.
    """
    matches = get_from_grep(args, config)

    num_matches = len(matches)
    confirmation_threshold = 25

    if num_matches == 1:
        match = matches[START_COUNT_FROM]
        if skip_confirmation:
            return match
        print(f'[1] {get_repr(match, args)}')
        try:
            if input('Continue? (Y/n): ') != 'n':
                return match
        except KeyboardInterrupt as err:
            raise SystemExit('\naborting') from err
        else:
            raise SystemExit('aborting')

    elif num_matches > confirmation_threshold:
        prompt = f'Are you sure to display {num_matches} matches? (y/N): '
        try:
            if input(prompt) != 'y':
                raise SystemExit('aborting')
        except KeyboardInterrupt as err:
            raise SystemExit('\naborting') from err

    zero_padding = len(str(num_matches))
    for idx, zet in matches.items():
        print(f'[{str(idx).zfill(zero_padding)}] {get_repr(zet, args)}')

    while True:
        try:
            user_input = input('#? ')
            if user_input == '':
                raise SystemExit('\naborting')
            try:
                idx = int(user_input)
                return matches[idx]
            except (KeyError, ValueError):
                print('Wrong ID provided!')
        except KeyboardInterrupt as err:
            raise SystemExit('\naborting') from err


def select(
    args: AppState, config: Config, *, skip_confirmation: bool = False
) -> Zettel:
    """Get a zettel selected by ID or patterns, or the newest one.

    With `skip_confirmation`, a single pattern match is returned without
    asking.
    """
    if args.id is not None:
        return get_from_id(args.id, config.repo)
    if args.patterns:
        return select_from_grep(
            args, config, skip_confirmation=skip_confirmation
        )
    return get_last(config.repo)


def get_from_grep(args: AppState, config: Config) -> dict[int, Zettel]:
    """Get zettels that match the patterns, numbered from the newest one.

    All patterns have to match, and the letter case is ignored.
    """
    if _patterns_empty(args.patterns):
        raise SystemExit('Wrong value provided (empty or whitespace)!')
    opts = ['-I', '--all-match', '--name-only', '--ignore-case']
    opts.extend(
        [
            *parse_grep_patterns(args.patterns),
            '--',
            f'*/{const.ZETTEL_FILENAME}',
        ]
    )
    try:
        out = get_git_output(config, 'grep', opts).decode()
    except subprocess.CalledProcessError as err:
        raise SystemExit('No zettels found!') from err

    # `git grep` output is alphabetical which means that oldest zettels will be
    # the first showed. We want to reverse it, so matches with the smallest IDs
    # are newest.
    lines = reversed(out.splitlines())

    matches: dict[int, Zettel] = {}
    for idx, filename in enumerate(lines, start=START_COUNT_FROM):
        matches[idx] = get(Path(config.repo, filename))
    return matches


def _patterns_empty(patterns: list[str]) -> bool:
    """Return True if all provided patterns are empty str or whitespace."""
    return all(s == '' or s.isspace() for s in patterns)


def get_from_id(id_: str, repo: Path) -> Zettel:
    """Get zettel from its ID given repo path."""
    try:
        return get_from_dir(Path(repo, const.ZETDIR, id_))
    except FileNotFoundError as err:
        raise SystemExit(f"ERROR: zettel '{id_}' doesn't exist.") from err


def get_last(repo: Path) -> Zettel:
    """Get the last zettel from a given repo."""
    return get_all(Path(repo, const.ZETDIR), is_reversed=False)[0]


def get_from_dir(dirpath: Path) -> Zettel:
    """Get zettel from a directory named after its ID."""
    return get(Path(dirpath, const.ZETTEL_FILENAME))


def get(path: Path) -> Zettel:
    """Get zettel from a full path."""
    if path.is_dir():
        raise ValueError

    title_line, tags_line = _get_first_and_last_line(path)
    if title_line == '':
        raise ValueError

    tags = get_tags(tags_line.strip()) if tags_line.startswith(4 * ' ') else ()

    id_ = path.parent.name

    zettel = Zettel(
        id=id_,
        title=get_markdown_title(title_line.strip(), id_),
        path=path,
        tags=tags,
    )
    logging.debug('zettel.get: %s', zettel)
    return zettel


def get_repr(zet: Zettel, args: AppState) -> str:
    """Return a printable representation of a zettel."""
    tags = ''
    if args.tags:
        with contextlib.suppress(ValueError):
            tags = '\n' + 4 * ' ' + get_tags_str(zet)
    if args.pretty:
        return f'{get_timestamp(zet.id)} -- {zet.title}{tags}'
    return f'{zet.id} -- {zet.title}{tags}'


def get_timestamp(id_: str) -> str:
    """Parse zettel ID into a `YYYY-MM-DD HH:MM:SS` str."""
    return (
        datetime.strptime(id_, const.ZULU_DATETIME_FORMAT)
        .replace(tzinfo=UTC)
        .strftime(const.PRETTY_DATETIME_FORMAT)
    )


def links_to(zet: Zettel, target: str) -> bool:
    """Check for relative Markdown links to another zettel."""
    if zet.id == target:
        return False
    pattern = re.compile(
        rf'\]\(\.\./{re.escape(target)}(?:/(?:README\.md)?)?(?:#[^)\s]*)?\)'
    )
    with zet.path.open(encoding='utf-8', errors='replace') as file:
        return any(pattern.search(line) for line in file)


def get_md_link(zet: Zettel) -> str:
    """Return a representation of a zettel that is a relative Markdown link.

    Asterisk at the beginning is a Markdown syntax for an unordered list,
    as links to zettels are usually just used in references section of a
    zettel.
    """
    return f'* [{zet.id}](../{zet.id}) {zet.title}'


def get_markdown_title(title_line: str, id_: str) -> str:
    """Extract Markdown title if it is formatted correctly.

    Otherwise, returns the whole line and logs a warning. 'title_line'
    arg should have newline characters stripped.

    Raises ValueError if empty or whitespace only title is given as
    input.
    """
    if title_line == '':
        raise ValueError('Empty zettel title found')
    result = re.match(const.MARKDOWN_TITLE, title_line)
    if not result:
        logging.warning('wrong title formatting: %s "%s"', id_, title_line)
        return title_line
    res = result.groups()[0]
    logging.debug("get_markdown_title: '%s' -> '%s'", title_line, res)
    return res


def get_tags(line: str) -> tuple[str, ...]:
    """Parse tags from a line of text."""
    tags = tuple(sorted(tag.lstrip('#') for tag in line.split()))
    logging.debug('get_tags: got %s', tags)
    return tags


def get_tags_str(zettel: Zettel) -> str:
    """Parse zettel tags into a printable repr."""
    if zettel.tags == ():
        raise ValueError
    return '#' + ' #'.join(zettel.tags)


def _get_first_and_last_line(path: Path) -> tuple[str, str]:
    """Get the first and the last line from a given file.

    It uses file.seek() to look from the end of the file. It's fast but
    requires the file to be opened in binary mode.

    Reference:
    https://stackoverflow.com/a/54278929/14458327
    """
    with path.open('rb') as file:
        title_line = file.readline().decode('utf-8')
        try:
            file.seek(-2, os.SEEK_END)
            while file.read(1) != b'\n':
                file.seek(-2, os.SEEK_CUR)
        except OSError:  # file has only a single line
            file.seek(0)
        tags_line = file.readline().decode('utf-8')
    return title_line, tags_line
