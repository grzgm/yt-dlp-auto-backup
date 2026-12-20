# yt-dlp-auto-backup

A wrapper around [yt-dlp](https://github.com/yt-dlp/yt-dlp) that archives videos, playlists and channels. The `yt-dlp-auto-backup.sh` script runs yt-dlp with archiving options, and Python steps in `lib/` post-process the downloads: each video becomes an MKV file with its metadata, chapters, info JSON and thumbnail embedded, and every playlist gets a record of what it contains and which videos are missing from the backup.

## Features

- Downloads every URL listed in a batch file and merges the result into MKV. Downloads in other formats are remuxed to MKV by yt-dlp.
- Embeds metadata and chapters, and attaches the info JSON (`info.json`) and thumbnail (`cover.png`) to each MKV file.
- Can be re-run on the same target directory to update the records: videos already on disk are not downloaded again, and existing attachments are replaced instead of duplicated.
- Keeps a trimmed `.info.json` next to each video: `formats`, `automatic_captions`, `subtitles` and `heatmap` are cleared and `thumbnails` is removed.
- Adds the total, downloaded and missing video counts to each playlist's info JSON, plus a list of every entry, including private videos, showing whether each one is downloaded.
- Collects the same statistics for all playlists in a single `summary.log.json`.
- Combines the counts of a channel's tabs, or of the playlists in a Playlists tab, into one record (see [Channels and other containers](#channels-and-other-containers)).
- Offers four folder layouts: `bare`, `video`, `playlist` and `channel`.

## Requirements

- Bash
- Python 3.11 or newer (the minimum for current yt-dlp releases)
- FFmpeg (`ffmpeg` and `ffprobe`)
- The yt-dlp platform-independent zipimport binary (the release asset named `yt-dlp`)

The Python steps use only the standard library, so there is nothing to install with `pip`. Keep `yt-dlp-auto-backup.sh` and the `lib/` folder together: the script finds `lib/` through its own location, so a symlink to the script (for example in `~/.local/bin/`) also works.

## Usage

```sh
./yt-dlp-auto-backup.sh --batch-file <file> [--yt-dlp-path <file>] [--output-type <type>] [--windows-filenames] [target_directory]
```

| Option | Description | Default |
|---|---|---|
| `--batch-file <file>` | Text file with the URLs to download, or `-` to read them from standard input. Required. | |
| `--yt-dlp-path <file>` | Path to the yt-dlp zipimport binary. | `~/Videos/yt-dlp` |
| `--output-type <type>` | Folder layout: `bare`, `video`, `playlist` or `channel`. See [Output types](#output-types). | `playlist` |
| `--windows-filenames` | Makes filenames Windows-compatible, which is useful when saving to an NTFS or exFAT drive. | Off |
| `-h`, `--help` | Shows the options and exits. | |
| `target_directory` | Where to save everything. Created if it does not exist. | `~/Videos/` |

The script checks that `python3`, `ffmpeg`, `ffprobe`, the yt-dlp binary and the batch file are available before it starts. It exits with yt-dlp's exit code, which is not zero when a download or a post-processing step failed.

### Batch file

One URL per line. Lines starting with `#`, `;` or `]` are treated as comments.

```text
# Playlists
https://www.youtube.com/playlist?list=<playlist_id>

# Single videos
https://www.youtube.com/watch?v=<video_id>

# Channels
https://www.youtube.com/@<channel>
```

### Output types

The output type only decides which folders the files go into. It does not change what is downloaded, and every type works with any mix of playlist, video and channel URLs in one batch file.

For example, take a batch file with three URLs:

- **Video URL**: *Video 3* by *Channel A*, not in a playlist
- **Playlist URL**: *Playlist 1* by *Channel A*, containing *Video 1* (by *Channel A*) and *Video 2* (by *Channel B*)
- **Channel URL**: *Channel C*, with *Video 4* on its Videos tab and *Short 1* on its Shorts tab

Each output type saves the videos here, relative to the target directory:

| Output type | Video URL | Playlist URL | Channel URL |
|---|---|---|---|
| `bare` | `Video 3.mkv` | `Video 1.mkv`<br>`Video 2.mkv` | `Video 4.mkv`<br>`Short 1.mkv` |
| `video` | `Video 3/Video 3.mkv` | `Video 1/Video 1.mkv`<br>`Video 2/Video 2.mkv` | `Video 4/Video 4.mkv`<br>`Short 1/Short 1.mkv` |
| `playlist` (default) | `Video 3/Video 3.mkv` | `Playlist 1/Video 1.mkv`<br>`Playlist 1/Video 2.mkv` | `Channel C - Videos/Video 4.mkv`<br>`Channel C - Shorts/Short 1.mkv` |
| `channel` | `Channel A/Video 3/Video 3.mkv` | `Channel A/Playlist 1/Video 1.mkv`<br>`Channel B/Playlist 1/Video 2.mkv` | `Channel C/Channel C - Videos/Video 4.mkv`<br>`Channel C/Channel C - Shorts/Short 1.mkv` |

- Each video's `.info.json` is saved next to it.
- A single video has no playlist, so `playlist` and `channel` name its folder after the video.
- Each channel tab is a playlist of its own, so Video 4 and Short 1 are saved in separate folders.
- `channel` uses the channel that uploaded each video, so Video 2 is saved under Channel B, although Playlist 1 belongs to Channel A.
- With `bare`, everything goes straight into the target directory, including the info JSON and thumbnail of each playlist, channel and channel tab.

[Folder layouts](#folder-layouts) lists every file each type creates.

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

Read the URLs from standard input instead of a file:

```sh
echo "https://www.youtube.com/watch?v=<video_id>" | ./yt-dlp-auto-backup.sh --batch-file -
```

## Output

| File | Contents |
|---|---|
| `<video title>.mkv` | The video with embedded metadata and chapters, plus `info.json` and `cover.png` attachments. |
| `<video title>.info.json` | The trimmed video info JSON, also kept on disk. The video thumbnail is deleted from disk once it has been attached. |
| `<playlist title>.info.json` | The info JSON of a playlist, channel or channel tab, with `playlist_count`, `playlist_download_count`, `missing_videos_number` and `entries` added. |
| `<playlist title>.jpg` | The playlist, channel or channel tab thumbnail as downloaded, usually a JPEG. It is not converted or embedded. |
| `summary.log.json` | Statistics for every playlist, keyed by playlist title. Existing playlists are updated and others are kept between runs. |
| `output.log` | yt-dlp, FFmpeg and script output, including errors. Appended on each run. |
| `error.log` | Errors only. Appended on each run. |

The logs contain ANSI colour codes, because yt-dlp runs with `--color always`. View them with `less -R output.log`.

### Folder layouts

The trees below show what each output type produces for this batch file:

```text
# Playlist 1 by Channel A, with Video 1 (Channel A) and Video 2 (Channel B)
https://www.youtube.com/playlist?list=<playlist_id>

# Video 3 by Channel A, not in a playlist
https://www.youtube.com/watch?v=<video_id>

# Channel C, with Video 4 on its Videos tab and Short 1 on its Shorts tab
https://www.youtube.com/@<channel>
```

Every playlist gets an info JSON and a thumbnail named after it. A channel URL is a playlist of the channel's tabs, so Channel C gets a pair of its own, and each tab (`Channel C - Videos`, `Channel C - Shorts`) gets one too. `summary.log.json` is the same for every output type.

#### `bare`

Everything is saved directly in the target directory.

```text
<target>/
    output.log
    error.log
    summary.log.json
    Playlist 1.info.json
    Playlist 1.jpg
    Video 1.mkv
    Video 1.info.json
    Video 2.mkv
    Video 2.info.json
    Video 3.mkv
    Video 3.info.json
    Channel C.info.json
    Channel C.jpg
    Channel C - Videos.info.json
    Channel C - Videos.jpg
    Video 4.mkv
    Video 4.info.json
    Channel C - Shorts.info.json
    Channel C - Shorts.jpg
    Short 1.mkv
    Short 1.info.json
```

#### `video`

Each video gets a folder of its own, and so do the files of each playlist.

```text
<target>/
    output.log
    error.log
    summary.log.json
    Playlist 1/
        Playlist 1.info.json
        Playlist 1.jpg
    Video 1/
        Video 1.mkv
        Video 1.info.json
    Video 2/
        Video 2.mkv
        Video 2.info.json
    Video 3/
        Video 3.mkv
        Video 3.info.json
    Channel C/
        Channel C.info.json
        Channel C.jpg
    Channel C - Videos/
        Channel C - Videos.info.json
        Channel C - Videos.jpg
    Video 4/
        Video 4.mkv
        Video 4.info.json
    Channel C - Shorts/
        Channel C - Shorts.info.json
        Channel C - Shorts.jpg
    Short 1/
        Short 1.mkv
        Short 1.info.json
```

#### `playlist` (default)

Each playlist gets a folder with its videos. Video 3 is not in a playlist, so its folder is named after the video.

```text
<target>/
    output.log
    error.log
    summary.log.json
    Playlist 1/
        Playlist 1.info.json
        Playlist 1.jpg
        Video 1.mkv
        Video 1.info.json
        Video 2.mkv
        Video 2.info.json
    Video 3/
        Video 3.mkv
        Video 3.info.json
    Channel C/
        Channel C.info.json
        Channel C.jpg
    Channel C - Videos/
        Channel C - Videos.info.json
        Channel C - Videos.jpg
        Video 4.mkv
        Video 4.info.json
    Channel C - Shorts/
        Channel C - Shorts.info.json
        Channel C - Shorts.jpg
        Short 1.mkv
        Short 1.info.json
```

#### `channel`

The `playlist` layout, grouped by channel.

```text
<target>/
    output.log
    error.log
    summary.log.json
    Channel A/
        Playlist 1/
            Playlist 1.info.json
            Playlist 1.jpg
            Video 1.mkv
            Video 1.info.json
        Video 3/
            Video 3.mkv
            Video 3.info.json
    Channel B/
        Playlist 1/
            Video 2.mkv
            Video 2.info.json
    Channel C/
        Channel C/
            Channel C.info.json
            Channel C.jpg
        Channel C - Videos/
            Channel C - Videos.info.json
            Channel C - Videos.jpg
            Video 4.mkv
            Video 4.info.json
        Channel C - Shorts/
            Channel C - Shorts.info.json
            Channel C - Shorts.jpg
            Short 1.mkv
            Short 1.info.json
```

The channel folder of a video is the video's own channel, so a playlist with videos from several channels is split: Video 2 is in `Channel B/Playlist 1/`, while the playlist's info JSON and thumbnail stay with its owner, Channel A. Video 2 still counts as downloaded in the playlist's record, because the script looks for videos across the whole target directory.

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

#### Channels and other containers

Some playlists list other playlists instead of videos. A channel URL gives a playlist that lists the channel's tabs (Videos, Shorts, Live), and a channel's Playlists tab lists playlists. Each child playlist gets its own record with its videos, as shown above. The container's record lists the child playlists with their counts, and its totals are the sums of the children's counts plus any videos the container lists directly. For a channel with 3 videos (2 downloaded) and 2 shorts (both downloaded):

```json
{
  "<channel>": {
    "playlist_count": 5,
    "playlist_download_count": 4,
    "missing_videos_number": 1,
    "playlist_url": "https://www.youtube.com/@<channel>",
    "entries": [
      {
        "index": "1",
        "id": "<channel_id>",
        "title": "<channel> - Videos",
        "url": "https://www.youtube.com/@<channel>/videos",
        "playlist_count": 3,
        "playlist_download_count": 2,
        "missing_videos_number": 1
      },
      {
        "index": "2",
        "id": "<channel_id>",
        "title": "<channel> - Shorts",
        "url": "https://www.youtube.com/@<channel>/shorts",
        "playlist_count": 2,
        "playlist_download_count": 2,
        "missing_videos_number": 0
      }
    ]
  }
}
```

The `<channel> - Videos` and `<channel> - Shorts` records list their own videos. The container's info JSON gets the same counts and entries.

- The child counts are read from the children's records in `summary.log.json`. yt-dlp finishes the child playlists before the container, so the records from the current run are used.
- A child without a record, for example one that could not be downloaded, gets `null` counts, is left out of the totals and produces a warning.
- The totals are sums, so a video that appears in two child playlists, which is common in a Playlists tab, is counted twice.

## Project structure

| File | Purpose |
|---|---|
| `yt-dlp-auto-backup.sh` | Entry point: options, checks, yt-dlp arguments and logging. |
| `lib/common.py` | Logging and JSON helpers shared by the steps. |
| `lib/scan.py` | Finds downloaded videos and playlist info JSON files in the target directory. |
| `lib/mkv.py` | Replaces the `info.json` and `cover.png` attachments of an MKV file in one FFmpeg pass. |
| `lib/process_video.py` | Runs after each video: trims the info JSON and embeds `info.json` and `cover.png`. |
| `lib/process_playlist.py` | Runs after each playlist: adds counts and entries to its info JSON and `summary.log.json`. |
| `tests/` | `unittest` suites and fixtures. |

yt-dlp runs the two steps through `--exec`, passing values such as file paths and playlist titles as shell-quoted arguments.

## Development

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```

The tests use only the Python standard library. The video step tests need `ffmpeg` and `ffprobe` and are skipped without them. Set `YT_DLP_PATH` to the yt-dlp zipimport binary to also run the two tests that use the real yt-dlp: one expands the `--exec` commands and runs them through `/bin/sh`, and the other runs the whole script offline on a local video, twice:

```sh
YT_DLP_PATH=~/Videos/yt-dlp python3 -m unittest discover -s tests -v
```
