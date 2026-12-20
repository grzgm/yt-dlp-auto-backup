import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from support import flat_video, make_playlist_json, make_video_files, read_summary, run_playlist_step, write_json

URL = 'https://www.youtube.com/playlist?list=PL1'


class PlaylistStepTests(unittest.TestCase):
    def setUp(self):
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)
        folder = self.target / 'Example Playlist'
        self.playlist_json = make_playlist_json(folder, 'Example Playlist', 'PL1', 'Example Playlist',
                                                playlist_count=3, thumbnails=[{'url': 'x'}])
        make_video_files(folder, 'Video 1', 'v1')
        make_video_files(folder, 'Video 2', 'v2')
        make_video_files(folder, 'Video 3', 'v3', mkv=False)
        make_video_files(folder, 'Extra', 'x1')  # downloaded, but not in the playlist
        self.listings = {URL: {'_type': 'playlist', 'id': 'PL1', 'title': 'Example Playlist', 'entries': [
            flat_video('v1', 'Video 1'), flat_video('v2', 'Video 2'), flat_video('v3', 'Video 3')]}}

    def step(self, **overrides):
        options = {'playlist_id': 'PL1', 'title': 'Example Playlist', 'playlist_count': '3', 'url': URL}
        options.update(overrides)
        return run_playlist_step(self.target, self.listings, **options)

    def test_summary_record(self):
        result, _ = self.step()
        self.assertEqual(result.returncode, 0, result.stderr)
        record = read_summary(self.target)['Example Playlist']
        self.assertEqual(list(record), ['playlist_count', 'playlist_download_count', 'missing_videos_number',
                                        'playlist_url', 'entries'])
        self.assertEqual(record, {
            'playlist_count': 3, 'playlist_download_count': 2, 'missing_videos_number': 1, 'playlist_url': URL,
            'entries': [
                {'index': '1', 'id': 'v1', 'title': 'Video 1', 'url': 'https://www.youtube.com/watch?v=v1',
                 'downloaded': True},
                {'index': '2', 'id': 'v2', 'title': 'Video 2', 'url': 'https://www.youtube.com/watch?v=v2',
                 'downloaded': True},
                {'index': '3', 'id': 'v3', 'title': 'Video 3', 'url': 'https://www.youtube.com/watch?v=v3',
                 'downloaded': False},
            ]})

    def test_playlist_info_json_updated(self):
        self.step()
        data = json.loads(self.playlist_json.read_text())
        self.assertNotIn('thumbnails', data)
        self.assertEqual(list(data)[-4:], ['playlist_count', 'playlist_download_count', 'missing_videos_number',
                                           'entries'])
        self.assertEqual((data['id'], data['playlist_download_count'], len(data['entries'])), ('PL1', 2, 3))

    def test_listing_call(self):
        _, calls = self.step()
        self.assertEqual(calls[0][-5:], ['--flat-playlist', '--dump-single-json', '--no-warnings',
                                         '--ignore-errors', URL])
        self.assertNotIn('--ignore-config', calls[0])

    def test_url_na_falls_back_to_playlist_id(self):
        self.listings['PL1'] = self.listings[URL]
        _, calls = self.step(url='NA')
        self.assertEqual(calls[0][-1], 'PL1')

    def test_other_summary_records_are_kept(self):
        write_json(self.target / 'summary.log.json',
                   {'Other': {'playlist_count': 1}, 'Example Playlist': {'old': True}})
        self.step()
        summary = read_summary(self.target)
        self.assertEqual(list(summary), ['Other', 'Example Playlist'])
        self.assertEqual(summary['Other'], {'playlist_count': 1})
        self.assertNotIn('old', summary['Example Playlist'])

    def test_listing_failure_still_writes_counts_and_exits_1(self):
        result, _ = self.step(fail=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR', result.stderr)
        record = read_summary(self.target)['Example Playlist']
        self.assertEqual((record['entries'], record['playlist_download_count'], record['missing_videos_number']),
                         ([], 0, 3))

    def test_listing_with_errors_keeps_its_entries_and_exits_1(self):
        # yt-dlp exits non-zero but still prints the listing when some entries fail
        result, _ = self.step(listing_exit=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR', result.stderr)
        record = read_summary(self.target)['Example Playlist']
        self.assertEqual((len(record['entries']), record['playlist_download_count']), (3, 2))

    def test_missing_playlist_info_json_warns(self):
        self.playlist_json.unlink()
        result, _ = self.step()
        self.assertEqual(result.returncode, 0)
        self.assertIn('WARNING', result.stderr)
        self.assertIn('Example Playlist', read_summary(self.target))

    def test_summary_is_indented(self):
        self.step()
        self.assertTrue((self.target / 'summary.log.json').read_text().startswith('{\n  "Example Playlist"'))

    def test_special_title_stored_verbatim(self):  # Review Focus
        title = 'It\'s 100% "done" $HOME \u017c'
        path = make_playlist_json(self.target / 'Special', 'Special', 'PL1', title)
        result, _ = self.step(title=title)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(title, read_summary(self.target))
        self.assertIn('entries', json.loads(path.read_text()))

    def test_title_that_looks_like_an_option(self):
        title = '-Intro-'
        path = make_playlist_json(self.target / 'Intro', 'Intro', 'PL1', title)
        result, _ = self.step(title=title)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(title, read_summary(self.target))
        self.assertIn('entries', json.loads(path.read_text()))

    def test_playlist_count_na_uses_number_of_entries(self):  # Review Focus
        self.step(playlist_count='NA')
        record = read_summary(self.target)['Example Playlist']
        self.assertEqual((record['playlist_count'], record['missing_videos_number']), (3, 1))

    @unittest.skipIf(os.geteuid() == 0, 'root can read files without read permission')
    def test_unreadable_summary_is_not_replaced(self):
        summary = self.target / 'summary.log.json'
        write_json(summary, {'Other': {'playlist_count': 1}})
        before = summary.read_bytes()
        summary.chmod(0)
        self.addCleanup(summary.chmod, 0o644)
        result, _ = self.step()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR', result.stderr)
        summary.chmod(0o644)
        self.assertEqual(summary.read_bytes(), before)
        self.assertIn('entries', json.loads(self.playlist_json.read_text()))

    def test_invalid_summary_starts_empty_with_warning(self):  # Review Focus
        (self.target / 'summary.log.json').write_text('not json')
        result, _ = self.step()
        self.assertEqual(result.returncode, 0)
        self.assertIn('WARNING', result.stderr)
        self.assertEqual(list(read_summary(self.target)), ['Example Playlist'])


if __name__ == '__main__':
    unittest.main()
