"""SDDM greeter display and theme management in the unified settings window."""
import threading

from gi.repository import GLib, Gtk

import adws_display
import adws_sddm
import adws_sddm_display
from adws_i18n import tr
from adws_sddm_reminder import LayoutWatch
from adws_settings_widgets import compact_switch
from adws_system_settings import card, label


class SddmPage(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.host = host
        self.snapshot = None
        self.display_state = None
        self.read_generation = 0
        self.writing = False
        self.layout_watch = None
        self.layout_dirty = False
        self.disposed = False

        identity = card('登录管理器')
        manager_row = Gtk.Box(spacing=12)
        icon = Gtk.Image.new_from_icon_name('system-lock-screen-symbolic', Gtk.IconSize.LARGE_TOOLBAR)
        manager_row.pack_start(icon, False, False, 0)
        self.manager_name = label('正在检测…', 'settings-section-title')
        manager_row.pack_start(self.manager_name, True, True, 0)
        self.refresh_button = Gtk.Button(label=tr('重新检测'))
        self.refresh_button.connect('clicked', self.refresh)
        manager_row.pack_end(self.refresh_button, False, False, 0)
        identity.pack_start(manager_row, False, False, 0)
        self.management = label('', 'dim-label')
        identity.pack_start(self.management, False, False, 0)
        self.pack_start(identity, False, False, 0)

        self.display_card = card('登录界面显示', '这些设置在 SDDM 下次启动时生效。')
        self.display_card.set_no_show_all(True)
        server_row = Gtk.Box(spacing=12)
        server_row.pack_start(label('使用 Wayland 启动登录界面'), True, True, 0)
        self.wayland_switch = compact_switch(Gtk.Switch())
        self.wayland_switch.get_accessible().set_name(tr('使用 Wayland 启动登录界面'))
        self.switch_handler = self.wayland_switch.connect('state-set', self.switch_server)
        server_row.pack_end(self.wayland_switch, False, False, 0)
        self.display_card.pack_start(server_row, False, False, 0)
        self.server_status = label('', 'dim-label')
        self.display_card.pack_start(self.server_status, False, False, 0)
        self.display_card.pack_start(Gtk.Separator(), False, False, 0)
        self.sync_status = label('', 'dim-label')
        self.display_card.pack_start(self.sync_status, False, False, 0)
        display_actions = Gtk.Box(spacing=10)
        self.sync_button = Gtk.Button(label=tr('同步 Niri 显示器布局'))
        self.sync_button.connect('clicked', self.sync_displays)
        display_actions.pack_start(self.sync_button, False, False, 0)
        self.release_display = Gtk.Button(label=tr('恢复系统显示配置'))
        self.release_display.set_no_show_all(True)
        self.release_display.connect('clicked', self.restore_display)
        display_actions.pack_start(self.release_display, False, False, 0)
        self.display_card.pack_start(display_actions, False, False, 0)
        for child in self.display_card.get_children():
            child.show_all()
        self.pack_start(self.display_card, False, False, 0)

        self.theme_card = card('登录主题', '主题变更将在下次显示 SDDM 登录界面时生效。')
        self.theme_card.set_no_show_all(True)
        self.current = label('')
        self.theme_card.pack_start(self.current, False, False, 0)
        select_row = Gtk.Box(spacing=12)
        select_row.pack_start(label('已安装的主题'), True, True, 0)
        self.choices = Gtk.ComboBoxText()
        self.choices.get_accessible().set_name(tr('已安装的主题'))
        self.choices.set_halign(Gtk.Align.END)
        self.choices.connect('changed', self.update_controls)
        select_row.pack_end(self.choices, False, False, 0)
        self.theme_card.pack_start(select_row, False, False, 0)
        buttons = Gtk.Box(spacing=10)
        self.apply_button = Gtk.Button()
        self.apply_button.get_style_context().add_class('suggested-action')
        self.apply_button.connect('clicked', self.apply)
        buttons.pack_start(self.apply_button, False, False, 0)
        self.restore_button = Gtk.Button(label=tr('撤销 ADWS 接管'))
        self.restore_button.set_no_show_all(True)
        self.restore_button.connect('clicked', self.restore)
        buttons.pack_start(self.restore_button, False, False, 0)
        self.theme_card.pack_start(buttons, False, False, 0)
        # The page may initially detect a different display manager. Build and
        # show the card's children even when the card itself stays hidden.
        for child in self.theme_card.get_children():
            child.show_all()
        self.pack_start(self.theme_card, False, False, 0)
        self.result = label('')
        self.result.set_selectable(True)
        self.result.set_no_show_all(True)
        self.pack_start(self.result, False, False, 0)
        self.connect('map', self.refresh)
        self.connect('unmap', self.unmapped)
        self.connect('destroy', self.closed)
        self.update_controls()

    def closed(self, *_):
        self.disposed = True
        self.unmapped()

    def unmapped(self, *_):
        self.read_generation += 1
        self.watch_layout(False)

    def watch_layout(self, enabled):
        if enabled and self.layout_watch is None:
            self.layout_watch = LayoutWatch(self.get_screen(), on_change=self.layout_changed)
        elif not enabled:
            self.layout_dirty = False
            if self.layout_watch is not None:
                self.layout_watch.close()
                self.layout_watch = None

    def layout_changed(self):
        if self.writing or not self.get_mapped():
            return
        if self.snapshot is None:
            # A monitor can finish configuring during a read; repeat once
            # after it finishes so an older snapshot cannot win the race.
            self.layout_dirty = True
        else:
            self.refresh(selection=self.choices.get_active_id())

    def report(self, message):
        self.result.set_text(message)
        self.result.set_visible(bool(message))

    def refresh(self, *_, selection=None):
        if self.writing or self.disposed or not self.get_mapped():
            return
        self.read_generation += 1
        generation = self.read_generation
        self.snapshot = None
        self.display_state = None
        self.update_controls()
        self.refresh_button.set_sensitive(False)
        self.manager_name.set_text(tr('正在检测…'))

        def read():
            display, display_error = None, ''
            try:
                state = adws_sddm.inspect()
                error = ''
            except Exception as exc:
                state, error = None, str(exc)
            if state and state['manager'] == 'sddm':
                try:
                    display = adws_sddm_display.inspect()
                except Exception as exc:
                    display_error = str(exc)

            def finish():
                if generation != self.read_generation:
                    return False
                self.refresh_button.set_sensitive(True)
                if state is None:
                    self.manager_name.set_text(tr('检测失败'))
                    self.management.set_text(error)
                    self.theme_card.hide()
                    self.display_card.hide()
                else:
                    self.render(state, selection, display, display_error)
                self.watch_layout(bool(display and display['server'] == 'wayland' and display['sync_count']
                                       and adws_display.detect_session() == 'niri'))
                if self.layout_dirty:
                    self.layout_dirty = False
                    self.layout_changed()
                return False
            GLib.idle_add(finish)
        threading.Thread(target=read, daemon=True).start()

    def render(self, state, selection, display, display_error):
        self.snapshot = state
        self.display_state = display
        use_sddm = state['manager'] == 'sddm'
        name = state['manager_name'] if state['manager'] else tr('未检测到登录管理器')
        self.manager_name.set_text(name)
        self.theme_card.set_visible(use_sddm)
        self.display_card.set_visible(use_sddm)
        if not use_sddm:
            self.management.set_text(tr('使用 SDDM 登录的系统可以在此管理登录界面。'))
            return
        self.render_display(display, display_error)
        if state['conflict']:
            detail = state['conflict']
        elif not state['themes']:
            detail = tr('未找到已安装的 SDDM 主题。')
        elif state['managed']:
            detail = tr('登录主题由 ADWS 管理。')
        else:
            detail = tr('登录主题由系统配置管理。')
        self.management.set_text(detail)
        current = state['current'] or tr('SDDM 内置主题')
        self.current.set_text(tr('当前主题：%s') % current)
        self.choices.remove_all()
        for theme in state['themes']:
            self.choices.append(theme, theme)
        selected = selection if selection in state['themes'] else state['current']
        self.choices.set_active_id(selected)
        self.apply_button.set_label(tr('应用主题') if state['managed'] else tr('接管并应用主题'))
        self.restore_button.set_visible(state['managed'])
        self.update_controls()

    def render_display(self, display, error):
        wayland = bool(display and display['server'] == 'wayland')
        with self.wayland_switch.handler_block(self.switch_handler):
            self.wayland_switch.set_active(wayland)
            self.wayland_switch.set_state(wayland)
        self.release_display.set_visible(bool(display and display['managed']))
        if display is None:
            self.server_status.set_text(tr('无法读取登录界面的显示配置。') + '\n' + error)
            self.sync_status.set_text('')
            return
        servers = {'wayland': 'Wayland', 'x11': 'X11', 'x11-user': tr('X11（普通用户模式）')}
        server = servers.get(display['server'], display['server'])
        status = tr('配置的显示协议：%s') % server
        reasons = [display['conflict'], display['wayland_reason']]
        if wayland:
            reasons.append(display['x11_reason'])
        status = '\n'.join(dict.fromkeys(filter(None, (status, *reasons))))
        self.server_status.set_text(status)
        if not wayland:
            note = tr('开启 Wayland 后，可将 Niri 显示器布局同步到登录界面。')
        elif adws_display.detect_session() != 'niri':
            note = tr('请在 Niri 会话中同步显示器布局。')
        elif not display['sync_count']:
            note = tr('同步后，登录界面将使用 Niri 显示当前布局。')
        elif display['sync_matches_session'] is True:
            note = tr('当前布局已同步，共 %s 台显示器。') % display['sync_count']
        elif display['sync_matches_session'] is False:
            note = tr('Niri 显示器布局已更改，请再次同步。')
        else:
            note = tr('暂时无法核对当前布局，可重新检测。')
        self.sync_status.set_text(note)

    def update_controls(self, *_):
        state = self.snapshot
        selected = self.choices.get_active_id()
        enabled = bool(state and not self.writing and state['manager'] == 'sddm')
        choose = enabled and state['can_apply'] and bool(state['themes'])
        self.choices.set_sensitive(choose)
        self.apply_button.set_sensitive(bool(choose and selected and
                                             (not state['managed'] or selected != state['current'])))
        self.restore_button.set_sensitive(bool(enabled and state['can_restore']))
        display = self.display_state
        wayland = bool(display and display['server'] == 'wayland')
        self.wayland_switch.set_sensitive(bool(enabled and display and
                                               display['can_x11' if wayland else 'can_wayland']))
        self.sync_button.set_sensitive(bool(enabled and wayland and display['can_wayland']
                                            and display['sync_matches_session'] is not True
                                            and adws_display.detect_session() == 'niri'))
        self.release_display.set_sensitive(bool(enabled and display and display['can_restore']))

    def switch_server(self, control, desired):
        state = self.display_state
        if not state or not control.get_sensitive() or self.writing:
            return True
        if desired != (state['server'] == 'wayland'):
            server = 'wayland' if desired else 'x11'
            self.change(lambda: adws_sddm_display.apply(server, state),
                        tr('登录界面的显示协议已设为 %s。') % ('Wayland' if desired else 'X11'))
        return True

    def sync_displays(self, *_):
        if self.sync_button.get_sensitive():
            state = self.display_state
            self.change(lambda: adws_sddm_display.sync(state), tr('已将 Niri 显示器布局同步到登录界面。'))

    def restore_display(self, *_):
        if self.release_display.get_sensitive() and self.host.confirm(
                '恢复系统显示配置？', 'SDDM 将恢复系统指定的显示协议和显示器布局。'):
            state = self.display_state
            self.change(lambda: adws_sddm_display.restore(state), tr('已恢复系统登录界面显示配置。'))

    def apply(self, *_):
        if not self.apply_button.get_sensitive():
            return
        theme, state = self.choices.get_active_id(), self.snapshot
        self.change(lambda: adws_sddm.apply(theme, state), tr('已应用登录主题「%s」。') % theme)

    def restore(self, *_):
        if not self.restore_button.get_sensitive():
            return
        if not self.host.confirm('撤销 ADWS 接管？', 'SDDM 将恢复使用系统配置指定的主题。'):
            return
        state = self.snapshot
        self.change(lambda: adws_sddm.restore(state), tr('已恢复系统登录主题配置。'))

    def change(self, operation, success):
        self.writing = True
        self.refresh_button.set_sensitive(False)
        self.update_controls()
        self.report(tr('正在请求管理员授权…'))
        message = success
        retry = self.choices.get_active_id()

        def job():
            nonlocal message, retry
            try:
                result = operation()
            except adws_sddm.AuthorizationCancelled:
                message = tr('已取消授权。')
                return
            retry = None
            if result.get('backup'):
                message += '\n' + tr('备份位置：%s') % result['backup']

        def complete(feedback):
            self.writing = False
            if not self.disposed:
                self.report(feedback)
                self.refresh(selection=retry)

        self.host.run_worker(job, lambda: complete(message),
                             lambda: complete(tr('更改失败，请查看错误详情。')))
