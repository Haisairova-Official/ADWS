"""Per-user animation imports, launch and reversible Niri integration."""
import base64
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import adws_reveal_library as library
import adws_session_reveal as reveal


class ImportedAnimations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.root / 'data')))
        self.config = self.root / 'config.kdl'
        self.original = b'spawn-at-startup "~/.local/libexec/kaleidxscope-session-gate" "--reveal"\n'
        self.config.write_bytes(self.original)
        self.script = self.root / 'custom show'
        self.script.write_text('#!' + sys.executable + '\nimport pathlib, json, sys\n'
                               'pathlib.Path("observed").write_text(json.dumps(sys.argv[1:]))\n')
        self.script.chmod(0o755)

    def test_program_is_not_executed_at_import_and_both_launch_paths_keep_literal_arguments(self):
        arguments = ['two words', '$HOME', ';', '']
        key = library.add_program(' 自选 ', self.script, '"two words" $HOME ; ""')
        self.assertEqual(library.entries()[key]['name'], '自选')
        self.assertEqual(library.command(key), ([str(self.script), *arguments], self.root))
        observed = self.root / 'observed'
        self.assertFalse(observed.exists())
        for launcher in ('preview', 'login'):
            with self.subTest(launcher=launcher):
                if launcher == 'preview':
                    with reveal.preview(key) as child:
                        self.assertEqual(child.wait(timeout=5), 0)
                else:
                    subprocess.run([sys.executable, library.__file__, '--play', key], check=True, timeout=5)
                self.assertEqual(json.loads(observed.read_text()), arguments)
                observed.unlink()
        reveal.remove_custom(key, self.config)
        self.assertTrue(self.script.is_file())
        self.assertFalse(library.entries())

    def test_concurrent_imports_are_independent_and_invalid_parameters_do_not_publish(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(lambda n: library.add_program(str(n), self.script), range(8)))
        self.assertEqual(set(ids), set(library.entries()))
        with self.assertRaises(ValueError):
            library.add_program('bad args', self.script, 'a "')
        with self.assertRaises(ValueError):
            library.add_program('  ', self.script)
        self.script.chmod(0o644)
        with self.assertRaises(ValueError):
            library.add_program('not executable', self.script)
        self.assertEqual(set(ids), set(library.entries()))

    @unittest.skipUnless(find_spec('PIL'), 'Needs the GIF decoder')
    def test_imported_media_keeps_its_own_copy(self):
        original = self.root / 'My Clip.GIF'
        payload = base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        original.write_bytes(payload)
        key = library.add_media('My clip', original)
        original.unlink()
        args, cwd = library.command(key)
        self.assertEqual(args[:2], [sys.executable, str(library.PLAYER)])
        self.assertEqual(cwd, library.item(key))
        copied = Path(args[2])
        self.assertEqual(copied.read_bytes(), payload)
        original.write_bytes(b'separate file')
        reveal.remove_custom(key, self.config)
        self.assertFalse(copied.exists())
        self.assertEqual(original.read_bytes(), b'separate file')

    def test_invalid_media_is_not_published_and_staging_is_cleaned(self):
        invalid = self.root / 'not a video.mp4'
        invalid.write_bytes(b'no video content')
        with self.assertRaises(ValueError):
            library.add_media('invalid', invalid)
        self.assertFalse(library.entries())
        self.assertEqual(list(library.directory().iterdir()), [])

    @unittest.skipUnless(reveal.niri_binary(), 'Needs Niri config validation')
    def test_managed_entry_keeps_original_gate_and_can_restore_even_after_asset_goes_missing(self):
        key = library.add_program('Custom', self.script)
        reveal.apply(key, reveal.inspect(self.config), self.config)
        text = self.config.read_text()
        self.assertIn('--play', text)
        self.assertIn(key, text)
        self.assertNotIn(str(self.script), text)
        self.assertEqual(reveal.inspect(self.config)['mode'], key)
        with self.assertRaises(ValueError):
            reveal.remove_custom(key, self.config)
        self.script.unlink()
        with self.assertRaises(ValueError):
            reveal.apply(key, reveal.inspect(self.config), self.config)
        self.assertEqual(self.config.read_text(), text)
        reveal.apply('system', path=self.config)
        self.assertEqual(self.config.read_bytes(), self.original)
        reveal.remove_custom(key, self.config)

    @unittest.skipUnless(reveal.niri_binary(), 'Needs Niri config validation')
    def test_modified_dispatch_command_is_not_taken_over_and_stale_selection_cannot_apply(self):
        snapshot = reveal.inspect(self.config)
        key = library.add_program('Custom', self.script)
        reveal.remove_custom(key, self.config)
        with self.assertRaises(ValueError):
            reveal.apply(key, snapshot, self.config)
        self.assertEqual(self.config.read_bytes(), self.original)
        key = library.add_program('again', self.script)
        reveal.apply(key, snapshot, self.config)
        self.config.write_text(self.config.read_text().replace('--play', '--other'))
        with self.assertRaises(ValueError):
            reveal.apply('system', path=self.config)

    def test_invalid_key_and_unowned_files_are_preserved(self):
        key = library.add_program('Program', self.script)
        extra = library.item(key)/'user-note'
        extra.write_text('mine')
        with self.assertRaises(ValueError):
            reveal.remove_custom(key, self.config)
        with self.assertRaises(ValueError):
            library.command('custom:../arbitrary')
        self.assertEqual(extra.read_text(), 'mine')
        self.assertIn(key, library.entries())

    def test_removal_of_inactive_entries_works_without_a_niri_config(self):
        self.config.unlink()
        key = library.add_program('Custom', self.script)
        reveal.remove_custom(key, self.config)
        self.assertFalse(library.entries())
        self.assertFalse(self.config.exists())


if __name__ == '__main__':
    unittest.main()
