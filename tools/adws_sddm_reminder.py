"""Remind a user who synced the greeter when its saved layout becomes stale."""
import fcntl
import logging
import os
from pathlib import Path
import subprocess
import threading

from adws_i18n import tr

LOG = logging.getLogger(__name__)


def receipt():
    return Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state') / 'adws/sddm-display-sync'


def mark_synced():
    """Only a successful, user-authorized sync opts this account into reminders."""
    path = receipt()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a+') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.truncate(0)
    except OSError as error:
        LOG.warning('Cannot save the SDDM sync receipt: %s', error)


def notify():
    subprocess.run(['notify-send', '--app-name=ADWS', tr('登录界面布局待同步'),
                    tr('Niri 显示器布局已更改。可在「设置 → SDDM 接管」中再次同步。')],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=4, check=True)


def check(notifier=notify):
    """Return whether synchronization is due. Emit once per layout change."""
    path = receipt()
    if not path.is_file():
        return False
    try:
        from adws_sddm_display import inspect
        with path.open('r+') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            state = inspect()
            match = state['sync_matches_session']
            if match is None:
                return False
            if match:
                stream.truncate(0)
                return False
            key = state['synced_layout_digest'] + ':' + state['session_layout_digest']
            if stream.read() != key:
                try:
                    notifier()
                except (OSError, subprocess.SubprocessError) as error:
                    LOG.debug('Cannot show SDDM layout notification: %s', error)
                else:
                    stream.seek(0)
                    stream.write(key)
                    stream.truncate()
            return True
    except Exception as error:
        # The Niri change has already succeeded. A malformed/unreadable
        # greeter configuration must not turn the reminder into an apply error.
        LOG.debug('Could not compare SDDM layout: %s', error)
        return False


class LayoutWatch:
    """Coalesce compositor changes; no polling process or privileged writes."""
    def __init__(self, screen, on_change=None):
        from gi.repository import GLib
        self.glib = GLib
        self.screen = screen
        self.on_change = on_change
        self.timer = 0
        self.monitor_handlers = {}
        self.handler = screen.connect('monitors-changed', self.monitors_changed)
        display = screen.get_display()
        self.display_handlers = [display.connect(signal, self.monitors_changed)
                                 for signal in ('monitor-added', 'monitor-removed')]
        self.connect_monitors()
        if on_change is None:
            self.changed()

    def monitors_changed(self, *_):
        self.connect_monitors()
        self.changed()

    def connect_monitors(self):
        display = self.screen.get_display()
        current = {display.get_monitor(i) for i in range(display.get_n_monitors())}
        for monitor in self.monitor_handlers.keys() - current:
            for handler in self.monitor_handlers.pop(monitor):
                monitor.disconnect(handler)
        for monitor in current - self.monitor_handlers.keys():
            self.monitor_handlers[monitor] = [
                monitor.connect('notify::' + name, self.changed)
                for name in ('geometry', 'refresh-rate', 'scale-factor')]

    def changed(self, *_):
        if self.timer:
            self.glib.source_remove(self.timer)
            self.timer = 0
        if not self.handler:
            return
        if self.on_change is not None:
            self.timer = self.glib.timeout_add(350, self.check_once)
        elif receipt().is_file():
            # The display editor's recovery guard can roll back a preview for
            # 45 seconds. Confirmed changes are also checked by the editor.
            self.timer = self.glib.timeout_add_seconds(48, self.check_once)

    def check_once(self):
        self.timer = 0
        if self.on_change is None:
            threading.Thread(target=check, daemon=True, name='adws-sddm-layout').start()
        else:
            self.on_change()
        return False

    def close(self):
        self.screen.disconnect(self.handler)
        self.handler = 0
        for handler in self.display_handlers:
            self.screen.get_display().disconnect(handler)
        self.display_handlers.clear()
        for monitor, handlers in self.monitor_handlers.items():
            for handler in handlers:
                monitor.disconnect(handler)
        self.monitor_handlers.clear()
        if self.timer:
            self.glib.source_remove(self.timer)
            self.timer = 0
