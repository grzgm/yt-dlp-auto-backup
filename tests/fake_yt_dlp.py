"""Stand-in for the yt-dlp binary, run as `python3 fake_yt_dlp.py ...`.

Listing mode (arguments contain --flat-playlist):
    FAKE_YT_DLP_CALLS     file that gets each call's arguments appended as one JSON line
    FAKE_YT_DLP_FAIL      if set, print an error and exit 1
    FAKE_YT_DLP_LISTINGS  JSON file mapping the last argument (URL or ID) to the listing to print
    FAKE_YT_DLP_LISTING_EXIT  exit code after printing the listing (default 0), for partial failures

Main-run mode (anything else):
    FAKE_YT_DLP_ARGV      file that gets the arguments as a JSON list
    FAKE_YT_DLP_EXIT      exit code (default 0)
"""

import json
import os
import sys


def main() -> int:
    argv = sys.argv[1:]
    if '--flat-playlist' in argv:
        calls_file = os.environ.get('FAKE_YT_DLP_CALLS')
        if calls_file:
            with open(calls_file, 'a', encoding='utf-8') as file:
                file.write(json.dumps(argv) + '\n')
        if os.environ.get('FAKE_YT_DLP_FAIL'):
            print('ERROR: listing failed', file=sys.stderr)
            return 1
        with open(os.environ['FAKE_YT_DLP_LISTINGS'], encoding='utf-8') as file:
            listings = json.load(file)
        if argv[-1] not in listings:
            print(f'ERROR: no listing for {argv[-1]}', file=sys.stderr)
            return 1
        print(json.dumps(listings[argv[-1]]))
        listing_exit = int(os.environ.get('FAKE_YT_DLP_LISTING_EXIT', '0'))
        if listing_exit:
            print('ERROR: some entries failed', file=sys.stderr)
        return listing_exit

    argv_file = os.environ.get('FAKE_YT_DLP_ARGV')
    if argv_file:
        with open(argv_file, 'w', encoding='utf-8') as file:
            json.dump(argv, file)
    print('fake yt-dlp ran')
    return int(os.environ.get('FAKE_YT_DLP_EXIT', '0'))


if __name__ == '__main__':
    sys.exit(main())
