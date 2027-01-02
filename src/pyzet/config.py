"""Logic for parsing pyzet config file."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING
from typing import NamedTuple

import yaml

from pyzet.utils import get_default_editor

if TYPE_CHECKING:
    from pyzet.cli import AppState


class Config(NamedTuple):
    """Pyzet config representation."""

    repo: Path
    editor: str
    editor_args: tuple[str, ...]
    grep_languages: tuple[str, ...] = ()
    grep_mappings: tuple[tuple[str, str], ...] = ()
    grep_accent_insensitive: bool = False


def get(args: AppState) -> Config:
    """Get config from YAML."""
    config_path = Path(args.config)
    # An empty path also ends up here, because `Path('')` is the current folder.
    if config_path.is_dir():
        raise SystemExit(
            f"ERROR: config path '{config_path.as_posix()}' is a directory.\n"
            "Use '--config' flag with a path to a file."
        )
    try:
        with config_path.open(encoding='utf-8') as file:
            yaml_cfg = yaml.safe_load(file)
    except FileNotFoundError as err:
        raise SystemExit(
            f"ERROR: config file at '{config_path.as_posix()}' "
            "not found.\nAdd it or use '--config' flag."
        ) from err
    config = _process_yaml(yaml_cfg, args.config, args.repo)
    # if we initialize repo, the folder may not exist
    if args.command == 'init':
        if args.path:
            return config._replace(repo=Path(args.path))
        return config
    if not config.repo.is_dir():
        raise SystemExit(
            'ERROR: wrong repo path. '
            "Run 'pyzet init' to create a git repo at "
            f"'{config.repo}', or use '--repo' flag."
        )
    return config


def _process_yaml(
    yaml_cfg: dict[str, object], config_file: str, repo_path: str | None = None
) -> Config:
    """Process YAML config file.

    Only 'repo' field is required. If other fields are missing,
    a default value will be used.
    """
    if repo_path:
        repo = Path(repo_path)
    else:
        try:
            repo_raw = yaml_cfg['repo']
            assert isinstance(repo_raw, str)
            repo = Path(repo_raw).expanduser()
        except KeyError as err:
            raise SystemExit(
                "ERROR: field 'repo' missing from"
                f" '{Path(config_file).as_posix()}'."
            ) from err

    if not (editor := yaml_cfg.get('editor')):
        editor = get_default_editor()
    assert isinstance(editor, str)

    editor_args = yaml_cfg.get('editor_args', [])
    assert isinstance(editor_args, Iterable)

    grep_languages_raw = yaml_cfg.get('grep_languages')
    if grep_languages_raw is None:
        grep_languages_raw = []
    assert isinstance(grep_languages_raw, list)
    grep_languages = tuple(str(lang) for lang in grep_languages_raw)

    grep_mappings_raw = yaml_cfg.get('grep_mappings')
    if grep_mappings_raw is None:
        grep_mappings_raw = {}
    if not isinstance(grep_mappings_raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str)
        for k, v in grep_mappings_raw.items()
    ):
        raise SystemExit(
            'ERROR: grep_mappings must be a mapping of strings to strings.'
        )
    grep_mappings = tuple(grep_mappings_raw.items())

    grep_accent_insensitive = yaml_cfg.get('grep_accent_insensitive', False)
    assert isinstance(grep_accent_insensitive, bool)

    return Config(
        repo=repo,
        editor=editor,
        editor_args=tuple(editor_args),
        grep_languages=grep_languages,
        grep_mappings=grep_mappings,
        grep_accent_insensitive=grep_accent_insensitive,
    )
