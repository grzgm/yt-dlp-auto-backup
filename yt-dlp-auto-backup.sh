#!/usr/bin/env bash

# --batch-file <file>: Specifies a file containing a list of URLs to download.
#
# --yt-dlp-path <file>: Specifies a path to yt-dlp zipimport binary file.
#
# --output-type <type>: Sets the output directory structure.
# Valid types are:
#   - bare: Saves videos directly in the target directory with no subdirectories.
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


# TODO log:
# 1. Check if it works with --restrict-filenames
# 2. Merge the execs that are executed after playlists (remove playlist "thumbnails" with adding info.json fields)
#    and merge embeding of json and cover image. or if the json or image does not exist abort embeding
# 3. How does the script react to 403 Forbidden error? Does it retry? How many times? How to configure it? etc.
# 4. Test with unavailable playlist
#
# --no-abort-on-error 
# -R, --retries RETRIES
# --retry-sleep [TYPE:]EXPR
# --restrict-filenames
# --write-description
# ffmpeg -y"${temp_filepath}"; --> to always overwrite the output file


# Set -e: Exit immediately if a command exits with a non-zero status.
# set -e

# Default values
yt_dlp_path="$HOME/Videos/yt-dlp"
output_type="playlist"
output_template_file="%(title)s.%(ext)s"
exec_directory_args="%(playlist,title)q"
output_template="%(playlist,title)s/${output_template_file}"
target_directory="$HOME/Videos/"
windows_filenames_flag=""

# Parse options
while [[ $# -gt 0 ]]; do
    case "$1" in
        --batch-file)
            batch_file="$2"
            shift 2
            ;;
        --yt-dlp-path)
            yt_dlp_path="$2"
            shift 2
            ;;
        --output-type)
            output_type="$2"
            case "$output_type" in
                bare)
                    exec_directory_args=""
                    output_template="/${output_template_file}"
                    ;;
                video)
                    exec_directory_args="%(title)q"
                    output_template="%(title)s/${output_template_file}"
                    ;;
                playlist)
                    exec_directory_args="%(playlist,title)q"
                    output_template="%(playlist,title)s/${output_template_file}"
                    ;;
                channel)
                    exec_directory_args="%(channel)q %(playlist,title)q"
                    output_template="%(channel)s/%(playlist,title)s/${output_template_file}"
                    ;;
                *)
                    echo "Invalid output type: $output_type"
                    echo "Valid values are: bare, video, playlist, channel"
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

# Ensure target_directory ends with a "/"
if [[ "${target_directory: -1}" != "/" ]]; then
    target_directory="${target_directory}/"
fi

# if target_directory does not exist create it
mkdir -p $target_directory

python3 $yt_dlp_path \
    --color "always" \
    --parse-metadata "video::(?P<formats>)" \
    --parse-metadata "video::(?P<automatic_captions>)" \
    --parse-metadata "video::(?P<subtitles>)" \
    --parse-metadata "video::(?P<heatmap>)" \
    --write-thumbnail \
    --convert-thumbnails png \
    --write-info-json \
    --write-playlist-metafiles \
    --embed-metadata \
    --embed-chapters \
    --no-embed-info-json \
    --no-embed-thumbnail \
    --batch-file "${batch_file}" \
    --merge-output-format "mkv" \
    $windows_filenames_flag \
    --output "${target_directory}${output_template}" \
    --exec "
    python3 - %(filepath)q <<'EOF'
#
#   Remove 'thumbnails' field from video info json
#
import json
import os
import sys

# Values are passed as shell-quoted arguments, yt-dlp blocks unquoted conversions in --exec
input_file = os.path.splitext(sys.argv[1])[0] + '.info.json'
field_to_remove = 'thumbnails'

with open(input_file, 'r') as f:
    data = json.load(f)

if field_to_remove in data:
    del data[field_to_remove]

with open(input_file, 'w') as f:
    json.dump(data, f)
EOF
" \
    --exec "playlist:python3 - %(title)q ${exec_directory_args} <<'EOF'
#
#   Remove 'thumbnails' field from playlist info json
#
import json
import os
import sys

# Values are passed as shell-quoted arguments, yt-dlp blocks unquoted conversions in --exec
title = sys.argv[1]
directory_parts = sys.argv[2:]
### Code copied directly from yt-dlp yt-dlp/yt_dlp/utils.py https://github.com/yt-dlp/yt-dlp/blob/3c757d5ed2527b17881eb65c67ddbe0d1335771f/yt_dlp/utils.py#L652
import re
import itertools
import unicodedata

ACCENT_CHARS = dict(zip('ÂÃÄÀÁÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖŐØŒÙÚÛÜŰÝÞßàáâãäåæçèéêëìíîïðñòóôõöőøœùúûüűýþÿ',
                        itertools.chain('AAAAAA', ['AE'], 'CEEEEIIIIDNOOOOOOO', ['OE'], 'UUUUUY', ['TH', 'ss'],
                                        'aaaaaa', ['ae'], 'ceeeeiiiionooooooo', ['oe'], 'uuuuuy', ['th'], 'y')))

def sanitize_filename(s, restricted=False):
    if s == '':
        return ''

    def replace_insane(char):
        if restricted and char in ACCENT_CHARS:
            return ACCENT_CHARS[char]
        elif not restricted and char == '\\n':
            return '\\0 '
        elif not restricted and char in '\"*:<>?|/\\\\':
            # Replace with their full-width unicode counterparts
            return {'/': '\\u29F8', '\\\\': '\\u29f9'}.get(char, chr(ord(char) + 0xfee0))
        elif char == '?' or ord(char) < 32 or ord(char) == 127:
            return ''
        elif char == '\"':
            return '' if restricted else '\\''
        elif char == ':':
            return '\\0_\\0-' if restricted else '\\0 \\0-'
        elif char in '\\\\/|*<>':
            return '\\0_'
        if restricted and (char in '!&\\'()[]{}$;\`^,#' or char.isspace() or ord(char) > 127):
            return '\\0_'
        return char

    if restricted:
        s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'[0-9]+(?::[0-9]+)+', lambda m: m.group(0).replace(':', '_'), s)  # Handle timestamps
    result = ''.join(map(replace_insane, s))
    result = re.sub(r'(\\0.)(?:(?=\\1)..)+', r'\\1', result)  # Remove repeated substitute chars
    STRIP_RE = r'(?:\\0.|[ _-])*'
    result = re.sub(f'^\\0.{STRIP_RE}|{STRIP_RE}\\0.$', '', result)  # Remove substitute chars from start/end
    result = result.replace('\\0', '') or '_'

    return result

### end of copied code

# Sanitise each directory component separately, so a "/" inside a title stays part of that component
sanitised_path = ''.join(sanitize_filename(part) + '/' for part in directory_parts)

input_file = '${target_directory}' + sanitised_path + sanitize_filename(title) + '.info.json'
field_to_remove = 'thumbnails'

with open(input_file, 'r') as f:
    data = json.load(f)

if field_to_remove in data:
    del data[field_to_remove]

with open(input_file, 'w') as f:
    json.dump(data, f)
EOF
" \
    --exec "playlist:python3 - %(id)q %(title)q ${exec_directory_args} <<'EOF'
#
#   Attach playlist_count, playlist_download_count, missing_videos_number and entries to info json
#

import os, json, sys

# Values are passed as shell-quoted arguments, yt-dlp blocks unquoted conversions in --exec
playlist_id = sys.argv[1]
title = sys.argv[2]
directory_parts = sys.argv[3:]

### Execute yt-dlp to get information about all videos in playlist (playlist_index, url, title). Even private videos.
import subprocess

command = [
    'python3', '${yt_dlp_path}', '-i', '--no-warnings', '--flat-playlist',
    '--print', 'playlist_index', '--print', 'title', '--print', 'url', playlist_id
]

try:
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True
    )
    lines = result.stdout.strip().split('\n')
except subprocess.CalledProcessError as e:
    print('Command failed:', e.stderr)
# End of executing yt-dlp

### Code copied directly from yt-dlp yt-dlp/yt_dlp/utils.py https://github.com/yt-dlp/yt-dlp/blob/3c757d5ed2527b17881eb65c67ddbe0d1335771f/yt_dlp/utils.py#L652
import re
import itertools
import unicodedata

ACCENT_CHARS = dict(zip('ÂÃÄÀÁÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖŐØŒÙÚÛÜŰÝÞßàáâãäåæçèéêëìíîïðñòóôõöőøœùúûüűýþÿ',
                        itertools.chain('AAAAAA', ['AE'], 'CEEEEIIIIDNOOOOOOO', ['OE'], 'UUUUUY', ['TH', 'ss'],
                                        'aaaaaa', ['ae'], 'ceeeeiiiionooooooo', ['oe'], 'uuuuuy', ['th'], 'y')))

def sanitize_filename(s, restricted=False):
    if s == '':
        return ''

    def replace_insane(char):
        if restricted and char in ACCENT_CHARS:
            return ACCENT_CHARS[char]
        elif not restricted and char == '\\n':
            return '\\0 '
        elif not restricted and char in '\"*:<>?|/\\\\':
            # Replace with their full-width unicode counterparts
            return {'/': '\\u29F8', '\\\\': '\\u29f9'}.get(char, chr(ord(char) + 0xfee0))
        elif char == '?' or ord(char) < 32 or ord(char) == 127:
            return ''
        elif char == '\"':
            return '' if restricted else '\\''
        elif char == ':':
            return '\\0_\\0-' if restricted else '\\0 \\0-'
        elif char in '\\\\/|*<>':
            return '\\0_'
        if restricted and (char in '!&\\'()[]{}$;\`^,#' or char.isspace() or ord(char) > 127):
            return '\\0_'
        return char

    if restricted:
        s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'[0-9]+(?::[0-9]+)+', lambda m: m.group(0).replace(':', '_'), s)  # Handle timestamps
    result = ''.join(map(replace_insane, s))
    result = re.sub(r'(\\0.)(?:(?=\\1)..)+', r'\\1', result)  # Remove repeated substitute chars
    STRIP_RE = r'(?:\\0.|[ _-])*'
    result = re.sub(f'^\\0.{STRIP_RE}|{STRIP_RE}\\0.$', '', result)  # Remove substitute chars from start/end
    result = result.replace('\\0', '') or '_'

    return result

### end of copied code

# Sanitise each directory component separately, so a "/" inside a title stays part of that component
sanitised_path = ''.join(sanitize_filename(part) + '/' for part in directory_parts)

input_file = '${target_directory}' + sanitised_path + sanitize_filename(title) + '.info.json'
directory = '${target_directory}' + sanitised_path

with open(input_file, 'r') as f:
    json_data = json.load(f)

playlist_count = json_data['playlist_count']
del json_data['playlist_count']

playlist_download_count = 0
for filename in os.listdir(directory):
    if filename.lower().endswith('.mkv'):
        playlist_download_count += 1

entries = [{'index': lines[i], 'title': lines[i+1], 'url': lines[i+2]} for i in range(0, len(lines)-2, 3)]

new_data = {
    'playlist_count': playlist_count,
    'playlist_download_count': playlist_download_count,
    'missing_videos_number': playlist_count - playlist_download_count,
    'entries': entries,
}

merged_data = {**json_data, **new_data}

with open(input_file, 'w', encoding='utf-8') as f:
    json.dump(merged_data, f, ensure_ascii=False)

EOF
" \
    --exec "playlist:python3 - %(id)q %(title)q %(playlist_count)q %(webpage_url)q ${exec_directory_args} <<'EOF'
#
#   Attach playlist, missing_videos_number, playlist_count, playlist_download_count and entries to summary.log.json
#

import os, json, sys

# Values are passed as shell-quoted arguments, yt-dlp blocks unquoted conversions in --exec
playlist_id = sys.argv[1]
title = sys.argv[2]
playlist_count_arg = sys.argv[3]
webpage_url = sys.argv[4]
directory_parts = sys.argv[5:]

### Execute yt-dlp to get information about all videos in playlist (playlist_index, url, title). Even private videos.
import subprocess

command = [
    'python3', '${yt_dlp_path}', '-i', '--no-warnings', '--flat-playlist',
    '--print', 'playlist_index', '--print', 'title', '--print', 'url', playlist_id
]

try:
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True
    )
    lines = result.stdout.strip().split('\n')
except subprocess.CalledProcessError as e:
    print('Command failed:', e.stderr)
# End of executing yt-dlp

### Code copied directly from yt-dlp yt-dlp/yt_dlp/utils.py https://github.com/yt-dlp/yt-dlp/blob/3c757d5ed2527b17881eb65c67ddbe0d1335771f/yt_dlp/utils.py#L652
import re
import itertools
import unicodedata

ACCENT_CHARS = dict(zip('ÂÃÄÀÁÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖŐØŒÙÚÛÜŰÝÞßàáâãäåæçèéêëìíîïðñòóôõöőøœùúûüűýþÿ',
                        itertools.chain('AAAAAA', ['AE'], 'CEEEEIIIIDNOOOOOOO', ['OE'], 'UUUUUY', ['TH', 'ss'],
                                        'aaaaaa', ['ae'], 'ceeeeiiiionooooooo', ['oe'], 'uuuuuy', ['th'], 'y')))

def sanitize_filename(s, restricted=False):
    if s == '':
        return ''

    def replace_insane(char):
        if restricted and char in ACCENT_CHARS:
            return ACCENT_CHARS[char]
        elif not restricted and char == '\\n':
            return '\\0 '
        elif not restricted and char in '\"*:<>?|/\\\\':
            # Replace with their full-width unicode counterparts
            return {'/': '\\u29F8', '\\\\': '\\u29f9'}.get(char, chr(ord(char) + 0xfee0))
        elif char == '?' or ord(char) < 32 or ord(char) == 127:
            return ''
        elif char == '\"':
            return '' if restricted else '\\''
        elif char == ':':
            return '\\0_\\0-' if restricted else '\\0 \\0-'
        elif char in '\\\\/|*<>':
            return '\\0_'
        if restricted and (char in '!&\\'()[]{}$;\`^,#' or char.isspace() or ord(char) > 127):
            return '\\0_'
        return char

    if restricted:
        s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'[0-9]+(?::[0-9]+)+', lambda m: m.group(0).replace(':', '_'), s)  # Handle timestamps
    result = ''.join(map(replace_insane, s))
    result = re.sub(r'(\\0.)(?:(?=\\1)..)+', r'\\1', result)  # Remove repeated substitute chars
    STRIP_RE = r'(?:\\0.|[ _-])*'
    result = re.sub(f'^\\0.{STRIP_RE}|{STRIP_RE}\\0.$', '', result)  # Remove substitute chars from start/end
    result = result.replace('\\0', '') or '_'

    return result

### end of copied code

# Sanitise each directory component separately, so a "/" inside a title stays part of that component
sanitised_path = ''.join(sanitize_filename(part) + '/' for part in directory_parts)

input_file = '${target_directory}' + 'summary.log.json'
directory = '${target_directory}' + sanitised_path

if os.path.exists(input_file):
    with open(input_file, 'r') as f:
        try:
            json_data = json.load(f)
        except json.JSONDecodeError:
            json_data = {}
else:
    json_data = {}

# Make sure playlist_count is number
try:
    playlist_count = int(playlist_count_arg)
except (ValueError, TypeError):
    playlist_count = 0

playlist_download_count = 0
for filename in os.listdir(directory):
    if filename.lower().endswith('.mkv'):
        playlist_download_count += 1

playlist_title = title
new_data = {playlist_title: {}}

entries = [{'index': lines[i], 'title': lines[i+1], 'url': lines[i+2]} for i in range(0, len(lines)-2, 3)]

new_data[playlist_title]['playlist_count'] = playlist_count
new_data[playlist_title]['playlist_download_count'] = playlist_download_count
new_data[playlist_title]['missing_videos_number'] = playlist_count - playlist_download_count
new_data[playlist_title]['playlist_url'] = webpage_url
new_data[playlist_title]['entries'] = entries

summary_data = {**json_data, **new_data}

with open(input_file, 'w', encoding='utf-8') as f:
    json.dump(summary_data, f, ensure_ascii=False, indent=2)

EOF
" \
    --exec '
#
#   Convert to MKV if not already in MKV format
#
filepath=%(filepath)q;
extension="${filepath##*.}"

if [ "$extension" != "mkv" ]; then
    echo "File is not in MKV format (current: $extension). Converting to MKV..."
    temp_filepath="${filepath%.*}.tmp.mkv"
    
    ffmpeg \
        -v warning \
        -i "$filepath" \
        -c copy \
        -y \
        "${temp_filepath}"
    
    # Check if the ffmpeg command was successful
    if [ $? -eq 0 ]; then
        rm "${filepath}" # Remove the original file
        mv "${temp_filepath}" "${filepath%.*}.mkv" # Move temp file to final MKV name
        echo "Successfully converted to MKV format."
    else
        echo -e "\033[31mError during MKV conversion. Aborting.\033[0m"
    fi
else
    echo "File is already in MKV format. Skipping conversion."
fi
' \
    --exec '
#
#   Attach info json
#
filepath=%(filepath)q;
filepath="${filepath%.*}.mkv"
info_json_path="${filepath%.*}.info.json";
temp_filepath="${filepath%.*}.tmp.mkv"; # Create a temporary filename, ffmpeg cannot edit existing files in-place.

existing_json_stream_index="-1"
existing_json_stream_info_line=$(ffprobe -v quiet -print_format flat -show_entries stream=index:stream_tags=mimetype "${filepath}" | grep -i "tags\.mimetype=\"application/json\"" | head -n 1)

if [ -n "$existing_json_stream_info_line" ]; then
    temp_line=${existing_json_stream_info_line#streams.stream.} # Removes "streams.stream." prefix
    existing_json_stream_index=${temp_line%%%.*}                # Removes ".tags.mimetype..." suffix, %%% because of yt-dlp substitution
    echo "Found existing stream with TAG:mimetype=application/json at index: $existing_json_stream_index. It will be replaced."
else
    echo "No stream with TAG:mimetype=application/json found. A new one will be added."
fi

map_options_str=""
dn_option_str="" # Data stream disabling option, used only when adding with -map 0
output_stream_idx_for_new_attachment=0

total_input_streams=$(ffprobe -v error -show_entries stream=index -of csv=p=0 "${filepath}" | wc -l);

if [ "$existing_json_stream_index" -ne "-1" ]; then
    echo "REPLACE logic: map all streams EXCEPT the one being replaced"
    # REPLACE logic: map all streams EXCEPT the one being replaced
    current_output_stream_count=0
    for i in $(seq 0 $((total_input_streams - 1)) ); do
        if [ "$i" -ne "$existing_json_stream_index" ]; then
            map_options_str="$map_options_str -map 0:$i"
            current_output_stream_count=$((current_output_stream_count + 1))
        fi
    done
    output_stream_idx_for_new_attachment=$current_output_stream_count
else
    echo "ADD logic: map all streams from input 0"
    # ADD logic: map all streams from input 0
    map_options_str=" -map 0"
    dn_option_str=" -dn" # Disable data streams if mapping all (as per original scripts implication)
    output_stream_idx_for_new_attachment=$total_input_streams
fi

# For debugging, you can uncomment the next line:
echo "Executing: ffmpeg -v warning -i \"$filepath\" $map_options_str $dn_option_str -ignore_unknown -c copy -attach \"$info_json_path\" -metadata:s:$output_stream_idx_for_new_attachment \"mimetype=application/json\" -metadata:s:$output_stream_idx_for_new_attachment \"filename=info.json\" -y \"$temp_filepath\""

ffmpeg \
    -v warning \
    -i "$filepath" \
    $map_options_str \
    $dn_option_str \
    -ignore_unknown -c copy \
    -attach "${info_json_path}" \
    -metadata:s:$output_stream_idx_for_new_attachment "mimetype=application/json" \
    -metadata:s:$output_stream_idx_for_new_attachment "filename=info.json" \
    -y \
    "${temp_filepath}";

# Check if the ffmpeg command was successful
if [ $? -eq 0 ]; then
    mv "${temp_filepath}" "${filepath}"; # Replace the original file with the temporary file
    echo "Successfully replaced the original file.";
else
    echo -e "\033[31mError during ffmpeg processing. Temporary file not saved.\033[0m";
fi
' \
    --exec '
#
#   Attach cover image
#
filepath=%(filepath)q;
filepath="${filepath%.*}.mkv"
image_path="${filepath%.*}.png";
temp_filepath="${filepath%.*}.tmp.mkv"; # Create a temporary filename, ffmpeg cannot edit existing files in-place.

existing_image_stream_index="-1"
existing_image_stream_info_line=$(ffprobe -v quiet -print_format flat -show_entries stream=index:stream_tags=mimetype "${filepath}" | grep -i "tags\.mimetype=\"image/png\"" | head -n 1)

if [ -n "$existing_image_stream_info_line" ]; then
    temp_line=${existing_image_stream_info_line#streams.stream.} # Removes "streams.stream." prefix
    existing_image_stream_index=${temp_line%%%.*}                # Removes ".tags.mimetype..." suffix, %%% because of yt-dlp substitution
    echo "Found existing stream with TAG:mimetype=image/png at index: $existing_image_stream_index. It will be replaced."
else
    echo "No stream with TAG:mimetype=image/png found. A new one will be added."
fi

map_options_str=""
dn_option_str="" # Data stream disabling option, used only when adding with -map 0
output_stream_idx_for_new_attachment=0

total_input_streams=$(ffprobe -v error -show_entries stream=index -of csv=p=0 "${filepath}" | wc -l);

if [ "$existing_image_stream_index" -ne "-1" ]; then
    echo "REPLACE logic: map all streams EXCEPT the one being replaced"
    # REPLACE logic: map all streams EXCEPT the one being replaced
    current_output_stream_count=0
    for i in $(seq 0 $((total_input_streams - 1)) ); do
        if [ "$i" -ne "$existing_image_stream_index" ]; then
            map_options_str="$map_options_str -map 0:$i"
            current_output_stream_count=$((current_output_stream_count + 1))
        fi
    done
    output_stream_idx_for_new_attachment=$current_output_stream_count
else
    echo "ADD logic: map all streams from input 0"
    # ADD logic: map all streams from input 0
    map_options_str=" -map 0"
    dn_option_str=" -dn" # Disable data streams if mapping all (as per original scripts implication)
    output_stream_idx_for_new_attachment=$total_input_streams
fi

# For debugging, you can uncomment the next line:
echo "Executing: ffmpeg -v warning -i \"$filepath\" $map_options_str $dn_option_str -ignore_unknown -c copy -attach \"$image_path\" -metadata:s:$output_stream_idx_for_new_attachment \"mimetype=image/png\" -metadata:s:$output_stream_idx_for_new_attachment \"filename=cover.png\" -y \"$temp_filepath\""

ffmpeg \
    -v warning \
    -i "$filepath" \
    $map_options_str \
    $dn_option_str \
    -ignore_unknown -c copy \
    -attach "${image_path}" \
    -metadata:s:$output_stream_idx_for_new_attachment "mimetype=image/png" \
    -metadata:s:$output_stream_idx_for_new_attachment "filename=cover.png" \
    -y \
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
    1> >(tee -a "${target_directory}output.log") 2> >(tee -a "${target_directory}error.log" | tee -a "${target_directory}output.log" >&2)

# # removes the ffmpeg attach warnings (not fully tested) migth remove all errors
#     2> >(
#         grep -v -e "\[matroska,webm @.*\] Could not find codec parameters for stream 2 (Attachment: none): unknown codec" \
#                 -e "Consider increasing the value for the 'analyzeduration' (0) and 'probesize' (5000000) options" \
#         | tee "${target_directory}error.log"
#     ) \
#     1> >(tee "${target_directory}output.log")