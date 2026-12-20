import shutil
import tempfile
import unittest
from pathlib import Path

from support import make_playlist_json, make_video_files
from scan import ScanResult, scan_target


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target)

    def test_finds_videos_in_every_layout(self):
        make_video_files(self.target, 'A', 'a')                        # bare
        make_video_files(self.target / 'B', 'B', 'b')                  # video
        make_video_files(self.target / 'Playlist', 'C', 'c')           # playlist
        make_video_files(self.target / 'Chan' / 'Playlist', 'D', 'd')  # channel
        self.assertEqual(scan_target(str(self.target)).video_ids, {'a', 'b', 'c', 'd'})

    def test_ignores_info_json_without_mkv(self):
        make_video_files(self.target / 'P', 'A', 'a', mkv=False)
        self.assertEqual(scan_target(str(self.target)).video_ids, set())

    def test_does_not_descend_more_than_two_levels(self):
        make_video_files(self.target / 'x' / 'y' / 'z', 'E', 'e')
        self.assertEqual(scan_target(str(self.target)).video_ids, set())

    def test_finds_playlist_info_json_by_id_and_title(self):
        path = make_playlist_json(self.target / 'P', 'P', 'PL1', 'Example Playlist')
        self.assertEqual(scan_target(str(self.target)).playlist_files,
                         {('PL1', 'Example Playlist'): [str(path)]})

    def test_tabs_sharing_an_id_are_kept_apart(self):
        make_playlist_json(self.target / 'Ch' / 'V', 'V', 'UC1', 'Ch - Videos')
        make_playlist_json(self.target / 'Ch' / 'S', 'S', 'UC1', 'Ch - Shorts')
        self.assertEqual(set(scan_target(str(self.target)).playlist_files),
                         {('UC1', 'Ch - Videos'), ('UC1', 'Ch - Shorts')})

    def test_skips_invalid_json(self):
        (self.target / 'bad.info.json').write_text('not json')
        (self.target / 'bad.mkv').touch()
        self.assertEqual(scan_target(str(self.target)), ScanResult(set(), {}))

    def test_playlist_json_is_never_a_video(self):
        make_playlist_json(self.target / 'P', 'P', 'PL1', 'P')
        (self.target / 'P' / 'P.mkv').touch()
        self.assertEqual(scan_target(str(self.target)).video_ids, set())


if __name__ == '__main__':
    unittest.main()
