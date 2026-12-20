"""Scan the target directory for downloaded videos and playlist info JSON files."""

import os
from dataclasses import dataclass

from common import JsonFileError, read_json

# The deepest layout is <channel>/<playlist>/, two folders below the target directory
MAX_DEPTH = 2

_INFO_SUFFIX = '.info.json'


@dataclass
class ScanResult:
    video_ids: set[str]
    # Keyed by (id, title): channel tabs share the channel ID but have different titles
    playlist_files: dict[tuple[str, str], list[str]]


def scan_target(target_directory: str, max_depth: int = MAX_DEPTH) -> ScanResult:
    """Return the IDs of downloaded videos and the playlist info JSON paths."""
    result = ScanResult(set(), {})
    for root, dirs, files in os.walk(target_directory):
        relative = os.path.relpath(root, target_directory)
        depth = 0 if relative == '.' else relative.count(os.sep) + 1
        if depth >= max_depth:
            dirs[:] = []
        names = set(files)
        for name in files:
            if not name.endswith(_INFO_SUFFIX):
                continue
            path = os.path.join(root, name)
            try:
                data = read_json(path)
            except JsonFileError:
                continue
            if not isinstance(data, dict):
                continue
            if data.get('_type') == 'playlist':
                key = (str(data.get('id')), str(data.get('title')))
                result.playlist_files.setdefault(key, []).append(path)
            elif name[:-len(_INFO_SUFFIX)] + '.mkv' in names and data.get('id'):
                result.video_ids.add(str(data['id']))
    return result
