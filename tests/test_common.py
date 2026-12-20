import contextlib
import io
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from support import run_lib
from common import JsonFileError, error, read_json, run_step, warning, write_json


class JsonFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = Path(self.dir) / 'data.json'

    def test_write_json_keeps_non_ascii_and_round_trips(self):
        write_json(str(self.path), {'title': 'Caf\u00e9'})
        text = self.path.read_text(encoding='utf-8')
        self.assertIn('Caf\u00e9', text)
        self.assertNotIn('\\u00e9', text)
        self.assertEqual(read_json(str(self.path)), {'title': 'Caf\u00e9'})

    def test_write_json_indent(self):
        write_json(str(self.path), {'title': 'x'}, indent=2)
        self.assertTrue(self.path.read_text().startswith('{\n  "title"'))

    def test_failed_write_keeps_original_and_leaves_no_temp_file(self):
        write_json(str(self.path), {'a': 1})
        with self.assertRaises(TypeError):
            write_json(str(self.path), {'a': object()})
        self.assertEqual(read_json(str(self.path)), {'a': 1})
        self.assertEqual(os.listdir(self.dir), [self.path.name])

    def test_write_json_keeps_existing_mode(self):
        self.path.write_text('{}')
        os.chmod(self.path, 0o644)
        write_json(str(self.path), {'a': 1})
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o644)

    def test_write_json_new_file_follows_umask(self):
        old_umask = os.umask(0o022)
        try:
            write_json(str(self.path), {'a': 1})
        finally:
            os.umask(old_umask)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o644)

    def test_read_json_invalid_raises_json_file_error(self):
        self.path.write_text('not json')
        with self.assertRaises(JsonFileError) as cm:
            read_json(str(self.path))
        self.assertIn(str(self.path), str(cm.exception))


class StepTests(unittest.TestCase):
    def test_run_step_exit_codes(self):
        def boom():
            raise RuntimeError('boom')

        for step, code in ((lambda: True, 0), (lambda: False, 1), (boom, 1)):
            with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
                run_step(step)
            self.assertEqual(cm.exception.code, code)

    def test_messages_go_to_stderr_with_prefix(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            error('boom')
            warning('careful')
        self.assertIn('[auto-backup] ERROR: boom', stderr.getvalue())
        self.assertIn('[auto-backup] WARNING: careful', stderr.getvalue())


class StepScriptTests(unittest.TestCase):
    def test_steps_find_their_modules_with_pythonsafepath(self):
        # PYTHONSAFEPATH stops Python adding the script's folder to sys.path
        for script in ('process_video.py', 'process_playlist.py'):
            with self.subTest(script):
                result = run_lib(script, env={'PYTHONSAFEPATH': '1'})
                self.assertEqual(result.returncode, 1)
                self.assertNotIn('ModuleNotFoundError', result.stderr)
                self.assertIn('Usage:', result.stderr)


if __name__ == '__main__':
    unittest.main()
