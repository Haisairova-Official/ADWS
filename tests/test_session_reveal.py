import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import adws_session_reveal as reveal


@unittest.skipUnless(reveal.niri_binary(), 'Niri validator is not installed')
class LoginAnimation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'config.kdl'
        self.gate = '"~/.local/libexec/kaleidxscope-session-gate"'

    def apply(self, mode):
        reveal.apply(mode, reveal.inspect(self.path), self.path)

    def test_gate_restore_preserves_argv_comments_includes_and_other_apps(self):
        child = self.root / 'clients.kdl'
        clients = f' spawn-at-startup  {self.gate}   "sh" "-c" "waybar --info" // existing\n'
        original = f'include "clients.kdl"\nspawn-at-startup {self.gate} "--reveal" // hello\n'
        self.path.write_text(original)
        child.write_text(clients + 'spawn-at-startup "mako"\n')
        self.assertTrue(reveal.inspect(self.path)['kaleid'])
        self.apply('fade')
        self.assertEqual(reveal.inspect(self.path)['mode'], 'fade')
        self.assertFalse(any(reveal.gate(arg) for line in child.read_text().splitlines()
                             for arg in reveal.spawn(line)[1]))
        self.apply('off')
        self.assertNotIn(str(reveal.RENDERER), self.path.read_text())
        self.assertNotIn(self.gate, child.read_text().split('//')[0])
        self.assertEqual(reveal.inspect(self.path)['mode'], 'off')
        child.write_text(child.read_text().replace('waybar --info', 'waybar --version'))
        self.apply('system')
        self.assertEqual(self.path.read_text(), original)
        self.assertEqual(child.read_text(), clients.replace('waybar --info', 'waybar --version') +
                         'spawn-at-startup "mako"\n')

    def test_fresh_install_without_provider_and_stale_review(self):
        original = 'layout {}'
        self.path.write_text(original)
        snapshot = reveal.inspect(self.path)
        self.assertFalse(snapshot['kaleid'])
        self.path.write_text(original + '\n// independent change')
        with self.assertRaises(ValueError):
            reveal.apply('fade', snapshot, self.path)
        self.apply('fade')
        first = self.path.read_bytes()
        self.apply('fade')
        self.assertEqual(self.path.read_bytes(), first)
        self.apply('system')
        self.assertEqual(self.path.read_text(), original + '\n// independent change')

    def test_comments_raw_shaders_and_disabled_nodes_are_not_owners(self):
        command = f'spawn-at-startup {self.gate} "--reveal"'
        child = self.root / 'commented.kdl'
        child.write_text(command + '\n')
        source = '/* outer\n/* inner */\ninclude "commented.kdl"\n' + command + '\n*/\n'
        source += 'window-rule {\n match title=r#"\n' + command + '\n"#\n}\n'
        source += '/-' + command + '\n'
        self.path.write_text(source)
        self.assertFalse(reveal.inspect(self.path)['kaleid'])
        self.apply('off')
        self.assertTrue(self.path.read_text().startswith(source))
        self.assertEqual(child.read_text(), command + '\n')
        self.apply('system')
        self.assertEqual(self.path.read_text(), source)

    def test_validation_and_unknown_gate_do_not_publish_partial_changes(self):
        child = self.root / 'clients.kdl'
        self.path.write_text('include "clients.kdl"\ninvalid-adws-node\n')
        original = f'spawn-at-startup {self.gate} "waybar"\n'
        child.write_text(original)
        with self.assertRaises(ValueError):
            self.apply('fade')
        self.assertEqual(child.read_text(), original)
        self.assertNotIn(reveal.BEGIN, self.path.read_text())
        self.path.write_text('include "clients.kdl"\n')
        unknown = f'spawn-at-startup {self.gate} "--unknown"\n'
        child.write_text(unknown)
        with self.assertRaises(ValueError):
            self.apply('off')
        self.assertEqual(child.read_text(), unknown)

    def test_multiline_gate_and_inline_second_node_require_review(self):
        for command in ('spawn-at-startup \\\n    ' + self.gate + ' "--reveal"\n',
                        'layout {}; spawn-at-startup ' + self.gate + ' "--reveal"\n'):
            with self.subTest(command=command):
                self.path.write_text(command)
                with self.assertRaises(ValueError):
                    self.apply('fade')
                self.assertEqual(self.path.read_text(), command)

    def test_restore_uninstalled_or_relocated_runtime(self):
        self.path.write_text('layout {}\n')
        self.apply('fade')
        # A relocation changes the program doing the restore, not the signed
        # command in the existing user's Niri config.
        relocated = Path('/another/install/tools') / reveal.RENDERER.name
        with patch.object(reveal, 'niri_binary', return_value=None):
            with patch.object(reveal, 'RENDERER', relocated):
                reveal.apply('system', path=self.path, uninstall=True)
        self.assertEqual(self.path.read_text(), 'layout {}\n')

    def test_same_basename_in_replaced_command_is_not_owned(self):
        self.path.write_text('layout {}\n')
        self.apply('fade')
        changed = self.path.read_text().replace(str(reveal.RENDERER), '/other/tools/' + reveal.RENDERER.name)
        self.path.write_text(changed)
        with self.assertRaises(ValueError):
            reveal.apply('system', path=self.path)
        self.assertEqual(changed, self.path.read_text())

    def test_preserve_crlf_gated_client_commands(self):
        content = (f'spawn-at-startup {self.gate} "--reveal"\r\n'
                   f'spawn-at-startup {self.gate} "waybar"\r\n').encode()
        self.path.write_bytes(content)
        self.apply('off')
        self.apply('system')
        self.assertEqual(self.path.read_bytes(), content)


if __name__ == '__main__':
    unittest.main()
