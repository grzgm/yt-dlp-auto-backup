"""Shared helpers for the test suites.

Importing this module puts lib/ at the front of sys.path, so the test files can
import the step modules directly.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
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


def run_lib(script: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Run a step script from lib/ the way the entry script's --exec does."""
    return subprocess.run(['python3', str(LIB_DIR / script), *args], capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


# Media helpers (ffmpeg and ffprobe)

def has_ffmpeg() -> bool:
    return shutil.which('ffmpeg') is not None and shutil.which('ffprobe') is not None


def _ffmpeg(*args: str) -> None:
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], check=True)


def make_video(path: Path) -> None:
    """Create a 1-second MKV with video, audio, a global title and one chapter."""
    with tempfile.TemporaryDirectory() as temp:
        metadata = Path(temp) / 'metadata.txt'
        metadata.write_text(';FFMETADATA1\ntitle=Fixture\n\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1000\ntitle=Intro\n')
        _ffmpeg('-f', 'lavfi', '-i', 'testsrc=duration=1:size=64x48:rate=10',
                '-f', 'lavfi', '-i', 'sine=duration=1',
                '-i', str(metadata),
                '-map', '0', '-map', '1', '-map_metadata', '2', '-map_chapters', '2',
                '-c:v', 'mpeg4', '-c:a', 'aac', str(path))


def make_png(path: Path) -> None:
    """Create a 32x32 PNG thumbnail."""
    _ffmpeg('-f', 'lavfi', '-i', 'color=c=red:s=32x32', '-frames:v', '1', str(path))


def _probe(path: Path, *sections: str) -> dict:
    output = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', *sections, str(path)],
                            capture_output=True, text=True, check=True).stdout
    return json.loads(output)


def streams(path: Path) -> list[dict]:
    return _probe(path, '-show_streams').get('streams', [])


def chapters(path: Path) -> list[dict]:
    return _probe(path, '-show_chapters').get('chapters', [])


def format_tags(path: Path) -> dict:
    tags = _probe(path, '-show_format').get('format', {}).get('tags', {})
    return {key.lower(): value for key, value in tags.items()}


# Playlist step helpers (fake yt-dlp)

def flat_video(video_id: str, title: str) -> dict:
    """A video entry as yt-dlp --flat-playlist lists it."""
    return {'_type': 'url', 'ie_key': 'Youtube', 'id': video_id, 'title': title,
            'url': f'https://www.youtube.com/watch?v={video_id}'}


def run_playlist_step(target: Path, listings: dict, *, playlist_id: str, title: str, playlist_count: str,
                      url: str, fail: bool = False,
                      listing_exit: int = 0) -> tuple[subprocess.CompletedProcess, list[list[str]]]:
    """Run lib/process_playlist.py with the fake yt-dlp; return the result and the listing calls."""
    with tempfile.TemporaryDirectory() as temp:
        listings_file = Path(temp) / 'listings.json'
        calls_file = Path(temp) / 'calls.jsonl'
        write_json(listings_file, listings)
        env = {'FAKE_YT_DLP_LISTINGS': str(listings_file), 'FAKE_YT_DLP_CALLS': str(calls_file)}
        if fail:
            env['FAKE_YT_DLP_FAIL'] = '1'
        if listing_exit:
            env['FAKE_YT_DLP_LISTING_EXIT'] = str(listing_exit)
        result = run_lib('process_playlist.py',
                         '--target-directory', f'{target}/', '--yt-dlp-path', str(FAKE_YT_DLP),
                         '--playlist-id', playlist_id, '--title', title,
                         '--playlist-count', playlist_count, '--url', url, env=env)
        calls = []
        if calls_file.exists():
            calls = [json.loads(line) for line in calls_file.read_text(encoding='utf-8').splitlines()]
    return result, calls


def read_summary(target: Path) -> dict:
    return json.loads((target / 'summary.log.json').read_text(encoding='utf-8'))


# Entry script helpers

def stub_bin(directory: Path, tools: list[str]) -> Path:
    """Create executable stubs that exit 0, for tools the entry script only checks for."""
    directory.mkdir(parents=True, exist_ok=True)
    for tool in tools:
        stub = directory / tool
        stub.write_text('#!/bin/sh\nexit 0\n')
        stub.chmod(0o755)
    return directory


def tools_bin(directory: Path, tools: list[str]) -> Path:
    """Create a folder with symlinks to the real tools, to run with a restricted PATH."""
    directory.mkdir(parents=True, exist_ok=True)
    for tool in tools:
        (directory / tool).symlink_to(shutil.which(tool))
    return directory


def run_script(*args: str, cwd: Path | None = None, env: dict | None = None,
               script: Path = SCRIPT) -> subprocess.CompletedProcess:
    """Run the entry script directly, so its shebang is used. A hang fails the test after 60 seconds."""
    return subprocess.run([str(script), *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, **(env or {})}, timeout=60)


def exec_quote(value: str) -> str:
    """What the entry script's exec_quote produces: POSIX single quotes, then every % doubled."""
    return ("'" + value.replace("'", "'\\''") + "'").replace('%', '%%')
