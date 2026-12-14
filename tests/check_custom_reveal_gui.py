"""Run with Xvfb. Drive the login animation settings against a temporary Niri config."""
import argparse
import base64
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import adws_reveal_library as library
import adws_session_reveal as reveal
from adws_i18n import tr
from adws_session_reveal_page import AddAnimationDialog, AnimationControls, build_card
from adws_settings_style import ROLES, STYLE
from adws_settings_widgets import enhance_choices, guard_combo_scroll


class Host(Gtk.Window):
    display_session = 'niri'

    def __init__(self):
        super().__init__()
        self.errors = []
        self.approve = True

    def run_worker(self, job, success, failure=None):
        try:
            job()
        except Exception as exc:
            self.error(str(exc))
            if failure:
                failure()
        else:
            success()

    def error(self, message):
        self.errors.append(message)

    def confirm(self, *_):
        return self.approve


def pump(until=lambda: True):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        while GLib.MainContext.default().iteration(False):
            pass
        if until():
            return
        time.sleep(.01)
    raise AssertionError('GTK event timed out')


def screenshot(window, directory, name):
    if directory is not None:
        deadline = time.monotonic() + .3
        pump(lambda: time.monotonic() > deadline)
        snap = Gdk.pixbuf_get_from_window(window.get_window(), 0, 0,
                                          window.get_allocated_width(), window.get_allocated_height())
        directory.mkdir(parents=True, exist_ok=True)
        snap.savev(str(directory / name), 'png', [], [])


def main(directory=None):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        niri = root / 'niri/config.kdl'
        niri.parent.mkdir()
        original = b'layout {}\n'
        niri.write_bytes(original)
        with patch.dict(os.environ, XDG_DATA_HOME=str(root / 'data'), XDG_CONFIG_HOME=temp,
                        NIRI_CONFIG=str(niri)):
            host = Host()
            host.set_default_size(580, -1)
            host.set_border_width(18)
            host.get_style_context().add_class('adws-system-settings')
            style = Gtk.CssProvider()
            colors = '\n'.join('@define-color adws_settings_' + key + ' ' + value + ';'
                               for key, (_, value) in ROLES.items())
            style.load_from_data((colors + '\n' + STYLE).encode())
            Gtk.StyleContext.add_provider_for_screen(host.get_screen(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)
            card = build_card(host)
            host.add(card)
            enhance_choices(card, tr)
            guard_combo_scroll(card)
            host.show_all()
            controls = next(child for child in card.get_children() if isinstance(child, AnimationControls))
            pump()
            assert controls.choice._adws_choice_button.get_mapped() and controls.choice._adws_scroll_guard
            assert controls.choice.get_active_id() == 'system'
            def dialog():
                controls.add_button.clicked()
                pump()
                return next(win for win in Gtk.Window.list_toplevels()
                            if isinstance(win, AddAnimationDialog) and win.get_visible())

            media = root / '流光.gif'
            media.write_bytes(base64.b64decode('R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=='))
            form = dialog()
            assert not form.arguments.get_visible()
            assert not form.get_widget_for_response(Gtk.ResponseType.OK).get_sensitive()
            assert form.file.set_filename(str(media))
            form.file.emit('file-set')
            assert form.name.get_text() == '流光'
            screenshot(form, directory, 'add-animation.png')
            form.name.set_text('流光 · 桌面开场')
            form.response(Gtk.ResponseType.OK)
            key = controls.choice.get_active_id()
            assert library.entries()[key]['kind'] == 'media'
            assert niri.read_bytes() == original and not host.errors
            media.unlink()
            assert controls.preview_button.get_sensitive() and controls.apply_button.get_sensitive()
            controls.apply_button.clicked()
            assert reveal.inspect()['mode'] == key
            assert not controls.remove_button.get_sensitive()
            screenshot(host, directory, 'custom-animations.png')

            # A registered script is launched only by explicit preview or a subsequent login.
            script = root / 'marker tool'
            script.write_text('#!/usr/bin/python3\nfrom pathlib import Path\nimport sys\n'
                              'Path("result").write_text("|".join(sys.argv[1:]))\n')
            script.chmod(0o755)
            form = dialog()
            form.program.set_active(True)
            assert form.arguments.get_visible() and form.argument_caption.get_visible()
            form.file.set_filename(str(script))
            form.file.emit('file-set')
            form.arguments.set_text('"two words" test')
            form.response(Gtk.ResponseType.OK)
            second = controls.choice.get_active_id()
            assert second != key and not (root / 'result').exists() and reveal.inspect()['mode'] == key
            controls.preview_button.clicked()
            pump(lambda: controls.playing is None)
            assert (root / 'result').read_text() == 'two words|test' and reveal.inspect()['mode'] == key
            host.approve = False
            controls.remove_button.clicked()
            assert second in library.entries()
            host.approve = True
            controls.remove_button.clicked()
            assert second not in library.entries() and script.exists()

            # Missing media or metadata must leave a route back to the original configuration.
            folder = library.item(key)
            (folder / library.read(key)['file']).unlink()
            controls.refresh()
            assert controls.choice.get_active_id() == key and not controls.preview_button.get_sensitive()
            (folder / 'animation.json').unlink()
            controls.refresh()
            assert controls.choice.get_active_id() == key and not controls.preview_button.get_sensitive()
            controls.choice.set_active_id('system')
            controls.apply_button.clicked()
            assert niri.read_bytes() == original and not host.errors
            long_script = root / 'slow preview'
            long_script.write_text('#!/usr/bin/python3\nfrom pathlib import Path\n'
                                   'from signal import SIGTERM, signal\nimport time\n'
                                   'def stop(*_):\n Path("stopped").touch()\n raise SystemExit(1)\n'
                                   'signal(SIGTERM,stop)\nPath("playing").touch()\ntime.sleep(60)\n')
            long_script.chmod(0o755)
            long_key = library.add_program('Slow preview', long_script)
            for close in (False, True):
                for marker in ('playing', 'stopped'):
                    (root / marker).unlink(missing_ok=True)
                controls.refresh(long_key)
                controls.preview_button.clicked()
                pump(lambda: (root / 'playing').exists())
                assert controls.preview_button.get_label() == tr('停止预览')
                if close:
                    host.destroy()
                else:
                    controls.preview_button.clicked()
                pump(lambda: controls.playing is None)
                assert (root / 'stopped').exists() and not host.errors
            print('PASS: import, manual preview and stop, application, removal, recovery and preview cleanup')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--screenshots', type=Path)
    main(parser.parse_args().screenshots)
