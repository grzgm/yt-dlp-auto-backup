"""Per-video step, run by yt-dlp's --exec after each video.

Usage: python3 process_video.py <video.mkv>

Removes the "thumbnails" field from the video's info JSON, then embeds the info JSON
as info.json and the thumbnail as cover.png in one ffmpeg pass, replacing any copies
left by earlier runs. The thumbnail file is deleted after a successful attachment.
"""

import os
import sys

# Find the modules next to this script even when PYTHONSAFEPATH keeps its folder off sys.path
_LIB_DIR = os.path.dirname(os.path.abspath(__file__))
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)

from common import JsonFileError, error, info, read_json, run_step, warning, write_json
from mkv import Attachment, MkvError, extract_stray_cover, replace_attachments


def process_video(video_path: str) -> bool:
    base, extension = os.path.splitext(video_path)
    if extension.lower() != '.mkv':
        error(f'Expected an .mkv file, got: {video_path}')
        return False

    succeeded = True
    attachments = []

    info_path = base + '.info.json'
    if os.path.isfile(info_path):
        try:
            data = read_json(info_path)
            if isinstance(data, dict) and 'thumbnails' in data:
                del data['thumbnails']
                write_json(info_path, data)
            attachments.append(Attachment(info_path, 'info.json', 'application/json'))
        except JsonFileError as exc:
            error(f'{exc}; info.json not attached')
            succeeded = False
    else:
        warning(f'No info JSON found, info.json not attached: {info_path}')

    thumbnail_path = base + '.png'
    embedded_cover = None
    if os.path.isfile(thumbnail_path):
        attachments.append(Attachment(thumbnail_path, 'cover.png', 'image/png'))
    else:
        # On a re-run yt-dlp's metadata rewrite turns the cover into a PNG video track;
        # without a new thumbnail, put that cover back as cover art instead of dropping it
        try:
            embedded_cover = extract_stray_cover(video_path)
        except MkvError as exc:
            warning(str(exc))
        if embedded_cover:
            attachments.append(Attachment(embedded_cover, 'cover.png', 'image/png'))
            warning(f'No thumbnail found, kept the cover already in the file: {thumbnail_path}')
        else:
            warning(f'No thumbnail found, cover.png not attached: {thumbnail_path}')

    try:
        if not attachments:
            return succeeded
        try:
            replace_attachments(video_path, attachments)
        except MkvError as exc:
            error(str(exc))
            return False
    finally:
        if embedded_cover and os.path.exists(embedded_cover):
            os.remove(embedded_cover)

    if os.path.isfile(thumbnail_path):
        os.remove(thumbnail_path)
    names = ' and '.join(attachment.filename for attachment in attachments)
    info(f'Attached {names}: {video_path}')
    return succeeded


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        error('Usage: process_video.py <video.mkv>')
        sys.exit(1)
    run_step(lambda: process_video(args[0]))


if __name__ == '__main__':
    main()
