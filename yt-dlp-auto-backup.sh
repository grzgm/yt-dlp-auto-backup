#!/bin/sh
#
# --batch-file <file>: Specifies a file containing a list of URLs to download.
#
# --output-type <type>: Sets the output directory structure.
# Valid types are:
#   - video: Saves videos directly under the target directory using the video title.
#   - playlist (default): Saves videos within a subdirectory named after the playlist title.
#   - channel: Saves videos within a subdirectory named after the channel, and then a playlist subdirectory.
#
# --windows-filenames: Sanitizes filenames to be compatible with Windows filesystems.
#
# <target_directory>: If no other option matches, the first remaining argument is treated as the target download directory.
#
# Example:
# ./yt-dlp-auto-backup.sh --batch-file "./urls.txt" --output-type channel /mnt/

# Set -e: Exit immediately if a command exits with a non-zero status.
# set -e

# --no-abort-on-error 
# -R, --retries RETRIES
# --retry-sleep [TYPE:]EXPR
# --restrict-filenames
# --write-description
# ffmpeg -y"${temp_filepath}"; --> to always overwrite the output file

# Default values
output_type="playlist"
output_template="%(playlist,title)s/%(title)s.%(ext)s"
target_directory="$HOME/Videos"
windows_filenames_flag=""

# Parse options
while [[ $# -gt 0 ]]; do
    case "$1" in
        --batch-file)
            batch_file="$2"
            shift 2
            ;;
        --output-type)
            output_type="$2"
            case "$output_type" in
                video)
                    output_template="%(title)s/%(title)s.%(ext)s"
                    ;;
                playlist)
                    output_template="%(playlist,title)s/%(title)s.%(ext)s"
                    ;;
                channel)
                    output_template="%(channel)s/%(playlist,title)s/%(title)s.%(ext)s"
                    ;;
                *)
                    echo "Invalid output type: $output_type"
                    echo "Valid values are: video, playlist, channel"
                    exit 1
                    ;;
            esac
            shift 2
            ;;
        --windows-filenames)
            windows_filenames_flag="--windows-filenames"
            shift
            ;;
        -*)
            echo "Unknown option: $1"
            exit 1
            ;;
        *)
            target_directory="$1"
            shift
            ;;
    esac
done

# Check required values
if [[ -z "$batch_file" ]]; then
    echo "Error: --batch-file option is required."
    exit 1
fi

python3 ./yt-dlp \
    --parse-metadata "video::(?P<formats>)" \
    --parse-metadata "video::(?P<automatic_captions>)" \
    --parse-metadata "video::(?P<subtitles>)" \
    --parse-metadata "video::(?P<heatmap>)" \
    --write-info-json \
    --write-playlist-metafiles \
    --embed-metadata \
    --embed-info-json \
    --embed-chapters \
    --embed-thumbnail \
    --convert-thumbnails png \
    --batch-file "${batch_file}" \
    --merge-output-format "mkv" \
    $windows_filenames_flag \
    --output "${target_directory}${output_template}"\
    --exec '
filepath=%(filepath)q;
image_path="${filepath%.*}.png";
temp_filepath="${filepath%.*}.tmp.%(ext)s"; # Create a temporary filename, ffmpeg cannot edit existing files in-place.

stream_count=$(ffprobe -v error -show_entries stream=index -of csv=p=0 "${filepath}" | wc -l);

ffmpeg \
    -v warning \
    -i "${filepath}"  \
    -map 0 -dn -ignore_unknown -c copy \
    -attach "${image_path}"  \
    -metadata:s:"${stream_count}" mimetype=image/png \
    -metadata:s:"${stream_count}" filename=cover.png \
    "${temp_filepath}";

# Check if the ffmpeg command was successful
if [ $? -eq 0 ]; then
    mv "${temp_filepath}" "${filepath}"; # Replace the original file with the temporary file
    rm "${image_path}"; # Delete the original image file
    echo "Successfully replaced the original file.";
else
    echo -e "\033[31mError during ffmpeg processing. Temporary file not saved.\033[0m";
fi
' \
    --exec '
file_path=%(filepath)q
playlist=%(playlist_id)q

if [ "$playlist" != "NA" ]; then
  directory_path=$(dirname "$file_path")
  python3 ./yt-dlp --flat-playlist --print-to-file url "directory_path/playlist-urls.txt" https://youtube.com/playlist?list=%(playlist_id)q
  # python3 ./yt-dlp -i --no-warnings --flat-playlist --print url --print title  https://www.youtube.com/playlist?list=
fi
' \
    2> >(tee "${target_directory}/error.log") 1> >(tee "${target_directory}/output.log")