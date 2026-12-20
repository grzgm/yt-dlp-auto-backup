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

# Find the modules next to this script even when PYTHONSAFEPATH keeps its folder off sys.path
_LIB_DIR = os.path.dirname(os.path.abspath(__file__))
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)

from common import JsonFileError, JsonUnreadableError, error, info, read_json, run_step, warning, write_json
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


def load_summary(target_directory: str) -> dict | None:
    """Return summary.log.json, {} if it is missing or invalid, or None if it cannot be read.

    An unreadable file is never replaced: it may hold the records of every other playlist.
    """
    path = os.path.join(target_directory, SUMMARY_FILE)
    if not os.path.exists(path):
        return {}
    try:
        summary = read_json(path)
    except JsonUnreadableError as exc:
        error(f'{exc}; {SUMMARY_FILE} left unchanged')
        return None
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


def is_playlist_entry(entry: dict) -> bool:
    """True for entries that are playlists: channel tabs (_type playlist) and playlist links (YoutubeTab)."""
    return entry.get('_type') == 'playlist' or entry.get('ie_key') == 'YoutubeTab'


def _child_counts(child_record: object) -> dict | None:
    """The three counts from a child playlist's summary record, or None if it has none."""
    if not isinstance(child_record, dict):
        return None
    counts = {key: child_record.get(key) for key in COUNT_KEYS}
    if not all(isinstance(value, int) for value in counts.values()):
        return None
    return counts


def _playlist_entry(index: int, entry: dict, summary: dict, title: str) -> dict:
    counts = _child_counts(summary.get(entry.get('title')))
    if counts is None:
        warning(f'No record for child playlist "{entry.get("title")}" of "{title}"; left out of the totals')
        counts = dict.fromkeys(COUNT_KEYS)
    return {
        'index': str(index),
        'id': entry.get('id'),
        'title': entry.get('title'),
        'url': entry.get('url') or entry.get('webpage_url'),
        **counts,
    }


def build_record(listing: list[dict], downloaded_ids: set[str], summary: dict, playlist_count_arg: str,
                 title: str) -> dict:
    """Return the counts and entries for one playlist.

    A container (a playlist that lists playlists, such as a channel wrapper or a Playlists tab)
    gets totals summed from its children's records in summary.log.json plus its own videos.
    yt-dlp runs playlist steps from the innermost playlist outwards, so the children's records
    from this run are already written.
    """
    if not any(is_playlist_entry(entry) for entry in listing):
        entries = [_video_entry(index, entry, downloaded_ids) for index, entry in enumerate(listing, start=1)]
        try:
            playlist_count = int(playlist_count_arg)
        except ValueError:
            playlist_count = len(entries)
        download_count = sum(1 for entry in entries if entry['downloaded'])
    else:
        entries = [_playlist_entry(index, entry, summary, title) if is_playlist_entry(entry)
                   else _video_entry(index, entry, downloaded_ids)
                   for index, entry in enumerate(listing, start=1)]
        videos = [entry for entry in entries if 'downloaded' in entry]
        children = [entry for entry in entries if 'downloaded' not in entry and entry['playlist_count'] is not None]
        playlist_count = len(videos) + sum(entry['playlist_count'] for entry in children)
        download_count = (sum(1 for entry in videos if entry['downloaded'])
                          + sum(entry['playlist_download_count'] for entry in children))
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
    if summary is None:
        succeeded = False
    record = build_record(listing, scan.video_ids, summary or {}, playlist_count, title)

    paths = scan.playlist_files.get((playlist_id, title), [])
    if not paths:
        warning(f'No playlist info JSON found for "{title}" ({playlist_id})')
    for path in paths:
        try:
            update_playlist_info_json(path, record)
        except (JsonFileError, OSError) as exc:
            error(f'Updating playlist info JSON failed: {exc}')
            succeeded = False

    if summary is not None:
        summary[title] = {**{key: record[key] for key in COUNT_KEYS}, 'playlist_url': url,
                          'entries': record['entries']}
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
