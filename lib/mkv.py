"""Probe MKV streams and replace attachments in one ffmpeg pass."""

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass


@dataclass(frozen=True)
class Attachment:
    path: str
    filename: str
    mimetype: str


class MkvError(Exception):
    """ffprobe or ffmpeg failed."""


def probe_streams(path: str) -> list[dict]:
    """Return the stream list ffprobe reports for a file."""
    result = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_streams', path],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode != 0:
        raise MkvError(f'ffprobe failed for {path}: {result.stderr.strip()}')
    try:
        return json.loads(result.stdout).get('streams', [])
    except ValueError as exc:
        raise MkvError(f'ffprobe returned invalid JSON for {path}: {exc}') from exc


def stream_mimetype(stream: dict) -> str:
    """Return a stream's mimetype tag in lower case, matching the tag name in any case.

    After yt-dlp rewrites a file on a re-run, the cover is a PNG video track tagged
    MIMETYPE=image/png, so both the tag name and the value are compared case-insensitively.
    """
    for key, value in stream.get('tags', {}).items():
        if key.lower() == 'mimetype':
            return str(value).lower()
    return ''


def _temp_path_next_to(video_path: str, suffix: str) -> str:
    """Create a unique empty file next to the video and return its path."""
    directory, name = os.path.split(os.path.abspath(video_path))
    file_descriptor, path = tempfile.mkstemp(dir=directory, prefix=os.path.splitext(name)[0] + '.', suffix=suffix)
    os.close(file_descriptor)
    return path


def extract_stray_cover(video_path: str) -> str | None:
    """Save a cover that a re-run turned into a PNG video track to a temporary PNG next to the video.

    Returns the PNG path, or None if the file has no such track. The caller deletes the PNG.
    """
    for index, stream in enumerate(probe_streams(video_path)):
        if (stream.get('codec_type') == 'video' and stream_mimetype(stream) == 'image/png'
                and not stream.get('disposition', {}).get('attached_pic')):
            break
    else:
        return None
    png_path = _temp_path_next_to(video_path, '.cover.png')
    result = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', video_path, '-map', f'0:{index}', '-c', 'copy',
                             '-frames:v', '1', '-update', '1', png_path],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode != 0:
        os.remove(png_path)
        raise MkvError(f'Extracting the embedded cover from {video_path} failed: {result.stderr.strip()}')
    return png_path


def replace_attachments(video_path: str, attachments: list[Attachment]) -> None:
    """Rewrite the MKV once: drop data streams and old copies of these attachments, add the new ones.

    Every stream, of any type, whose mimetype matches one of the new attachments is removed,
    so duplicates and stray cover tracks left by earlier runs are cleaned up too. The original
    file is replaced only if ffmpeg succeeds.
    """
    if not attachments:
        return
    replaced_types = {attachment.mimetype.lower() for attachment in attachments}
    kept = [index for index, stream in enumerate(probe_streams(video_path))
            if stream.get('codec_type') != 'data' and stream_mimetype(stream) not in replaced_types]

    # A unique temporary file next to the video, so another file (such as a video titled
    # "<title>.tmp") is never overwritten; it takes the video's mode before ffmpeg fills it
    temp_path = _temp_path_next_to(video_path, '.tmp.mkv')
    shutil.copymode(video_path, temp_path)
    command = ['ffmpeg', '-v', 'error', '-y', '-i', video_path]
    for index in kept:
        command += ['-map', f'0:{index}']
    command += ['-c', 'copy', '-ignore_unknown']
    for position, attachment in enumerate(attachments):
        output_index = len(kept) + position
        command += ['-attach', attachment.path,
                    f'-metadata:s:{output_index}', f'mimetype={attachment.mimetype}',
                    f'-metadata:s:{output_index}', f'filename={attachment.filename}']
    command.append(temp_path)

    # stdin from /dev/null: ffmpeg reading the terminal would stop a backup running as a background job
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode != 0:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise MkvError(f'ffmpeg failed for {video_path}: {result.stderr.strip()}')
    os.replace(temp_path, video_path)
