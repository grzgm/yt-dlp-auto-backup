#!/usr/bin/env bash

# Back up the videos, playlists and channels listed in a batch file with yt-dlp.
#
# Every video is saved as MKV with its metadata, chapters, info JSON and cover image
# embedded. Each playlist's info JSON and summary.log.json record which videos are
# downloaded and which are missing. Run with --help for the options.
#
# The post-processing steps live in lib/ next to this script:
#   lib/process_video.py     runs after each video: embeds info.json and cover.png
#   lib/process_playlist.py  runs after each playlist: counts, entries, summary.log.json


# TODO log:
# 1. Check if it works with --restrict-filenames
# 2. How does the script react to 403 Forbidden error? Does it retry? How many times? How to configure it? etc.
# 3. Test with unavailable playlist
#
# --no-abort-on-error
# -R, --retries RETRIES
# --retry-sleep [TYPE:]EXPR
# --restrict-filenames
# --write-description


script_name="${0##*/}"
# Resolve symlinks, so lib/ is found wherever the script is run from
script_dir="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
lib_dir="${script_dir}/lib"

# Default values
default_yt_dlp_path="$HOME/Videos/yt-dlp"
default_target_directory="$HOME/Videos/"
default_output_type="playlist"

yt_dlp_path="$default_yt_dlp_path"
target_directory="$default_target_directory"
output_type="$default_output_type"
batch_file=""
windows_filenames=false
target_given=false

usage() {
    cat <<EOF
Usage: ${script_name} --batch-file <file> [options] [target_directory]

Back up the videos, playlists and channels listed in a batch file with yt-dlp.

Options:
  --batch-file <file>     File with one URL per line, or - to read stdin (required)
  --yt-dlp-path <file>    yt-dlp zipimport binary (default: ${default_yt_dlp_path})
  --output-type <type>    Folder layout (default: ${default_output_type}):
                            bare      every video directly in the target directory
                            video     one folder per video
                            playlist  one folder per playlist
                            channel   one folder per channel, then one per playlist
  --windows-filenames     Make file names compatible with Windows
  -h, --help              Show this help and exit

  target_directory        Where to save the backup (default: ${default_target_directory})

Example:
  ${script_name} --batch-file ./urls.txt --output-type channel /mnt/backup/
EOF
}

die() {
    printf 'Error: %s\n' "$1" >&2
    printf "Run '%s --help' for usage.\n" "$script_name" >&2
    exit 1
}

# Quote a value for an --exec command: yt-dlp runs it with /bin/sh after expanding its
# output template, so the value needs POSIX single quotes and every % doubled.
# printf %q is not used because it can produce $'...', which /bin/sh may not understand.
# The quote characters are held in variables, because bash 4.2 and older (for example
# macOS /bin/bash 3.2) handle quotes inside ${var//pattern/string} differently.
exec_quote() {
    local single_quote="'" escaped_quote="'\\''"
    local quoted="'${1//$single_quote/$escaped_quote}'"
    printf '%s' "${quoted//%/%%}"
}

# Parse options
while [[ $# -gt 0 ]]; do
    case "$1" in
        --batch-file|--yt-dlp-path|--output-type)
            [[ $# -ge 2 ]] || die "Option $1 needs a value."
            case "$1" in
                --batch-file) batch_file="$2" ;;
                --yt-dlp-path) yt_dlp_path="$2" ;;
                --output-type) output_type="$2" ;;
            esac
            shift 2
            ;;
        --windows-filenames)
            windows_filenames=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        -*)
            die "Unknown option: $1"
            ;;
        *)
            [[ "$target_given" == false ]] || die "Only one target directory can be given, got another: $1"
            target_directory="$1"
            target_given=true
            shift
            ;;
    esac
done

# Check values and dependencies
[[ -n "$batch_file" ]] || die "Option --batch-file is required."

case "$output_type" in
    bare)     output_template="%(title)s.%(ext)s" ;;
    video)    output_template="%(title)s/%(title)s.%(ext)s" ;;
    playlist) output_template="%(playlist,title)s/%(title)s.%(ext)s" ;;
    channel)  output_template="%(channel)s/%(playlist,title)s/%(title)s.%(ext)s" ;;
    *)        die "Invalid output type: ${output_type}. Valid values are: bare, video, playlist, channel" ;;
esac

for tool in python3 ffmpeg ffprobe; do
    command -v "$tool" > /dev/null || die "${tool} not found on PATH."
done
[[ -f "$yt_dlp_path" ]] || die "yt-dlp not found: ${yt_dlp_path}"
# "-" reads the URLs from stdin; a pipe such as <(...) is readable but not a regular file
if [[ "$batch_file" != "-" ]]; then
    [[ -r "$batch_file" && ! -d "$batch_file" ]] || die "Batch file not found or not readable: ${batch_file}"
fi

# Ensure the target directory ends with a "/" and exists
[[ "$target_directory" == */ ]] || target_directory="${target_directory}/"
mkdir -p -- "$target_directory" || die "Cannot create the target directory: ${target_directory}"

# Post-processing steps, run by yt-dlp through /bin/sh. Per-item values use yt-dlp's
# %(...)q conversion, which shell-quotes them.
video_step="python3 $(exec_quote "${lib_dir}/process_video.py") %(filepath)q"
playlist_step="playlist:python3 $(exec_quote "${lib_dir}/process_playlist.py")"
playlist_step+=" --target-directory $(exec_quote "$target_directory")"
playlist_step+=" --yt-dlp-path $(exec_quote "$yt_dlp_path")"
playlist_step+=" --playlist-id %(id)q --title %(title)q --playlist-count %(playlist_count)q --url %(webpage_url)q"

yt_dlp_args=(
    # Keep colours in the logs
    --color always
    # Leave large fields out of the info JSON
    --parse-metadata "video::(?P<formats>)"
    --parse-metadata "video::(?P<automatic_captions>)"
    --parse-metadata "video::(?P<subtitles>)"
    --parse-metadata "video::(?P<heatmap>)"
    # Thumbnail as PNG, embedded later as cover.png by the video step
    --write-thumbnail --convert-thumbnails png
    # Info JSON for every video and playlist
    --write-info-json --write-playlist-metafiles
    # Metadata and chapters are embedded by yt-dlp; info JSON and thumbnail by the video step
    --embed-metadata --embed-chapters --no-embed-info-json --no-embed-thumbnail
    # Always end up with MKV (already-MKV files are left alone)
    --merge-output-format mkv --remux-video mkv
    --batch-file "$batch_file"
)
if [[ "$windows_filenames" == true ]]; then
    yt_dlp_args+=(--windows-filenames)
fi
yt_dlp_args+=(
    --output "${target_directory}${output_template}"
    --exec "$video_step"
    --exec "$playlist_step"
)

# stdout goes to output.log, stderr to error.log and output.log
python3 "$yt_dlp_path" "${yt_dlp_args[@]}" \
    1> >(tee -a "${target_directory}output.log") \
    2> >(tee -a "${target_directory}error.log" | tee -a "${target_directory}output.log" >&2)
exit $?
