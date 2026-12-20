import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import (FAKE_YT_DLP, LIB_DIR, SCRIPT, exec_quote, flat_video, has_ffmpeg, make_playlist_json,
                     read_summary, run_script, streams, stub_bin, tools_bin, write_json)
from mkv import stream_mimetype


def value(argv, option):
    return argv[argv.index(option) + 1]


def execs(argv):
    return [argv[i + 1] for i, arg in enumerate(argv) if arg == '--exec']


class EntryScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = stub_bin(self.tmp / 'bin', ['ffmpeg', 'ffprobe'])
        self.batch = self.tmp / 'urls.txt'
        self.batch.write_text('https://www.youtube.com/playlist?list=PL1\n')
        self.argv_file = self.tmp / 'argv.json'
        # A target directory name that needs quoting inside --exec: space, quote and percent sign
        self.target = self.tmp / "it's 100% done"
        self.env = {'PATH': f'{self.bin}:{os.environ["PATH"]}', 'FAKE_YT_DLP_ARGV': str(self.argv_file)}

    def run_ok(self, *extra, **kwargs):
        result = run_script('--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', str(self.batch), *extra,
                            str(self.target), env=self.env, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(self.argv_file.read_text())

    def test_help(self):
        for flag in ('-h', '--help'):
            result = run_script(flag)
            self.assertEqual(result.returncode, 0)
            self.assertIn('Usage:', result.stdout)
            self.assertIn('--batch-file', result.stdout)

    def test_invalid_output_type(self):
        result = run_script('--batch-file', str(self.batch), '--output-type', 'nope', env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn('bare, video, playlist, channel', result.stderr)

    def test_bad_arguments_exit_1_with_help_hint(self):
        for args in (['--batch-file'], ['--nope'], ['--batch-file', str(self.batch), 'one', 'two']):
            result = run_script(*args, env=self.env)
            self.assertEqual(result.returncode, 1, args)
            self.assertIn('--help', result.stderr, args)

    def test_missing_files_exit_1_naming_the_path(self):
        missing_batch, missing_yt_dlp = str(self.batch) + '.missing', str(self.tmp / 'missing-yt-dlp')
        for args, path in ((['--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', missing_batch], missing_batch),
                           (['--yt-dlp-path', missing_yt_dlp, '--batch-file', str(self.batch)], missing_yt_dlp)):
            result = run_script(*args, env=self.env)
            self.assertEqual(result.returncode, 1)
            self.assertIn(path, result.stderr)

    def test_batch_file_from_stdin(self):
        result = run_script('--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', '-', str(self.target), env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(value(json.loads(self.argv_file.read_text()), '--batch-file'), '-')

    def test_batch_file_from_process_substitution(self):
        # <(...) gives a /dev/fd path that is a pipe, not a regular file
        result = subprocess.run(['bash', '-c', '"$0" --yt-dlp-path "$1" --batch-file <(echo url) "$2"',
                                 str(SCRIPT), str(FAKE_YT_DLP), str(self.target)],
                                capture_output=True, text=True, env={**os.environ, **self.env}, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(value(json.loads(self.argv_file.read_text()), '--batch-file').startswith('/dev/fd/'))

    def test_batch_file_that_is_a_directory_exits_1(self):
        result = run_script('--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', str(self.tmp), env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(self.tmp), result.stderr)

    def test_missing_ffmpeg_exits_1(self):
        path = tools_bin(self.tmp / 'tools', ['env', 'bash', 'python3', 'dirname', 'readlink', 'mkdir', 'tee'])
        result = run_script('--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', str(self.batch), str(self.target),
                            env={'PATH': str(path)})
        self.assertEqual(result.returncode, 1)
        self.assertIn('ffmpeg', result.stderr)

    def test_yt_dlp_options(self):
        argv = self.run_ok()
        for flag in ('--write-thumbnail', '--write-info-json', '--write-playlist-metafiles', '--embed-metadata',
                     '--embed-chapters', '--no-embed-info-json', '--no-embed-thumbnail'):
            self.assertIn(flag, argv)
        self.assertEqual([value(argv, option) for option in ('--color', '--convert-thumbnails',
                                                             '--merge-output-format', '--remux-video')],
                         ['always', 'png', 'mkv', 'mkv'])
        self.assertEqual(value(argv, '--batch-file'), str(self.batch))
        self.assertEqual([argv[i + 1] for i, arg in enumerate(argv) if arg == '--parse-metadata'],
                         ['video::(?P<formats>)', 'video::(?P<automatic_captions>)', 'video::(?P<subtitles>)',
                          'video::(?P<heatmap>)'])
        self.assertNotIn('--windows-filenames', argv)
        self.assertIn('--windows-filenames', self.run_ok('--windows-filenames'))

    def test_output_template_per_type(self):
        for output_type, template in ((None, '%(playlist,title)s/%(title)s.%(ext)s'),
                                      ('bare', '%(title)s.%(ext)s'),
                                      ('video', '%(title)s/%(title)s.%(ext)s'),
                                      ('playlist', '%(playlist,title)s/%(title)s.%(ext)s'),
                                      ('channel', '%(channel)s/%(playlist,title)s/%(title)s.%(ext)s')):
            with self.subTest(output_type):
                argv = self.run_ok(*(['--output-type', output_type] if output_type else []))
                self.assertEqual(value(argv, '--output'), f'{self.target}/{template}')

    def test_exec_commands_quote_paths(self):
        self.assertEqual(execs(self.run_ok()), [
            f"python3 {exec_quote(str(LIB_DIR / 'process_video.py'))} %(filepath)q",
            f"playlist:python3 {exec_quote(str(LIB_DIR / 'process_playlist.py'))} "
            f"--target-directory {exec_quote(f'{self.target}/')} "
            f"--yt-dlp-path {exec_quote(str(FAKE_YT_DLP))} --playlist-id %(id)q --title %(title)q "
            f"--playlist-count %(playlist_count)q --url %(webpage_url)q",
        ])

    def test_exec_quote_works_in_old_bash_compat_mode(self):
        # Bash 4.2 and older (for example macOS /bin/bash 3.2) treat quotes in ${var//pattern/string} differently
        function = re.search(r'^exec_quote\(\) \{.*?^\}', SCRIPT.read_text(), re.MULTILINE | re.DOTALL).group(0)
        for compat in ('42', ''):
            with self.subTest(BASH_COMPAT=compat or 'default'):
                result = subprocess.run(['bash', '-c', f'{function}\nexec_quote "$1"', 'bash', "it's 100%"],
                                        capture_output=True, text=True, env={**os.environ, 'BASH_COMPAT': compat})
                self.assertEqual(result.stdout, exec_quote("it's 100%"))

    def test_lib_found_through_symlink_from_other_folder(self):
        link = self.tmp / 'backup.sh'
        link.symlink_to(SCRIPT)
        self.assertIn(exec_quote(str(LIB_DIR / 'process_video.py')),
                      execs(self.run_ok(script=link, cwd=self.tmp))[0])

    def test_exit_code_and_log(self):
        result = run_script('--yt-dlp-path', str(FAKE_YT_DLP), '--batch-file', str(self.batch), str(self.target),
                            env={**self.env, 'FAKE_YT_DLP_EXIT': '3'})
        self.assertEqual(result.returncode, 3)
        self.assertIn('fake yt-dlp ran', (self.target / 'output.log').read_text())

    @unittest.skipUnless(os.environ.get('YT_DLP_PATH'), 'set YT_DLP_PATH to a yt-dlp zipimport binary')
    def test_exec_commands_through_real_yt_dlp_and_sh(self):
        sys.path.insert(0, os.environ['YT_DLP_PATH'])
        from yt_dlp import YoutubeDL
        from yt_dlp.postprocessor.exec import ExecPP
        ydl = YoutubeDL({'quiet': True})

        def expand(command, info):
            return ExecPP(ydl, command).parse_cmd(command, info)

        video_cmd, playlist_cmd = execs(self.run_ok())
        video_path = f'{self.target}/Video $1 "x".mkv'
        self.assertEqual(shlex.split(expand(video_cmd, {'filepath': video_path})),
                         ['python3', str(LIB_DIR / 'process_video.py'), video_path])
        # Run the expanded playlist command through /bin/sh, as yt-dlp does, against a fixture folder
        title, url = 'It\'s 100% "done" $HOME', 'https://www.youtube.com/playlist?list=PL1'
        playlist_json = make_playlist_json(self.target / 'P', 'P', 'PL1', title)
        listings = self.tmp / 'listings.json'
        write_json(listings, {url: {'entries': [flat_video('v1', 'Video 1')]}})
        command = expand(playlist_cmd.removeprefix('playlist:'),
                         {'id': 'PL1', 'title': title, 'playlist_count': 1, 'webpage_url': url})
        result = subprocess.run(command, shell=True, capture_output=True, text=True,
                                env={**os.environ, 'FAKE_YT_DLP_LISTINGS': str(listings)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_summary(self.target)[title]['playlist_url'], url)
        self.assertEqual(json.loads(playlist_json.read_text())['playlist_count'], 1)


@unittest.skipUnless(os.environ.get('YT_DLP_PATH') and has_ffmpeg(),
                     'set YT_DLP_PATH to a yt-dlp zipimport binary; needs ffmpeg and ffprobe')
class EndToEndTests(unittest.TestCase):
    """The real script with the real yt-dlp and ffmpeg, offline, backing up a local MP4 twice."""

    def test_backup_of_a_local_video_twice(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        # A temporary yt-dlp config that allows file:// URLs and blocks network access
        config = tmp / 'config' / 'yt-dlp' / 'config'
        config.parent.mkdir(parents=True)
        config.write_text('--enable-file-urls\n--proxy http://127.0.0.1:9\n')
        clip = tmp / 'clip.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=duration=1:size=64x48:rate=10',
                        '-f', 'lavfi', '-i', 'sine=duration=1', '-c:v', 'mpeg4', '-c:a', 'aac', str(clip)],
                       check=True)
        batch = tmp / 'urls.txt'
        batch.write_text(clip.as_uri() + '\n')
        target = tmp / 'backup'
        video = target / 'clip' / 'clip.mkv'
        for run in (1, 2):
            with self.subTest(run=run):
                result = run_script('--yt-dlp-path', os.environ['YT_DLP_PATH'], '--batch-file', str(batch),
                                    str(target), env={'XDG_CONFIG_HOME': str(tmp / 'config')})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(video.exists())  # remuxed from MP4 by --remux-video mkv
                self.assertFalse((target / 'clip' / 'clip.mp4').exists())
                mimetypes = [stream_mimetype(stream) for stream in streams(video)]
                self.assertEqual(mimetypes.count('application/json'), 1)
        self.assertIn('Not remuxing', result.stdout + result.stderr)  # the second run left the MKV alone


if __name__ == '__main__':
    unittest.main()
