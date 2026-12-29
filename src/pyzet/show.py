"""Logic for printing links to a zettel."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pyzet.constants as const
from pyzet import zettel
from pyzet.config import Config
from pyzet.utils import get_git_remote_url
from pyzet.zettel import get_md_link

if TYPE_CHECKING:
    from pyzet.cli import AppState
    from pyzet.config import Config


def url(args: AppState, config: Config) -> int:
    """Print URL to a zettel on its git hosting website.

    The last zettel is used if neither ID nor patterns are given.
    """
    if args.id is not None:
        zet = zettel.get_from_id(args.id, config.repo)
    elif args.patterns:
        zet = zettel.select_from_grep(args, config, skip_confirmation=True)
    else:
        zet = zettel.get_last(config.repo)

    remote = _remote_dot_git(get_git_remote_url(config, args.name))
    print(_get_zettel_url(remote, args.branch, zet.id))

    return 0


def mdlink(args: AppState, config: Config) -> int:
    """Print a relative Markdown link to a zettel.

    The last zettel is used if neither ID nor patterns are given.
    """
    if args.id is not None:
        zet = zettel.get_from_id(args.id, config.repo)
    elif args.patterns:
        zet = zettel.select_from_grep(args, config, skip_confirmation=True)
    else:
        zet = zettel.get_last(config.repo)

    print(get_md_link(zet))

    return 0


def _remote_dot_git(remote: str) -> str:
    """Remove '.git' suffix from remote URL."""
    return remote.rstrip('/').removesuffix('.git')


def _get_zettel_url(repo_url: str, branch: str, id_: str) -> str:
    """Return zettel URL for the most popular Git online hostings."""
    if 'github.com' in repo_url:
        return f'{repo_url}/tree/{branch}/{const.ZETDIR}/{id_}'
    if 'gitlab.com' in repo_url:
        return f'{repo_url}/-/tree/{branch}/{const.ZETDIR}/{id_}'
    if 'bitbucket.org' in repo_url:
        return f'{repo_url}/src/{branch}/{const.ZETDIR}/{id_}'
    raise SystemExit(
        f"ERROR: cannot get zettel URL for remote '{repo_url}'.\n"
        'Only GitHub, GitLab and Bitbucket are supported.'
    )
