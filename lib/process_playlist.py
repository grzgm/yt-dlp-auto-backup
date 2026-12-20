"""Per-playlist step, run by yt-dlp's --exec "playlist:..." after each playlist.

Usage: python3 process_playlist.py --target-directory D --yt-dlp-path P --playlist-id I
                                   --title T --playlist-count C --url U

Lists the playlist once, scans the target directory once, then writes the counts and
entries into the playlist info JSON and into summary.log.json.
"""

import json
import os
import subprocess
import sys

from common import JsonFileError, error, info, read_json, run_step, warning, write_json
from scan import scan_target

COUNT_KEYS = ('playlist_count', 'playlist_download_count', 'missing_videos_number')
SUMMARY_FILE = 'summary.log.json'
OPTIONS = ('--target-directory', '--yt-dlp-path', '--playlist-id', '--title', '--playlist-count', '--url')


def list_playlist(yt_dlp_path: str, url: str) -> tuple[list[dict], bool]:
    """Return the playlist's flat entries and whether the listing succeeded.

    The user's yt-dlp configuration is not ignored, so cookies for private playlists apply.
    """
    result = subprocess.run(['python3', yt_dlp_path, '--flat-playlist', '--dump-single-json',
                             '--no-warnings', '--ignore-errors', url], capture_output=True, text=True)
    try:
        listing = json.loads(result.stdout)
    except ValueError:
        listing = None
    if not isinstance(listing, dict):
        error(f'Listing playlist {url} failed: {result.stderr.strip() or "no JSON output"}')
        return [], False
    entries = [entry for entry in listing.get('entries') or [] if isinstance(entry, dict)]
    if result.returncode != 0:
        error(f'Listing playlist {url} reported errors: {result.stderr.strip()}')
        return entries, False
    return entries, True


def load_summary(target_directory: str) -> dict:
    path = os.path.join(target_directory, SUMMARY_FILE)
    if not os.path.exists(path):
        return {}
    try:
        summary = read_json(path)
    except JsonFileError as exc:
        warning(f'{exc}; starting a new summary')
        return {}
    if not isinstance(summary, dict):
        warning(f'{path} does not contain a JSON object; starting a new summary')
        return {}
    return summary


def _video_entry(index: int, entry: dict, downloaded_ids: set[str]) -> dict:
    return {
        'index': str(index),
        'id': entry.get('id'),
        'title': entry.get('title'),
        'url': entry.get('url') or entry.get('webpage_url'),
        'downloaded': entry.get('id') in downloaded_ids,
    }


def build_record(listing: list[dict], downloaded_ids: set[str], summary: dict, playlist_count_arg: str,
                 title: str) -> dict:
    """Return the counts and entries for one playlist."""
    entries = [_video_entry(index, entry, downloaded_ids) for index, entry in enumerate(listing, start=1)]
    try:
        playlist_count = int(playlist_count_arg)
    except ValueError:
        playlist_count = len(entries)
    download_count = sum(1 for entry in entries if entry['downloaded'])
    return {
        'playlist_count': playlist_count,
        'playlist_download_count': download_count,
        'missing_videos_number': playlist_count - download_count,
        'entries': entries,
    }


def update_playlist_info_json(path: str, record: dict) -> None:
    """Remove "thumbnails" and put the counts and entries at the end of the playlist info JSON."""
    data = read_json(path)
    if not isinstance(data, dict):
        raise JsonFileError(f'{path} does not contain a JSON object')
    for key in ('thumbnails', 'entries', *COUNT_KEYS):
        data.pop(key, None)
    for key in COUNT_KEYS:
        data[key] = record[key]
    data['entries'] = record['entries']
    write_json(path, data)


def process_playlist(target_directory: str, yt_dlp_path: str, playlist_id: str, title: str,
                     playlist_count: str, url: str) -> bool:
    succeeded = True
    listing_url = url if url not in ('', 'NA') else playlist_id
    listing, listed = list_playlist(yt_dlp_path, listing_url)
    if not listed:
        succeeded = False

    scan = scan_target(target_directory)
    summary = load_summary(target_directory)
    record = build_record(listing, scan.video_ids, summary, playlist_count, title)

    paths = scan.playlist_files.get((playlist_id, title), [])
    if not paths:
        warning(f'No playlist info JSON found for "{title}" ({playlist_id})')
    for path in paths:
        try:
            update_playlist_info_json(path, record)
        except (JsonFileError, OSError) as exc:
            error(f'Updating playlist info JSON failed: {exc}')
            succeeded = False

    summary[title] = {**{key: record[key] for key in COUNT_KEYS}, 'playlist_url': url, 'entries': record['entries']}
    write_json(os.path.join(target_directory, SUMMARY_FILE), summary, indent=2)
    info(f'Playlist "{title}": {record["playlist_download_count"]} of {record["playlist_count"]} downloaded')
    return succeeded


def parse_arguments(argv: list[str]) -> dict[str, str] | None:
    """Parse "--name value" pairs by hand: a value may start with "-" (titles can)."""
    values = {}
    if len(argv) % 2 != 0:
        return None
    for name, value in zip(argv[::2], argv[1::2]):
        if name not in OPTIONS or name in values:
            return None
        values[name] = value
    return values if len(values) == len(OPTIONS) else None


def main(argv: list[str] | None = None) -> None:
    values = parse_arguments(sys.argv[1:] if argv is None else argv)
    if values is None:
        error('Usage: process_playlist.py ' + ' '.join(f'{option} <value>' for option in OPTIONS))
        sys.exit(1)
    run_step(lambda: process_playlist(values['--target-directory'], values['--yt-dlp-path'],
                                      values['--playlist-id'], values['--title'],
                                      values['--playlist-count'], values['--url']))


if __name__ == '__main__':
    main()
