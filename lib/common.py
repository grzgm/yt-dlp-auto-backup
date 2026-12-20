"""Logging and JSON helpers shared by the post-processing steps."""

import json
import os
import stat
import sys
import tempfile
from collections.abc import Callable
from typing import Any, NoReturn

PREFIX = '[auto-backup]'

_YELLOW = '\033[33m'
_RED = '\033[31m'
_RESET = '\033[0m'


def info(message: str) -> None:
    """Print a progress message to stdout."""
    print(f'{PREFIX} {message}', flush=True)


def warning(message: str) -> None:
    """Print a warning to stderr in yellow."""
    print(f'{_YELLOW}{PREFIX} WARNING: {message}{_RESET}', file=sys.stderr, flush=True)


def error(message: str) -> None:
    """Print an error to stderr in red."""
    print(f'{_RED}{PREFIX} ERROR: {message}{_RESET}', file=sys.stderr, flush=True)


class JsonFileError(Exception):
    """A JSON file could not be read or parsed."""


class JsonUnreadableError(JsonFileError):
    """A JSON file exists but could not be read (permissions, I/O error)."""


def read_json(path: str) -> Any:
    """Return the parsed contents of a JSON file.

    Raises JsonUnreadableError if the file cannot be read and JsonFileError if it is not valid JSON.
    """
    try:
        with open(path, encoding='utf-8') as file:
            text = file.read()
    except OSError as exc:
        raise JsonUnreadableError(f'Cannot read JSON file {path}: {exc}') from exc
    try:
        return json.loads(text)
    except ValueError as exc:
        raise JsonFileError(f'Invalid JSON in {path}: {exc}') from exc


def write_json(path: str, data: Any, indent: int | None = None) -> None:
    """Write JSON atomically: a temporary file in the same folder replaces the target."""
    directory = os.path.dirname(os.path.abspath(path))
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory,
                                     suffix='.tmp', delete=False) as file:
        temp_path = file.name
        try:
            json.dump(data, file, ensure_ascii=False, indent=indent)
        except BaseException:
            file.close()
            os.unlink(temp_path)
            raise
    try:
        # NamedTemporaryFile creates the file owner-only (0600); keep the target's mode instead
        os.chmod(temp_path, _file_mode(path))
        os.replace(temp_path, path)
    except BaseException:
        os.unlink(temp_path)
        raise


def _file_mode(path: str) -> int:
    """The mode of an existing file, or the default mode for a new file under the current umask."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        umask = os.umask(0)
        os.umask(umask)
        return 0o666 & ~umask


def run_step(step: Callable[[], bool]) -> NoReturn:
    """Run a step and exit with 0 on success or 1 on failure or an unexpected exception."""
    try:
        succeeded = step()
    except Exception as exc:  # A step must never crash without a clear message
        error(f'Unexpected error: {exc!r}')
        sys.exit(1)
    sys.exit(0 if succeeded else 1)
