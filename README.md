# yt-dlp-auto-backup

A Bash wrapper around [yt-dlp](https://github.com/yt-dlp/yt-dlp) for archiving videos, playlists and channels. Each video is saved as an MKV file with its metadata, chapters, info JSON and thumbnail embedded, and every playlist gets a record of what it contains and which videos are missing from the backup.

## Features

- Downloads every URL listed in a batch file and merges the result into MKV. Downloads in other formats are remuxed to MKV with FFmpeg.
- Embeds metadata and chapters, and attaches the info JSON (`info.json`) and thumbnail (`cover.png`) to each MKV file.
- Replaces existing attachments instead of duplicating them, so the script can be re-run on the same target directory.
- Keeps a trimmed `.info.json` next to each video: `formats`, `automatic_captions`, `subtitles` and `heatmap` are cleared and `thumbnails` is removed.
- Adds the total, downloaded and missing video counts to each playlist's info JSON, plus a list of every entry, including private videos, showing whether each one is downloaded.
- Collects the same statistics for all playlists in a single `summary.log.json`.
- Offers four directory layouts: `bare`, `video`, `playlist` and `channel`.

## Requirements

- Bash
- Python 3
- FFmpeg (`ffmpeg` and `ffprobe`)
- The yt-dlp platform-independent zipimport binary (the release asset named `yt-dlp`)

## Usage

```sh
./yt-dlp-auto-backup.sh --batch-file <file> [--yt-dlp-path <file>] [--output-type <type>] [--windows-filenames] [target_directory]
```

| Option | Description | Default |
|---|---|---|
| `--batch-file <file>` | Text file with the URLs to download. Required. | |
| `--yt-dlp-path <file>` | Path to the yt-dlp zipimport binary. | `~/Videos/yt-dlp` |
| `--output-type <type>` | Directory layout: `bare`, `video`, `playlist` or `channel`. | `playlist` |
| `--windows-filenames` | Makes filenames Windows-compatible, which is useful when saving to an NTFS or exFAT drive. | Off |
| `target_directory` | Where to save everything. Created if it does not exist. | `~/Videos/` |

### Batch file

One URL per line. Lines starting with `#`, `;` or `]` are treated as comments.

```text
# Playlists
https://www.youtube.com/playlist?list=<playlist_id>

# Single videos
https://www.youtube.com/watch?v=<video_id>
```

### Output types

| Type | Video location |
|---|---|
| `bare` | `<target>/<video title>.mkv` |
| `video` | `<target>/<video title>/<video title>.mkv` |
| `playlist` | `<target>/<playlist title>/<video title>.mkv` |
| `channel` | `<target>/<channel>/<playlist title>/<video title>.mkv` |

With `playlist` and `channel`, a video that is not part of a playlist uses its own title in place of the playlist title.

### Examples

Back up everything in *urls.txt* to `~/Videos/`, one folder per playlist:

```sh
./yt-dlp-auto-backup.sh --batch-file urls.txt
```

Back up to an external drive, grouped by channel, with Windows-compatible filenames:

```sh
./yt-dlp-auto-backup.sh --batch-file urls.txt --output-type channel --windows-filenames /mnt/backup
```

Use yt-dlp from a different location:

```sh
./yt-dlp-auto-backup.sh --batch-file urls.txt --yt-dlp-path ~/bin/yt-dlp ~/Archive
```

## Output

With the default `playlist` layout, the target directory looks like this:

```text
<target>/
    output.log
    error.log
    summary.log.json
    <playlist title>/
        <playlist title>.info.json
        <video title>.mkv
        <video title>.info.json
```

| File | Contents |
|---|---|
| `<video title>.mkv` | The video with embedded metadata and chapters, plus `info.json` and `cover.png` attachments. |
| `<video title>.info.json` | The trimmed video info JSON, also kept on disk. The thumbnail is deleted from disk once it has been attached. |
| `<playlist title>.info.json` | The playlist info JSON with `playlist_count`, `playlist_download_count`, `missing_videos_number` and `entries` added. |
| `summary.log.json` | Statistics for every playlist, keyed by playlist title. Existing playlists are updated and others are kept between runs. |
| `output.log` | yt-dlp, FFmpeg and script output, including errors. Appended on each run. |
| `error.log` | Errors only. Appended on each run. |

The logs contain ANSI colour codes, because yt-dlp runs with `--color always`. View them with `less -R output.log`.

### summary.log.json

```json
{
  "<playlist title>": {
    "playlist_count": 12,
    "playlist_download_count": 11,
    "missing_videos_number": 1,
    "playlist_url": "https://www.youtube.com/playlist?list=<playlist_id>",
    "entries": [
      {
        "index": "1",
        "id": "<video_id>",
        "title": "<video title>",
        "url": "https://www.youtube.com/watch?v=<video_id>",
        "downloaded": true
      },
      {
        "index": "2",
        "id": "<video_id>",
        "title": "[Private video]",
        "url": "https://www.youtube.com/watch?v=<video_id>",
        "downloaded": false
      }
    ]
  }
}
```

An entry is `downloaded` when the target directory contains an `.info.json` file with the entry's video ID and an `.mkv` file with the same name next to it. The script looks up to two folders deep, which covers every output type, so it works with any layout and also finds videos that were saved through another playlist. `playlist_download_count` is the number of downloaded entries, and `missing_videos_number` is the difference from `playlist_count`.
