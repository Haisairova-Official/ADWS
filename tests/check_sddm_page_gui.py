"""GTK coverage of SDDM controls; all privileged operations use fixtures."""
import sys
import time
from pathlib import Path
from unittest.mock import Mock, patch

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import adws_display
import adws_sddm
import adws_sddm_display
from adws_i18n import tr
from adws_sddm_page import SddmPage
from adws_settings_widgets import enhance_choices


class Host:
    def __init__(self):
        self.errors = []
        self.confirm = Mock(return_value=True)

    def run_worker(self, operation, success, failure):
        try:
            operation()
        except Exception as exc:
            self.errors.append(str(exc))
            failure()
        else:
            success()


def wait_for(condition):
    until = time.monotonic() + 4
    while time.monotonic() < until:
        while GLib.MainContext.default().iteration(False):
            pass
        if condition():
            return
        time.sleep(.01)
    raise AssertionError('Timeout waiting for SDDM page')


def state(manager='sddm', **values):
    return dict(dict(manager=manager, manager_name=manager.upper(), current='breeze',
                     themes=['breeze', 'arctic'], managed=False, can_apply=True,
                     can_restore=False, conflict=''), **values)


def greeter(**overrides):
    return dict(dict(server='x11-user', managed=False, can_wayland=True, can_x11=True,
                     can_restore=False, conflict='', wayland_reason='', x11_reason='',
                     sync_count=0, sync_matches_session=None), **overrides)


def main():
    host = Host()
    sample = state('gdm', can_apply=False)
    def inspect():
        return sample
    display = greeter()
    with (
        patch.object(adws_sddm, 'inspect', side_effect=inspect),
        patch.object(adws_sddm, 'apply') as apply, patch.object(adws_sddm, 'restore') as restore,
        patch.object(adws_sddm_display, 'inspect', side_effect=lambda: display) as inspect_display,
        patch.object(adws_sddm_display, 'apply') as set_server,
        patch.object(adws_sddm_display, 'sync') as sync, patch.object(adws_sddm_display, 'restore') as release_display,
        patch.object(adws_display, 'detect_session', return_value='niri') as session,
    ):
        window = Gtk.Window()
        page = SddmPage(host)
        window.add(page)
        enhance_choices(page, translate=tr)
        window.show_all()

        def ready():
            wait_for(lambda: page.snapshot == sample and page.refresh_button.get_sensitive())

        ready()
        assert page.manager_name.get_text() == 'GDM'
        assert not page.theme_card.get_visible()
        assert not page.display_card.get_visible()
        inspect_display.assert_not_called()
        assert not page.apply_button.get_sensitive()
        apply.assert_not_called()
        sample = state()
        page.refresh_button.clicked()
        ready()
        assert page.theme_card.get_mapped()
        assert page.choices._adws_choice_button.get_mapped()
        assert page.choices._adws_choice_button.caption.get_text() == 'breeze'
        assert not page.restore_button.get_visible()
        assert page.display_card.get_mapped()
        assert not page.wayland_switch.get_active() and page.wayland_switch.get_sensitive()
        assert not page.sync_button.get_sensitive()
        set_server.assert_not_called()
        original_display = display
        def change_server(server, snapshot):
            nonlocal display
            display = greeter(server=server, managed=True, can_restore=True)
            return {'backup': '/fixture/greeter-backup'}
        set_server.side_effect = change_server
        page.wayland_switch.set_active(True)
        ready()
        set_server.assert_called_once_with('wayland', original_display)
        assert page.wayland_switch.get_state() and page.sync_button.get_sensitive()
        assert page.release_display.get_visible()
        assert '/fixture/greeter-backup' in page.result.get_text()

        before_sync = display
        def sync_displays(snapshot):
            nonlocal display
            display = greeter(server='wayland', managed=True, can_restore=True,
                              sync_count=2, sync_matches_session=True)
            return {'backup': '/fixture/display-backup'}
        sync.side_effect = sync_displays
        page.sync_button.clicked()
        ready()
        sync.assert_called_once_with(before_sync)
        assert page.sync_status.get_text() == tr('当前布局已同步，共 %s 台显示器。') % 2
        assert not page.sync_button.get_sensitive()
        assert page.layout_watch is not None
        page.choices.set_active_id('arctic')
        display = dict(display, sync_matches_session=False)
        reads = inspect_display.call_count
        screen = page.get_screen()
        screen.emit('monitors-changed')
        screen.get_display().get_monitor(0).notify('refresh-rate')
        screen.emit('monitors-changed')
        wait_for(lambda: page.sync_button.get_sensitive() and page.display_state == display)
        assert inspect_display.call_count == reads + 1
        assert page.sync_status.get_text() == tr('Niri 显示器布局已更改，请再次同步。')
        assert page.choices.get_active_id() == 'arctic', 'External topology changes must retain theme selection'
        screen.emit('monitors-changed')
        window.hide()
        assert page.layout_watch is None
        reads = inspect_display.call_count
        screen.emit('monitors-changed')
        deadline = time.monotonic() + .5
        wait_for(lambda: time.monotonic() >= deadline)
        assert inspect_display.call_count == reads, 'A hidden page still queried the greeter'
        window.show_all()
        ready()
        session.return_value = None
        page.refresh_button.clicked()
        ready()
        assert not page.sync_button.get_sensitive()
        assert page.sync_status.get_text() == tr('请在 Niri 会话中同步显示器布局。')
        session.return_value = 'niri'

        set_server.side_effect = adws_sddm.AuthorizationCancelled('cancel')
        page.wayland_switch.set_active(False)
        ready()
        assert set_server.call_args.args[0] == 'x11'
        assert page.wayland_switch.get_active() and page.wayland_switch.get_state()
        assert page.result.get_text() == tr('已取消授权。')
        display = dict(display, can_x11=False, x11_reason='custom X11 setting')
        page.refresh_button.clicked()
        ready()
        assert not page.wayland_switch.get_sensitive()
        assert 'custom X11 setting' in page.server_status.get_text()
        host.confirm.return_value = False
        page.release_display.clicked()
        release_display.assert_not_called()
        host.confirm.return_value = True
        def revert_display(_snapshot):
            nonlocal display
            display = original_display
            return {}
        release_display.side_effect = revert_display
        page.release_display.clicked()
        ready()
        assert not page.wayland_switch.get_state() and not page.release_display.get_visible()
        restore.assert_not_called()
        inspect_display.side_effect = OSError('greeter read failed')
        page.refresh_button.clicked()
        ready()
        assert page.display_card.get_mapped() and not page.wayland_switch.get_sensitive()
        assert 'greeter read failed' in page.server_status.get_text()
        assert page.apply_button.get_sensitive(), 'Theme controls remain usable during display probe errors'
        inspect_display.side_effect = lambda: display

        page.choices.set_active_id('arctic')
        before = sample
        def takeover(*args):
            nonlocal sample
            sample = state(current='arctic', managed=True, can_restore=True)
            return {'backup': '/fixture/backup'}
        apply.side_effect = takeover
        page.apply_button.clicked()
        ready()
        apply.assert_called_once_with('arctic', before)
        assert '/fixture/backup' in page.result.get_text()
        assert page.restore_button.get_visible()
        assert not page.apply_button.get_sensitive()

        page.choices.set_active_id('breeze')
        apply.side_effect = adws_sddm.AuthorizationCancelled('cancel')
        page.apply_button.clicked()
        ready()
        assert page.choices.get_active_id() == 'breeze'
        assert page.apply_button.get_sensitive()
        assert page.result.get_text() == tr('已取消授权。')
        assert host.errors == []

        host.confirm.return_value = False
        page.restore_button.clicked()
        restore.assert_not_called()
        host.confirm.return_value = True
        restore.side_effect = PermissionError('authorization required')
        page.restore_button.clicked()
        ready()
        assert host.errors == ['authorization required']
        assert page.restore_button.get_sensitive()

        before = sample
        def release(snapshot):
            nonlocal sample
            sample = state()
            return {'backup': None}
        restore.side_effect = release
        page.restore_button.clicked()
        ready()
        restore.assert_called_with(before)
        assert not page.restore_button.get_visible()
        assert page.result.get_text() == tr('已恢复系统登录主题配置。')

        sample = state(conflict='/etc/sddm.conf', can_apply=False)
        page.refresh_button.clicked()
        ready()
        assert sample['conflict'] in page.management.get_text()
        assert not page.apply_button.get_sensitive()
        sample = state(current='', themes=[], can_apply=False)
        page.refresh_button.clicked()
        ready()
        assert page.current.get_text() == tr('当前主题：%s') % tr('SDDM 内置主题')
        assert not page.choices.get_sensitive()
        window.destroy()
    print('PASS: login themes, greeter protocol, Niri layout sync, stale layouts, rollback and cancelled authorization')


if __name__ == '__main__':
    main()
