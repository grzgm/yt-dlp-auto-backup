import json
import shutil
import tempfile
import unittest
from pathlib import Path

from support import flat_video, make_playlist_json, make_video_files, read_summary, run_playlist_step, write_json
from process_playlist import COUNT_KEYS

CHANNEL_URL = 'https://www.youtube.com/@Ch'


def child(count, downloaded):
    """A child playlist's record in summary.log.json."""
    return {'playlist_count': count, 'playlist_download_count': downloaded,
            'missing_videos_number': count - downloaded, 'playlist_url': 'u', 'entries': []}


def tab(title, path):
    """A channel tab as yt-dlp lists it inside the wrapper for a bare channel URL."""
    return {'_type': 'playlist', 'id': 'UC1', 'title': title, 'webpage_url': f'{CHANNEL_URL}/{path}', 'entries': []}


class ContainerPlaylistTests(unittest.TestCase):
    def setUp(self):
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)
        self.wrapper_json = make_playlist_json(self.target / 'Ch' / 'Ch', 'Ch', 'UC1', 'Ch', playlist_count=2)
        self.videos_json = make_playlist_json(self.target / 'Ch' / 'Ch - Videos', 'Ch - Videos', 'UC1',
                                              'Ch - Videos', playlist_count=3)
        write_json(self.target / 'summary.log.json', {'Ch - Videos': child(3, 2), 'Ch - Shorts': child(2, 2)})
        self.listings = {CHANNEL_URL: {'_type': 'playlist', 'id': 'UC1', 'title': 'Ch', 'entries': [
            tab('Ch - Videos', 'videos'), tab('Ch - Shorts', 'shorts')]}}

    def step(self, **overrides):
        options = {'playlist_id': 'UC1', 'title': 'Ch', 'playlist_count': '2', 'url': CHANNEL_URL}
        options.update(overrides)
        return run_playlist_step(self.target, self.listings, **options)

    def test_channel_wrapper_combines_child_counts(self):
        result, _ = self.step()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_summary(self.target)['Ch'], {
            'playlist_count': 5, 'playlist_download_count': 4, 'missing_videos_number': 1,
            'playlist_url': CHANNEL_URL,
            'entries': [
                {'index': '1', 'id': 'UC1', 'title': 'Ch - Videos', 'url': f'{CHANNEL_URL}/videos',
                 'playlist_count': 3, 'playlist_download_count': 2, 'missing_videos_number': 1},
                {'index': '2', 'id': 'UC1', 'title': 'Ch - Shorts', 'url': f'{CHANNEL_URL}/shorts',
                 'playlist_count': 2, 'playlist_download_count': 2, 'missing_videos_number': 0},
            ]})

    def test_wrapper_updates_only_its_own_info_json(self):
        before = self.videos_json.read_bytes()
        self.step()
        self.assertEqual(self.videos_json.read_bytes(), before)
        self.assertEqual(json.loads(self.wrapper_json.read_text())['playlist_count'], 5)

    def test_playlists_tab_detected_by_ie_key(self):
        def link(playlist_id, title):
            return {'_type': 'url', 'ie_key': 'YoutubeTab', 'id': playlist_id, 'title': title,
                    'url': f'https://www.youtube.com/playlist?list={playlist_id}'}

        tab_url = f'{CHANNEL_URL}/playlists'
        self.listings[tab_url] = {'_type': 'playlist', 'id': 'UC1', 'title': 'Ch - Playlists',
                                  'entries': [link('PLa', 'Cooking'), link('PLb', 'Travel')]}
        write_json(self.target / 'summary.log.json', {'Cooking': child(3, 2), 'Travel': child(2, 2)})
        self.step(title='Ch - Playlists', url=tab_url)
        record = read_summary(self.target)['Ch - Playlists']
        self.assertEqual([record[k] for k in COUNT_KEYS], [5, 4, 1])

    def test_child_without_record_gets_null_counts(self):
        write_json(self.target / 'summary.log.json', {'Ch - Videos': child(3, 2)})
        result, _ = self.step()
        self.assertEqual(result.returncode, 0)
        self.assertIn('WARNING', result.stderr)
        record = read_summary(self.target)['Ch']
        self.assertEqual([record['entries'][1][k] for k in COUNT_KEYS], [None, None, None])
        self.assertEqual([record[k] for k in COUNT_KEYS], [3, 2, 1])

    def test_malformed_child_record_counts_as_missing(self):
        malformed = {'not a record': 'oops',
                     'counts as text': {'playlist_count': '2', 'playlist_download_count': '2',
                                        'missing_videos_number': '0'}}
        for name, shorts_record in malformed.items():
            with self.subTest(name):
                write_json(self.target / 'summary.log.json',
                           {'Ch - Videos': child(3, 2), 'Ch - Shorts': shorts_record})
                result, _ = self.step()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('WARNING', result.stderr)
                record = read_summary(self.target)['Ch']
                self.assertEqual([record['entries'][1][k] for k in COUNT_KEYS], [None, None, None])
                self.assertEqual([record[k] for k in COUNT_KEYS], [3, 2, 1])

    def test_container_with_videos_and_playlists(self):  # Review Focus
        make_video_files(self.target / 'Ch' / 'Ch', 'Loose video', 'v9')
        self.listings[CHANNEL_URL]['entries'] = [tab('Ch - Videos', 'videos'), flat_video('v9', 'Loose video')]
        self.step()
        record = read_summary(self.target)['Ch']
        self.assertEqual([record[k] for k in COUNT_KEYS], [4, 3, 1])
        self.assertEqual(record['entries'][1], {'index': '2', 'id': 'v9', 'title': 'Loose video',
                                                'url': 'https://www.youtube.com/watch?v=v9', 'downloaded': True})

    def test_tabs_sharing_channel_id_keep_their_own_entries(self):
        shorts_json = make_playlist_json(self.target / 'Ch' / 'Ch - Shorts', 'Ch - Shorts', 'UC1', 'Ch - Shorts',
                                         playlist_count=2)
        self.listings[f'{CHANNEL_URL}/videos'] = {'entries': [flat_video('v1', 'Video 1')]}
        self.listings[f'{CHANNEL_URL}/shorts'] = {'entries': [flat_video('s1', 'Short 1')]}
        self.step(title='Ch - Videos', playlist_count='1', url=f'{CHANNEL_URL}/videos')
        self.step(title='Ch - Shorts', playlist_count='1', url=f'{CHANNEL_URL}/shorts')
        self.assertEqual([e['id'] for e in json.loads(self.videos_json.read_text())['entries']], ['v1'])
        self.assertEqual([e['id'] for e in json.loads(shorts_json.read_text())['entries']], ['s1'])


if __name__ == '__main__':
    unittest.main()
