"""Logic for handling top-level user's operations.

These operations should either return 0 if successful, or raise
SystemExit if something goes wrong.
"""

from __future__ import annotations

import itertools
import logging
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import UTC
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pyzet.constants as const
from pyzet import images
from pyzet import zettel
from pyzet.config import Config
from pyzet.utils import call_git
from pyzet.utils import get_git_output
from pyzet.utils import get_git_remote_url
from pyzet.utils import page_output

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pyzet.cli import AppState
    from pyzet.config import Config
    from pyzet.zettel import Zettel


def query(args: AppState, config: Config) -> int:
    """Query zettel titles (not contents) and allow to open them."""
    matches = _get_matches(args, config)
    num_matches = len(matches)

    zero_padding = len(str(num_matches))
    for idx, zet in matches.items():
        print(f'[{str(idx).zfill(zero_padding)}] {zettel.get_repr(zet, args)}')

    if num_matches == 1:
        return _open_single_match(matches[1], config)
    try:
        return _open_multiple_matches(matches, config)
    except KeyboardInterrupt as err:
        raise SystemExit('\naborting') from err


def _get_matches(args: AppState, config: Config) -> dict[int, Zettel]:
    matches: dict[int, Zettel] = {}
    idx = 1
    for note in zettel.get_all(Path(config.repo, const.ZETDIR)):
        if all(
            re.search(pattern.casefold(), note.title.casefold())
            for pattern in args.patterns
        ):
            matches[idx] = note
            idx += 1
    return matches


def _open_single_match(note: Zettel, config: Config) -> int:
    try:
        if input('Open? (Y/n): ') != 'n':
            _open_file(note.path, config)
            return 0
    except KeyboardInterrupt as err:
        raise SystemExit('\naborting') from err
    else:
        raise SystemExit('aborting')


def _open_multiple_matches(matches: dict[int, Zettel], config: Config) -> int:
    user_input = input('#? ')
    if user_input == '':
        raise SystemExit('aborting')
    try:
        idx = int(user_input)
    except ValueError as err:
        raise SystemExit('Wrong ID provided!') from err
    else:
        try:
            _open_file(matches[idx].path, config)
        except KeyError as err:
            raise SystemExit('Wrong ID provided!') from err
        else:
            return 0


def get_remote_url(args: AppState, config: Config) -> int:
    """Print URL of the chosen git remote."""
    print(get_git_remote_url(config, args.name))
    return 0


def list_zettels(args: AppState, path: Path) -> int:
    """Show all zettels from a given repo.

    By default they're displayed in a descending order, but it can be reversed.
    """
    if args.id is not None:
        zettel.get_from_id(args.id, path)

    lines = [
        zettel.get_repr(zet, args)
        for zet in zettel.get_all(
            Path(path, const.ZETDIR), is_reversed=args.reverse
        )
        if args.id is None or zettel.links_to(zet, args.id)
    ]
    if lines:
        page_output('\n'.join(lines))

    return 0


def clean_zet_repo(
    repo_path: Path, *, is_dry_run: bool, is_force: bool
) -> int:
    """Delete empty zettel folders.

    Folders are deleted only with `is_force` and without `is_dry_run`.
    Otherwise, they are only listed.
    """
    is_any_empty = False
    for folder in sorted(
        Path(repo_path, const.ZETDIR).iterdir(), reverse=True
    ):
        if folder.is_dir() and _is_empty(folder):
            is_any_empty = True
            if is_force and not is_dry_run:
                print(f'deleting {folder.name}')
                folder.rmdir()
            else:
                print(f'will delete {folder.name}')
    if is_any_empty and not is_force:
        print("use '--force' to proceed with deletion")
    return 0


def init_repo(config: Config, branch_name: str) -> int:
    """Initialize a git repository in a given path."""
    # We create both main ZK folder, and the folder that keeps all the
    # zettels. This is split, as each one can raise an Exception, and
    # we'd like to have a nice error message in such case.
    _create_empty_folder(config.repo)
    _create_empty_folder(Path(config.repo, const.ZETDIR))
    call_git(config, 'init', ('--initial-branch', branch_name))
    logging.info(f"init: create git repo '{config.repo.absolute()}'")
    return 0


def _create_empty_folder(path: Path) -> None:
    """Create empty folder or does nothing if it exists."""
    if path.exists():
        if not path.is_dir():
            raise SystemExit(
                f"ERROR: '{path.as_posix()}' exists and is a file."
            )
        if not _is_empty(path):
            raise SystemExit(
                f"ERROR: '{path.as_posix()}' folder exists and it's not empty."
            )
    else:
        path.mkdir(parents=True)


def _is_empty(folder: Path) -> bool:
    # https://stackoverflow.com/a/54216885/14458327
    return not any(Path(folder).iterdir())


def add_zettel(config: Config) -> int:
    """Add zettel and commits changes with zettel title as the message."""
    id_ = datetime.now(tz=UTC).strftime(const.ZULU_DATETIME_FORMAT)

    zettel_dir = Path(config.repo, const.ZETDIR, id_)
    try:
        zettel_dir.mkdir(parents=True)
    except FileExistsError as err:
        # IDs have a resolution of one second.
        raise SystemExit(
            f"ERROR: zettel '{id_}' already exists.\n"
            'Wait a second and try again.'
        ) from err

    zettel_path = Path(zettel_dir, const.ZETTEL_FILENAME)

    with zettel_path.open('w+') as file:
        file.write('')

    _open_file(zettel_path, config)

    try:
        zet = zettel.get(zettel_path)
    except ValueError:
        logging.info(
            f"add: zettel creation aborted '{zettel_path.absolute()}'"
        )
        print('Adding zettel aborted, cleaning up...')
        zettel_path.unlink()
        zettel_dir.rmdir()
    else:
        _commit_zettel(config, zettel_path, zet.title)
        logging.info(f"add: zettel created '{zettel_path.absolute()}'")
        print(f'{id_} was created')

    return 0


def edit_zettel(args: AppState, config: Config) -> int:
    """Edits zettel and commits changes with 'ED:' in the message."""
    zet = zettel.select(args, config)

    _open_file(zet.path, config)

    try:
        zet = zettel.get(zet.path)
    except ValueError:
        logging.info(
            f"edit: zettel modification aborted '{zet.path.absolute()}'"
        )
        print('Editing zettel aborted, restoring the version from git...')
        call_git(config, 'restore', (zet.path.as_posix(),))
    else:
        if _file_was_modified(zet.path, config):
            output = _get_files_touched_last_commit(config).decode('utf-8')
            if output == f'{const.ZETDIR}/{zet.id}/{const.ZETTEL_FILENAME}\n':
                # If we touch the same zettel as in the last commit,
                # than we automatically squash the new changes with the
                # last commit, so the Git history can be simplified.
                call_git(config, 'add', (zet.path.as_posix(),))
                call_git(config, 'commit', ('--amend', '--no-edit'))
                print(
                    f'{zet.id} was edited and auto-squashed with the last'
                    ' commit\nForce push might be required'
                )
            else:
                _commit_zettel(
                    config,
                    zet.path,
                    _get_edit_commit_msg(zet.path, zet.title, config),
                )
                print(f'{zet.id} was edited')
        else:
            print(f"{zet.id} wasn't modified")

    return 0


def _get_files_touched_last_commit(config: Config) -> bytes:
    """Return Git output listing files touched in the last commit."""
    return get_git_output(config, 'diff', ('--name-only', 'HEAD', 'HEAD^'))


def _get_edit_commit_msg(zettel_path: Path, title: str, config: Config) -> str:
    if _was_committed_to_git(zettel_path, config):
        return f'ED: {title}'
    return title


def _was_committed_to_git(filepath: Path, config: Config) -> bool:
    """Return True if a file was committed to git.

    If 'git log' output is empty, the file wasn't committed.
    """
    return get_git_output(config, 'log', (filepath.as_posix(),)) != b''


def _file_was_modified(filepath: Path, config: Config) -> bool:
    """Return True if a file was modified in a working dir."""
    # Run 'git add' to avoid false negatives, as 'git diff --staged' is
    # used for detection. This is important when there are external
    # factors that impact the committing process (like pre-commit).
    call_git(config, 'add', (filepath.as_posix(),))

    git_diff_out = get_git_output(
        config, 'diff', ('--staged', filepath.as_posix())
    )
    # If 'git diff' output is empty, the file wasn't modified.
    return git_diff_out != b''


def _open_file(filename: Path, config: Config) -> None:
    editor_path = Path(config.editor).expanduser().as_posix()
    if shutil.which(editor_path) is None:
        raise SystemExit(f"ERROR: editor '{editor_path}' cannot be found.")
    try:
        cmd = (config.editor, *config.editor_args, filename.as_posix())
        subprocess.run(cmd, check=False)
    except FileNotFoundError as err:
        raise SystemExit(
            f'ERROR: cannot open {filename.as_posix()} with {editor_path}.'
        ) from err


def remove_zettel(args: AppState, config: Config) -> int:
    """Remove zettel and commits changes with 'RM:' in the message."""
    zet = zettel.select(args, config, skip_confirmation=True)
    prompt = (
        f'{zet.id} `{zet.title}` will be deleted including all files '
        'that might be inside.\nAre you sure? (y/N): '
    )
    try:
        if input(prompt) != 'y':
            raise SystemExit('aborting')
    except KeyboardInterrupt as err:
        raise SystemExit('\naborting') from err

    # All files in given zettel folder are removed one by one. This
    # might be slower than shutil.rmtree() but gives nice log entry for
    # each file.
    for file in zet.path.parent.iterdir():
        file.unlink()
        logging.info(f"remove: delete '{file}'")
        print(f'{file} was removed')

    # `-u` stages only deletions of files known to git, so untracked files
    # that were removed as well (e.g. `.DS_Store`) don't make `git add` fail.
    folder = zet.path.parent.as_posix()
    _commit_zettel(
        config,
        zet.path,
        f'RM: {zet.title}',
        add_args=('-u', '--', folder),
    )

    # If dir is removed before committing, git raises a warning that dir
    # doesn't exist.
    zet.path.parent.rmdir()
    logging.info(f"remove: delete folder '{zet.path.parent}'")
    print(f'{zet.id} was removed')

    return 0


def fetch_images(args: AppState, config: Config) -> int:
    """Download remote images referenced by zettels and link them locally.

    With `--all`, zettels that cannot be processed are reported, the rest
    are still processed, and a non-zero exit code is returned at the end.
    """
    failed = False
    for zet in _get_zettels_to_fetch(args, config):
        try:
            _fetch_zettel_images(zet, config)
        except SystemExit as err:
            if not args.all_zettels:
                raise
            print(f'{zet.id}: {err}', file=sys.stderr)
            failed = True
    return 1 if failed else 0


def _fetch_zettel_images(zet: Zettel, config: Config) -> None:
    created = images.fetch(zet)
    if not created:
        return
    # A failed add can stage the rewritten README even if Git ignores an
    # image. Register new paths without staging content, then commit just
    # this note so --all cannot pick up another note or unrelated changes.
    paths = tuple(
        ':(literal)' + path.relative_to(config.repo).as_posix()
        for path in (zet.path, *created)
    )
    folder = zet.path.parent.as_posix()
    if call_git(config, 'add', ('-N', '--', *paths)) != 0:
        raise SystemExit(f"ERROR: cannot stage changes in '{folder}'.")
    message = f'FETCH: {zet.title}'
    if call_git(config, 'commit', ('-m', message, '--only', '--', *paths)):
        raise SystemExit(f"ERROR: cannot commit changes in '{folder}'.")
    logging.info(f"fetch: updated '{folder}' with message '{message}'")
    for path in created:
        print(f'{path} was downloaded')
    print(f'{zet.id} was updated')


def _get_zettels_to_fetch(args: AppState, config: Config) -> list[Zettel]:
    if not args.all_zettels:
        return [zettel.select(args, config, skip_confirmation=True)]
    if args.id is not None or args.patterns:
        raise SystemExit(
            "ERROR: '--all' cannot be used with patterns or '--id'."
        )
    return zettel.get_all(Path(config.repo, const.ZETDIR))


def _commit_zettel(
    config: Config,
    zettel_path: Path,
    message: str,
    add_args: Iterable[str] | None = None,
) -> None:
    """Stage changes and commit them with the given message.

    By default only the zettel file is staged. `add_args` replaces the
    arguments passed to `git add`, e.g. to stage a whole zettel folder.
    """
    if add_args is None:
        add_args = (zettel_path.as_posix(),)
    if call_git(config, 'add', add_args) != 0:
        folder = zettel_path.parent.as_posix()
        raise SystemExit(f"ERROR: cannot stage changes in '{folder}'.")
    call_git(config, 'commit', ('-m', message))
    logging.info(
        f"_commit_zettel: committed '{zettel_path.absolute()}'"
        f" with message '{message}'"
    )


def list_tags(repo: Path, *, is_reversed: bool) -> int:
    """Show all tags from a given repo along with their count.

    By default they're displayed in a descending order of the count, but it can
    be reversed.

    Regardless of this option, tags with the same number of usages are always
    displayed alphabetically.
    """
    tags = _get_tags(repo, is_reversed=is_reversed)
    target = (
        reversed(tags.most_common()) if is_reversed else tags.most_common()
    )
    lines = [f'{occurrences}\t#{tag}' for tag, occurrences in target]
    if lines:
        page_output('\n'.join(lines))

    return 0


def info(config: Config) -> int:
    """Print info about ZK repo."""
    print(_get_info(config))
    return 0


def _get_info(config: Config) -> str:
    dir_ = Path(config.repo, const.ZETDIR)
    zettels = zettel.get_all(dir_)
    lines, words, bytes_ = _get_wc_output(config)
    git_size, git_size_pack = _get_git_size_stats(config)
    return f"""\
Number of notes:       {len(zettels)}
Number of lines:       {lines}
Number of words:       {words}
Number of bytes:       {bytes_}
Number of tags:        {_count_tags(config.repo)}
Number of unique tags: {len(_get_tags(config.repo))}
Size on disk:          {_bytes_to_mb(bytes_)} MiB
Git repo size:         {git_size} MiB
Git repo size-pack:    {git_size_pack} MiB\
"""


def _bytes_to_mb(bytes_: int) -> float:
    return round(bytes_ / 1024 / 1024, 2)


def _get_wc_output(config: Config) -> tuple[int, int, int]:
    """Use wc and glob to count the number of lines in md files.

    wc output shows total number of lines, words, and bytes in the last
    line, so we parse it to get out the value.
    """
    files = Path(config.repo, const.ZETDIR).glob('**/*.md')
    cmd = ('wc', *(file.as_posix() for file in files))
    wc_out = (
        subprocess.run(cmd, capture_output=True, check=False)
        .stdout.decode()
        .strip()
    )
    last_line = wc_out.split('\n')[-1].strip()
    lines, words, bytes_, _ = last_line.split()
    return int(lines), int(words), int(bytes_)


def _get_tags(repo: Path, *, is_reversed: bool = False) -> Counter[str]:
    zettels = zettel.get_all(Path(repo, const.ZETDIR))
    all_tags = itertools.chain.from_iterable(
        t for t in (z.tags for z in zettels)
    )
    # Chain from above is now sorted for the correct alphabetical displaying of
    # tag counts. This is because Counter's most_common() method
    # remembers the insertion order.
    return Counter(sorted(all_tags, reverse=is_reversed))


def _count_tags(repo: Path) -> int:
    dir_ = Path(repo, const.ZETDIR)
    return sum(len(zettel.tags) for zettel in zettel.get_all(dir_))


def _get_git_size_stats(config: Config) -> tuple[float, float]:
    """Run 'git count-objects -v' and parses the output.

    'size' and 'size-pack' values are returned.
    """
    git_stats = get_git_output(config, 'count-objects', ('-v',))
    git_stats_parsed = git_stats.decode().split('\n')
    size = ' '.join(git_stats_parsed[1].split()[1:])
    size_pack = ' '.join(git_stats_parsed[4].split()[1:])
    return _kb_to_mb(int(size)), _kb_to_mb(int(size_pack))


def _kb_to_mb(kb: int) -> float:
    return round(kb / 1024, 2)
