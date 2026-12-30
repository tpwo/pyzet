# PYTHON_ARGCOMPLETE_OK
"""Main entry point that runs the chosen command."""

from __future__ import annotations

import argcomplete

from pyzet import cli
from pyzet import config
from pyzet import ops
from pyzet import show
from pyzet import utils
from pyzet.grep import grep
from pyzet.ops import add_zettel
from pyzet.ops import clean_zet_repo
from pyzet.ops import edit_zettel
from pyzet.ops import fetch_images
from pyzet.ops import get_remote_url
from pyzet.ops import info
from pyzet.ops import init_repo
from pyzet.ops import list_tags
from pyzet.ops import list_zettels
from pyzet.ops import remove_zettel


def main(argv: list[str] | None = None) -> int:
    """Run pyzet and return its exit code.

    Arguments are taken from `sys.argv` if `argv` is None.
    """
    utils.configure_console_print_utf8()

    parser = cli.get_parser()
    argcomplete.autocomplete(parser)
    args_cli = parser.parse_args(argv)
    utils.setup_logger(utils.compute_log_level(args_cli.verbose))
    args = cli.populate_args(args_cli, parser)

    if args.command is None:
        parser.print_usage()
        return 0
    try:
        return _parse_args(args)
    except BrokenPipeError as err:
        raise SystemExit from err


def _parse_args(args: cli.AppState) -> int:
    if args.command == 'sample-config':
        print(utils.sample_config())
        return 0

    cfg = config.get(args)

    if args.command == 'query':
        return ops.query(args, cfg)
    if args.command == 'add':
        return add_zettel(cfg)
    if args.command == 'edit':
        return edit_zettel(args, cfg)
    if args.command == 'rm':
        return remove_zettel(args, cfg)
    if args.command == 'fetch-images':
        return fetch_images(args, cfg)
    if args.command == 'url':
        return show.url(args, cfg)
    if args.command == 'mdlink':
        return show.mdlink(args, cfg)
    if args.command == 'init':
        return init_repo(cfg, args.initial_branch)
    if args.command == 'list':
        return list_zettels(args, cfg.repo)
    if args.command == 'tags':
        return list_tags(cfg.repo, is_reversed=args.reverse)
    if args.command == 'grep':
        return grep(args, cfg)
    if args.command in {'status', 'push'}:
        return utils.call_git(cfg, args.command, args.options)
    if args.command == 'remote':
        return get_remote_url(args, cfg)
    if args.command == 'pull':
        # --rebase is used to maintain a linear history without merges,
        # as this seems to be a reasonable approach in ZK repo that is
        # usually personal.
        return utils.call_git(cfg, 'pull', ('--rebase',))
    if args.command == 'clean':
        return clean_zet_repo(
            cfg.repo, is_dry_run=args.dry_run, is_force=args.force
        )
    if args.command == 'info':
        return info(cfg)
    raise NotImplementedError
