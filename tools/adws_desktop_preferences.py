"""Desktop preferences shared by the settings window and desktop surfaces."""
import fcntl
import json
import os
from pathlib import Path
import tempfile


MODE_LABELS = {'workspace': '工作区模式', 'icons': '图标模式', 'mixed': '混合模式'}
MODES = tuple(MODE_LABELS)


def path():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'adws/desktop.json'


def load():
    try:
        value = json.loads(path().read_text())
        if isinstance(value, dict):
            if not isinstance(value.get('default_monitor'), str):
                value['default_monitor'] = 'primary'
            return value
    except (OSError, ValueError):
        pass
    return {'default_monitor': 'primary'}


def save(monitor, connector='', label=''):
    if not isinstance(monitor, str) or not monitor:
        raise ValueError('Invalid default monitor')
    _update(default_monitor=monitor, connector=connector, label=label)


def widgets_visible():
    return load().get('widgets_visible', True) is not False


def save_widgets_visibility(visible):
    _update(widgets_visible=bool(visible))


def mode(preference=None):
    value = (load() if preference is None else preference).get('mode')
    return value if value in MODES else 'workspace'


def save_mode(value):
    if value not in MODES:
        raise ValueError(f'Unknown desktop mode: {value!r}')
    _update(mode=value)


def _update(**fields):
    destination = path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        value = load()
        value.update(fields)
        _write(value)


def _write(value):
    destination = path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='.desktop-', dir=destination.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def choose(views, system_monitor=None, preference=None):
    requested = (preference or load())['default_monitor']
    # A disconnected stable identity must not select a different screen that
    # happens to reuse its connector. Legacy connector-only values still work.
    selected = next((view for view in views if requested in
                     (view.monitor_key, getattr(view, 'connector_key', view.monitor_key))), None)
    if selected is not None:
        return selected
    selected = next((view for view in views if view.monitor == system_monitor), None)
    return selected or min(views, key=lambda view: (view.monitor.get_geometry().x,
                                                   view.monitor.get_geometry().y), default=None)
