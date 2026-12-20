import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import LIB_DIR, chapters, format_tags, has_ffmpeg, make_png, make_video, run_lib, streams, write_json
from mkv import Attachment, MkvError, replace_attachments, stream_mimetype


@unittest.skipUnless(has_ffmpeg(), 'ffmpeg and ffprobe are required')
class VideoStepTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.video = self.dir / 'Video 1.mkv'
        self.png = self.dir / 'Video 1.png'
        self.info = self.dir / 'Video 1.info.json'
        make_video(self.video)
        make_png(self.png)
        write_json(self.info, {'_type': 'video', 'id': 'v1', 'title': 'Video 1', 'thumbnails': [{'url': 'x'}]})

    def count(self, mimetype):
        return len([s for s in streams(self.video) if stream_mimetype(s) == mimetype])

    def rewrite_like_yt_dlp(self):
        """What yt-dlp --embed-metadata does to an existing file on every re-run."""
        temp = self.dir / 'rewrite.mkv'
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(self.video), '-map', '0', '-dn', '-ignore_unknown',
                        '-c', 'copy', str(temp)], check=True)
        os.replace(temp, self.video)

    def stray_cover_tracks(self):
        """PNG video tracks that are not cover art: what the rewrite turns the cover into."""
        return [s for s in streams(self.video)
                if s.get('codec_name') == 'png' and not s.get('disposition', {}).get('attached_pic')]

    def test_attaches_info_json_and_cover_once(self):
        result = run_lib('process_video.py', str(self.video))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.count('application/json'), self.count('image/png')), (1, 1))
        self.assertFalse(self.png.exists())
        self.assertNotIn('thumbnails', json.loads(self.info.read_text()))
        self.assertIn('audio', [s['codec_type'] for s in streams(self.video)])

    def test_rerun_after_metadata_rewrite_leaves_no_stray_cover_track(self):
        run_lib('process_video.py', str(self.video))
        self.rewrite_like_yt_dlp()
        self.assertTrue(self.stray_cover_tracks())  # precondition: the cover became a PNG video track
        make_png(self.png)
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 0)
        self.assertEqual((self.count('application/json'), self.count('image/png')), (1, 1))
        self.assertEqual(self.stray_cover_tracks(), [])

    def test_rerun_without_thumbnail_keeps_the_cover_as_cover_art(self):
        run_lib('process_video.py', str(self.video))
        self.rewrite_like_yt_dlp()
        self.assertTrue(self.stray_cover_tracks())  # precondition
        # The thumbnail download failed on this re-run, so there is no PNG on disk
        result = run_lib('process_video.py', str(self.video))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('WARNING', result.stderr)
        self.assertEqual((self.count('application/json'), self.count('image/png')), (1, 1))
        self.assertEqual(self.stray_cover_tracks(), [])
        self.assertEqual([path.name for path in self.dir.iterdir() if path.suffix == '.png'], [])

    def test_duplicates_from_older_versions_are_removed(self):
        # Two info.json attachments, as an older version could leave behind
        temp = self.dir / 'duplicates.mkv'

        def meta(n):
            return [f'-metadata:s:{n}', 'mimetype=application/json', f'-metadata:s:{n}', 'filename=info.json']

        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(self.video), '-map', '0', '-c', 'copy',
                        '-attach', str(self.info), *meta(2), '-attach', str(self.info), *meta(3), str(temp)],
                       check=True)
        os.replace(temp, self.video)
        self.assertEqual(self.count('application/json'), 2)  # precondition
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 0)
        self.assertEqual(self.count('application/json'), 1)

    def test_keeps_chapters_and_title(self):
        run_lib('process_video.py', str(self.video))
        self.assertEqual(len(chapters(self.video)), 1)
        self.assertEqual(format_tags(self.video)['title'], 'Fixture')

    def test_missing_thumbnail_attaches_info_json_only(self):  # Review Focus
        self.png.unlink()
        result = run_lib('process_video.py', str(self.video))
        self.assertEqual(result.returncode, 0)
        self.assertIn('WARNING', result.stderr)
        self.assertEqual((self.count('application/json'), self.count('image/png')), (1, 0))

    def test_missing_info_json_attaches_cover_only(self):
        self.info.unlink()
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 0)
        self.assertEqual((self.count('application/json'), self.count('image/png')), (0, 1))

    def test_ffmpeg_failure_keeps_original_and_exits_1(self):
        self.video.write_bytes(b'not a video')
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 1)
        self.assertEqual(self.video.read_bytes(), b'not a video')
        self.assertEqual(list(self.dir.glob('*.tmp.mkv')), [])

    def test_does_not_touch_a_video_named_like_the_temporary_file(self):
        other = self.dir / 'Video 1.tmp.mkv'
        other.write_bytes(b'another video')
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 0)
        self.assertEqual(other.read_bytes(), b'another video')

    def test_keeps_video_file_mode(self):
        os.chmod(self.video, 0o640)
        self.assertEqual(run_lib('process_video.py', str(self.video)).returncode, 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.video).st_mode), 0o640)

    def test_ffmpeg_failure_after_probe_keeps_original_and_leaves_no_temp_file(self):
        before = self.video.read_bytes()
        missing = Attachment(str(self.dir / 'missing.json'), 'info.json', 'application/json')
        with self.assertRaises(MkvError):
            replace_attachments(str(self.video), [missing])
        self.assertEqual(self.video.read_bytes(), before)
        self.assertEqual(sorted(path.name for path in self.dir.iterdir()),
                         ['Video 1.info.json', 'Video 1.mkv', 'Video 1.png'])

    @unittest.skipUnless(os.path.exists('/proc/self/fd/0'), 'needs /proc')
    def test_ffmpeg_and_ffprobe_do_not_read_the_terminal(self):
        # ffmpeg reading the terminal stops a backup that runs as a background job
        wrappers = self.dir / 'bin'
        wrappers.mkdir()
        log = self.dir / 'stdin.log'
        for tool in ('ffmpeg', 'ffprobe'):
            wrapper = wrappers / tool
            wrapper.write_text(f'#!/bin/sh\nreadlink /proc/$$/fd/0 >> "{log}"\nexec "{shutil.which(tool)}" "$@"\n')
            wrapper.chmod(0o755)
        result = subprocess.run(['python3', str(LIB_DIR / 'process_video.py'), str(self.video)],
                                stdin=subprocess.PIPE, capture_output=True, text=True,
                                env={**os.environ, 'PATH': f'{wrappers}:{os.environ["PATH"]}'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(set(log.read_text().split()), {'/dev/null'})

    def test_non_mkv_path_exits_1(self):
        clip = self.dir / 'clip.mp4'
        clip.touch()
        self.assertEqual(run_lib('process_video.py', str(clip)).returncode, 1)


class MimetypeTests(unittest.TestCase):
    def test_stream_mimetype_is_case_insensitive(self):
        self.assertEqual(stream_mimetype({'tags': {'MIMETYPE': 'IMAGE/PNG'}}), 'image/png')
        self.assertEqual(stream_mimetype({}), '')


if __name__ == '__main__':
    unittest.main()
