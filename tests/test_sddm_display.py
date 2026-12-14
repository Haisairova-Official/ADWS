import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import adws_sddm_display as greeter


def display(selector, x=0):
    return dict(selector=selector, enabled=True, mode='1920x1080@60', scale=1.25, transform=1, x=x, y=24)


class SddmDisplay(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manager = self.path('/etc/systemd/system/display-manager.service')
        self.manager.symlink_to('/usr/lib/systemd/system/sddm.service')
        self.external = self.path('/etc/sddm.conf.d/20-distribution.conf')
        self.external.write_text('[General]\nDisplayServer=x11-user\n[X11]\nDisplayCommand=/opt/local-Xsetup\n')
        self.niri = self.path('/usr/bin/niri')
        self.helper = self.path('/usr/lib/sddm/sddm-helper-start-wayland')
        self.plugin = self.path('/usr/lib/qt6/plugins/platforms/libqwayland.so')
        self.plugin.touch()
        for path in (self.niri, self.helper, self.path('/usr/bin/X')):
            path.touch(mode=0o755)
        self.fragment = self.path(greeter.FRAGMENT)
        self.kdl = self.path(greeter.PROFILE)
        self.checked = []

    def path(self, path):
        result = self.root / path.lstrip('/')
        result.parent.mkdir(parents=True, exist_ok=True)
        return result

    def runner(self, args, **kwargs):
        self.assertEqual(args[:3], [str(self.niri), 'validate', '-c'])
        self.checked.append(Path(args[3]).read_text())
        return subprocess.CompletedProcess(args, 0, '', '')

    def state(self):
        return greeter.inspect(self.root, self.runner)

    def change(self, action, rows=None, state=None):
        return greeter._perform(dict(action=action, outputs=rows or [], revision=(state or self.state())['revision']),
                                self.root, self.runner)

    def test_toggle_sync_resync_x11_user_release_and_restore_backup(self):
        initial = self.external.read_bytes()
        self.assertTrue(self.state()['can_wayland'])
        self.change('wayland')
        self.assertEqual(self.state()['server'], 'wayland')
        self.assertIn('CompositorCommand=/usr/bin/niri --config ' + greeter.PROFILE, self.fragment.read_text())
        self.assertEqual(self.checked[-1], self.kdl.read_text())
        self.assertNotIn('spawn', self.kdl.read_text())
        self.assertNotIn('include', self.kdl.read_text())
        rows = [display('First'), display('Second', 864), dict(selector='DP-4', enabled=False)]
        self.change('sync', rows)
        self.assertIn('output "DP-4" {\n    off', self.kdl.read_text())
        self.assertIn('position x=864 y=24', self.kdl.read_text())
        self.assertIn('scale 1.25', self.kdl.read_text())
        self.assertIn('transform "90"', self.kdl.read_text())
        self.assertEqual(self.state()['sync_count'], 3)
        saved = self.kdl.read_text()
        self.assertEqual(self.change('sync', list(reversed(rows)))['status'], 'preserved')
        self.assertEqual(self.change('wayland')['status'], 'preserved')
        self.change('x11')
        self.assertEqual(self.state()['server'], 'x11-user')
        self.assertEqual(self.kdl.read_text(), saved)
        with self.assertRaisesRegex(ValueError, 'Wayland'):
            self.change('sync', rows)
        self.change('wayland')
        self.assertEqual(self.kdl.read_text(), saved)
        done = self.change('restore')
        self.assertFalse(self.fragment.exists())
        self.assertFalse(self.kdl.exists())
        self.assertEqual(self.state()['server'], 'x11-user')
        self.assertEqual(self.external.read_bytes(), initial)
        self.assertEqual(greeter.boot.rollback(done['backup'])['conflicts'], [])
        self.assertEqual(self.state()['server'], 'wayland')
        self.assertEqual(self.kdl.read_text(), saved)

    def test_prerequisites_and_unowned_or_shadowed_settings(self):
        self.helper.unlink()
        self.assertFalse(self.state()['can_wayland'])
        self.assertTrue(self.state()['can_x11'])
        with self.assertRaises(ValueError):
            self.change('wayland')
        self.helper.touch(mode=0o755)
        self.niri.unlink()
        self.assertFalse(self.state()['can_wayland'])
        self.niri.touch(mode=0o755)
        self.plugin.unlink()
        self.assertFalse(self.state()['can_wayland'])
        self.plugin.touch()
        self.kdl.write_text('my config\n')
        self.assertFalse(self.state()['can_restore'])
        with self.assertRaises(ValueError):
            self.change('wayland')
        self.kdl.unlink()
        self.change('wayland')
        shadow = self.path('/etc/sddm.conf')
        shadow.write_text('[Wayland]\nCompositorCommand=/usr/bin/private\n')
        state = self.state()
        self.assertFalse(state['can_wayland'])
        self.assertTrue(state['can_x11'])
        self.assertTrue(state['can_restore'])
        self.assertFalse(state['wayland_profile_active'])
        shadow.write_text('[General]\nDisplayServer=x11\n')
        self.assertFalse(self.state()['can_wayland'])
        self.assertTrue(self.state()['can_x11'])
        shadow.write_text('[General]\nDisplayServer=wayland\n')
        self.assertTrue(self.state()['can_wayland'])
        self.assertFalse(self.state()['can_x11'])
        self.change('sync', [display('Panel')])
        self.change('restore')
        self.assertEqual(self.state()['server'], 'wayland')
        self.assertTrue(shadow.exists())

    def test_conflicting_edits_do_not_overwrite_or_delete(self):
        stale = self.state()
        self.external.write_text('[General]\nDisplayServer=x11\n')
        with self.assertRaisesRegex(ValueError, '改变'):
            self.change('wayland', state=stale)
        self.change('wayland')
        self.kdl.write_text(self.kdl.read_text() + '// my change\n')
        for action in ('wayland', 'x11', 'restore'):
            with self.assertRaises(ValueError):
                self.change(action)
        self.assertTrue(self.kdl.read_text().endswith('// my change\n'))
        self.manager.unlink()
        self.manager.symlink_to('/usr/lib/systemd/system/gdm.service')
        self.assertFalse(self.state()['can_x11'])

    def test_invalid_or_unusable_snapshot_never_changes_working_greeter(self):
        self.change('wayland')
        original = (self.kdl.read_bytes(), self.fragment.read_bytes())
        for rows in ([], [dict(selector='a', enabled=False)], [dict(display('a'), x=True)],
                     [dict(display('a'), transform=-1)], [dict(display('a'), scale='1')],
                     [dict(display('a'), scale=float('nan'))], [display('a'), display('A')],
                     [display('a\nb')], [dict(display('test'), extra='include')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.change('sync', rows)
        with patch.object(self, 'runner', return_value=subprocess.CompletedProcess([], 1, '', 'invalid')):
            with self.assertRaisesRegex(ValueError, '校验失败'):
                self.change('sync', [display('DP-2')])
        self.assertEqual((self.kdl.read_bytes(), self.fragment.read_bytes()), original)

    def test_login_capture_preserves_disabled_outputs_and_compares_by_identity(self):
        def device(serial, enabled):
            mode = {'width': 1920, 'height': 1080, 'refresh_rate': 60000}
            return dict(make='ACME', model='Panel', serial=serial, modes=[mode],
                        current_mode=(0 if enabled else None), logical=(
                            dict(scale=1.5, x=-1200, y=0, transform='Flipped90', width=720, height=1280)
                            if enabled else None))
        data = {'DP-1': device('S001', True), 'HDMI-A-1': device('S002', False)}
        with patch.object(greeter.display, 'detect_session', return_value='niri'), \
             patch.object(greeter.display, 'run', return_value=json.dumps(data)):
            rows = greeter.capture_layout()
        self.assertEqual(rows[0]['selector'], 'ACME Panel S001')
        self.assertEqual(rows[0]['transform'], 5)
        self.assertEqual(rows[1], {'selector': 'ACME Panel S002', 'enabled': False})
        self.change('wayland')
        self.change('sync', rows)
        state = self.state()
        with patch.object(greeter, '_state', return_value=(state, {}, {}, '', '')), \
             patch.object(greeter, 'capture_layout', return_value=rows):
            self.assertTrue(greeter.inspect()['sync_matches_session'])
        rows[0]['x'] = 0
        with patch.object(greeter, '_state', return_value=(state, {}, {}, '', '')), \
             patch.object(greeter, 'capture_layout', return_value=rows):
            self.assertFalse(greeter.inspect()['sync_matches_session'])


if __name__ == '__main__':
    unittest.main()
