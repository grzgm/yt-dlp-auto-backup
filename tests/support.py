"""Shared helpers for the test suites.

Importing this module puts lib/ at the front of sys.path, so the test files can
import the step modules directly.
"""

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LIB_DIR = ROOT / 'lib'
SCRIPT = ROOT / 'yt-dlp-auto-backup.sh'
FAKE_YT_DLP = ROOT / 'tests' / 'fake_yt_dlp.py'

if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))


def write_json(path: Path, data: Any) -> None:
    """Write a JSON fixture, creating parent folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as file:
        json.dump(data, file)


def make_video_files(directory: Path, name: str, video_id: str, mkv: bool = True) -> Path:
    """Create a video info JSON and, unless mkv is False, an empty MKV next to it."""
    info_path = directory / f'{name}.info.json'
    write_json(info_path, {'_type': 'video', 'id': video_id, 'title': name})
    if mkv:
        (directory / f'{name}.mkv').touch()
    return info_path


def make_playlist_json(directory: Path, name: str, playlist_id: str, title: str, **extra: Any) -> Path:
    """Create a playlist info JSON as yt-dlp writes it with --write-playlist-metafiles."""
    info_path = directory / f'{name}.info.json'
    write_json(info_path, {'_type': 'playlist', 'id': playlist_id, 'title': title, **extra})
    return info_path
