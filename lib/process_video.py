"""Per-video step, run by yt-dlp's --exec after each video.

Usage: python3 process_video.py <video.mkv>

Removes the "thumbnails" field from the video's info JSON, then embeds the info JSON
as info.json and the thumbnail as cover.png in one ffmpeg pass, replacing any copies
left by earlier runs. The thumbnail file is deleted after a successful attachment.
"""

import os
import sys

from common import JsonFileError, error, info, read_json, run_step, warning, write_json
from mkv import Attachment, MkvError, replace_attachments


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
    if os.path.isfile(thumbnail_path):
        attachments.append(Attachment(thumbnail_path, 'cover.png', 'image/png'))
    else:
        warning(f'No thumbnail found, cover.png not attached: {thumbnail_path}')

    if not attachments:
        return succeeded

    try:
        replace_attachments(video_path, attachments)
    except MkvError as exc:
        error(str(exc))
        return False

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
