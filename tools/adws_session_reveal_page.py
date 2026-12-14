"""Manage Niri login animations in the unified settings window."""
import os
from pathlib import Path
import signal
import subprocess
import threading

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

import adws_reveal_library as library
import adws_session_reveal as reveal
from adws_i18n import tr
from adws_system_settings import card, label


class AddAnimationDialog(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(title=tr('添加开屏动画'), transient_for=parent, modal=True, destroy_with_parent=True)
        self.get_style_context().add_class('adws-system-settings')
        self.add_buttons(tr('取消'), Gtk.ResponseType.CANCEL, tr('添加'), Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_default_size(470, 1)
        grid = Gtk.Grid(column_spacing=16, row_spacing=12, margin=18)
        self.get_content_area().add(grid)
        self.media = Gtk.RadioButton.new_with_label_from_widget(None, tr('动画文件'))
        self.program = Gtk.RadioButton.new_with_label_from_widget(self.media, tr('程序或脚本'))
        kinds = Gtk.Box(spacing=16)
        for option in (self.media, self.program):
            kinds.pack_start(option, False, False, 0)
        grid.attach(kinds, 0, 0, 2, 1)
        self.hint = label('', 'dim-label')
        self.hint.set_width_chars(36)
        grid.attach(self.hint, 0, 1, 2, 1)
        self.file = Gtk.FileChooserButton(title=tr('选择动画文件'), action=Gtk.FileChooserAction.OPEN)
        self.file.set_width_chars(22)
        self.name = Gtk.Entry()
        self.arguments = Gtk.Entry()
        self.argument_caption = None
        for row, (title, widget) in enumerate((('文件', self.file), ('显示名称', self.name),
                                               ('启动参数（可选）', self.arguments)), start=2):
            caption = label(title)
            caption.set_line_wrap(False)
            caption.set_mnemonic_widget(widget)
            widget.get_accessible().set_name(tr(title))
            widget.set_hexpand(True)
            grid.attach(caption, 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
            if widget is self.arguments:
                self.argument_caption = caption
                caption.set_no_show_all(True)
                widget.set_no_show_all(True)
        self.media_filter = Gtk.FileFilter()
        self.media_filter.set_name('GIF · MP4 · WebM')
        for extension in ('gif', 'mp4', 'webm'):
            self.media_filter.add_pattern('*.' + ''.join('[' + c + c.upper() + ']' for c in extension))
        self.program_filter = Gtk.FileFilter()
        self.program_filter.set_name(tr('程序或脚本'))
        self.program_filter.add_pattern('*')
        self.suggested_name = ''
        self.file.connect('file-set', self.file_selected)
        self.name.connect('changed', self.validate)
        self.program.connect('toggled', self.kind_changed)
        self.kind_changed()
        grid.show_all()

    def kind_changed(self, *_):
        program = self.program.get_active()
        self.hint.set_text(tr('选择可执行文件。预览和登录时会以当前用户身份启动它。') if program else
                           tr('选择 GIF、MP4 或 WebM 文件。ADWS 会保存副本，静音播放，最多 15 秒。'))
        self.file.unselect_all()
        for old_filter in self.file.list_filters():
            self.file.remove_filter(old_filter)
        selected_filter = self.program_filter if program else self.media_filter
        self.file.add_filter(selected_filter)
        self.file.set_filter(selected_filter)
        self.argument_caption.set_visible(program)
        self.arguments.set_visible(program)
        self.file_selected()

    def file_selected(self, *_):
        filename = self.file.get_filename()
        suggestion = Path(filename).stem if filename else ''
        if not self.name.get_text().strip() or self.name.get_text() == self.suggested_name:
            self.name.set_text(suggestion)
        self.suggested_name = suggestion
        self.validate()

    def validate(self, *_):
        self.set_response_sensitive(Gtk.ResponseType.OK,
                                    bool(self.file.get_filename() and self.name.get_text().strip()))


class AnimationControls(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.host = host
        self.state = None
        self.entries = {}
        self.playing = None
        self.stopping = False
        self.disposed = False
        self.choice = Gtk.ComboBoxText()
        self.choice.get_accessible().set_name(tr('开屏动画'))
        self.add_button = Gtk.Button(label=tr('添加动画…'))
        selector = Gtk.Box(spacing=8)
        selector.pack_start(self.choice, True, True, 0)
        selector.pack_end(self.add_button, False, False, 0)
        self.pack_start(selector, False, False, 0)
        self.status = label('', 'dim-label')
        self.pack_start(self.status, False, False, 0)
        actions = Gtk.Box(spacing=8)
        self.apply_button = Gtk.Button(label=tr('应用开屏设置'))
        self.preview_button = Gtk.Button(label=tr('预览动画'))
        self.remove_button = Gtk.Button(label=tr('移除动画'))
        self.remove_button.set_no_show_all(True)
        for button in (self.apply_button, self.preview_button):
            actions.pack_start(button, False, False, 0)
        actions.pack_end(self.remove_button, False, False, 0)
        self.pack_start(actions, False, False, 0)
        self.choice.connect('changed', self.update_controls)
        self.apply_button.connect('clicked', self.apply)
        self.preview_button.connect('clicked', self.preview)
        self.add_button.connect('clicked', self.add)
        self.remove_button.connect('clicked', self.remove)
        self.connect('map', lambda *_: self.refresh())
        self.connect('destroy', self.dispose)

    def dispose(self, *_):
        self.disposed = True
        self.stop_preview()

    def refresh(self, selected=None):
        try:
            self.state = reveal.inspect()
        except (OSError, ValueError) as error:
            self.state = None
            self.status.set_text(str(error))
        try:
            self.entries = library.entries()
        except (OSError, ValueError) as error:
            self.entries = {}
            self.status.set_text(str(error))
        self.choice.remove_all()
        for key, title in [('system', '沿用原配置'), ('fade', 'ADWS 淡入桌面'), ('off', '关闭开屏动画')]:
            self.choice.append(key, tr(title))
        for key, entry in self.entries.items():
            self.choice.append(key, entry['name'])
        current = self.state['mode'] if self.state else 'system'
        if current.startswith('custom:') and current not in self.entries:
            self.choice.append(current, tr('当前动画（文件缺失）'))
        if not self.choice.set_active_id(selected or current):
            self.choice.set_active_id(current)
        self.update_controls()

    def update_controls(self, *_):
        key = self.choice.get_active_id()
        entry = self.entries.get(key)
        available, error = True, ''
        if entry:
            try:
                library.command(key)
            except (OSError, ValueError) as exc:
                available, error = False, str(exc)
        elif key and key.startswith('custom:'):
            available, error = False, tr('找不到当前动画，可选择其他动画并应用。')
        active = bool(self.state and key == self.state['mode'])
        self.apply_button.set_sensitive(bool(self.state and key and reveal.niri_binary() and available and not active))
        can_preview = bool((key == 'fade' or entry) and available and self.host.display_session == 'niri')
        self.preview_button.set_label(tr('停止预览') if self.playing else tr('预览动画'))
        self.preview_button.set_sensitive(not self.stopping and (self.playing is not None or can_preview))
        self.remove_button.set_visible(bool(entry))
        self.remove_button.set_sensitive(bool(entry and self.state and not active))
        self.remove_button.set_tooltip_text(tr('请先应用其他动画，再移除此项。') if active and entry else None)
        if error:
            self.status.set_text(error)
        elif self.state and key:
            if entry:
                self.status.set_text(tr('正在使用此动画。') if active else tr('可以先预览，应用后将在下次登录时播放。'))
            elif key == 'system' and self.state['kaleid']:
                self.status.set_text(tr('原配置使用 KALEIDXSCOPE。'))
            elif key == 'off':
                self.status.set_text(tr('登录时直接进入桌面。'))
            else:
                self.status.set_text(tr('沿用 Niri 的启动配置。') if key == 'system' else tr('可使用 ADWS 自带的淡入动画。'))

    def apply(self, *_):
        key, expected = self.choice.get_active_id(), self.state
        def saved():
            self.refresh()
            self.status.set_text(tr('开屏动画设置已保存，下次登录 Niri 生效。'))
        self.host.run_worker(lambda: reveal.apply(key, expected), saved, self.refresh)

    def add(self, *_):
        dialog = AddAnimationDialog(self.get_toplevel())

        def respond(_, response):
            if response != Gtk.ResponseType.OK:
                dialog.destroy()
                return
            name = dialog.name.get_text().strip()
            path = Path(dialog.file.get_filename())
            args = dialog.arguments.get_text()
            program = dialog.program.get_active()
            dialog.hide()
            def store():
                nonlocal key
                key = library.add_program(name, path, args) if program else library.add_media(name, path)
            def added():
                dialog.destroy()
                self.refresh(key)
            key = None
            self.host.run_worker(store, added, dialog.present)

        dialog.connect('response', respond)
        dialog.present()

    def remove(self, *_):
        key = self.choice.get_active_id()
        if key in self.entries and self.host.confirm(tr('移除开屏动画「%s」？') % self.entries[key]['name']):
            self.host.run_worker(lambda: reveal.remove_custom(key), self.refresh, self.refresh)

    def stop_preview(self):
        process = self.playing
        if not process or self.stopping:
            return
        self.stopping = True
        if process.poll() is None:
            # Each preview is started in its own session, including scripts and their children.
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                return
            def finish_stopping():
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            threading.Thread(target=finish_stopping, daemon=False).start()
        if not self.disposed:
            self.update_controls()

    def preview(self, *_):
        if self.playing is not None:
            self.stop_preview()
            return
        key = self.choice.get_active_id()
        try:
            self.playing = reveal.preview(key)
        except (OSError, ValueError) as exc:
            self.host.error(str(exc))
            return
        self.update_controls()
        def finish(status):
            stopped = self.stopping
            self.playing = None
            self.stopping = False
            if not self.disposed:
                self.update_controls()
                if status and not stopped and self.choice.get_active_id() == key:
                    self.status.set_text(tr('预览未完成，退出状态为 %s。') % status)
            return False
        def wait(process):
            GLib.idle_add(finish, process.wait())
        threading.Thread(target=wait, args=(self.playing,), daemon=True).start()


def build_card(host):
    section = card('Niri 开屏动画', '在登录 Niri、进入桌面时播放。更改在下次登录时生效。')
    section.pack_start(AnimationControls(host), False, False, 0)
    return section
