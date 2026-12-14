"""SDDM greeter protocol and a standalone Niri display-only profile."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

if __name__ == '__main__':
    sys.path.append(str(Path(__file__).resolve().parent))

import adws_display as display
import adws_install_boot_themes as boot

FRAGMENT = boot.SDDM_DISPLAY_FRAGMENT
PROFILE = boot.SDDM_DISPLAY_PROFILE
NIRI = ('/usr/bin/niri', '/usr/local/bin/niri')
MARKER = '# ADWS SDDM greeter display'
BASE_CONFIG = '''// ADWS SDDM greeter. Independent of the user's desktop configuration.
hotkey-overlay { skip-at-startup; }
binds {}
animations { off; }
layout {
    gaps 0
    focus-ring { off; }
}
window-rule { open-fullscreen true; }
'''
FIELDS = {'selector', 'enabled', 'mode', 'scale', 'transform', 'x', 'y'}


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def normalize(outputs):
    if not isinstance(outputs, list) or not 1 <= len(outputs) <= 64:
        raise ValueError('显示器快照无效。')
    normalized, seen = [], set()
    for row in outputs:
        if not isinstance(row, dict) or type(row.get('enabled')) is not bool:
            raise ValueError('显示器快照无效。')
        if set(row) != (FIELDS if row['enabled'] else {'selector', 'enabled'}):
            raise ValueError('显示器快照无效。')
        selector = row['selector']
        if (not isinstance(selector, str) or not 1 <= len(selector) <= 512 or
            not selector.isprintable() or
            selector.casefold() in seen):
            raise ValueError('显示器标识无效或重复。')
        seen.add(selector.casefold())
        result = {'selector': selector, 'enabled': row['enabled']}
        if row['enabled']:
            if (type(row['transform']) is not int or type(row['scale']) not in (int, float) or
                not 0.5 <= row['scale'] <= 4 or not isinstance(row['mode'], str)):
                raise ValueError('显示器参数无效。')
            display.validate(dict(row, name='output'))
            result.update(mode=display.mode_string(*display.parse_mode(row['mode'])), scale=float(row['scale']),
                          transform=row['transform'], x=row['x'], y=row['y'])
        normalized.append(result)
    if not any(r['enabled'] for r in normalized):
        raise ValueError('登录界面至少需要一台启用的显示器。')
    return sorted(normalized, key=lambda r: r['selector'].casefold())


def capture_layout():
    if display.detect_session() != 'niri':
        raise ValueError('请从正在运行的 Niri 会话同步显示器。')
    raw = json.loads(display.run(['niri', 'msg', '--json', 'outputs']))
    rows = []
    for item in display.niri_outputs(raw, include_disabled=True):
        row = {'selector': item['selector'], 'enabled': 'mode' in item}
        if row['enabled']:
            row.update({key: item[key] for key in ('mode', 'scale', 'transform', 'x', 'y')})
        rows.append(row)
    return normalize(rows)


def render_profile(outputs):
    text = BASE_CONFIG
    for row in normalize(outputs) if outputs else ():
        text += '\noutput ' + json.dumps(row['selector'], ensure_ascii=False) + ' {\n'
        if row['enabled']:
            text += (f'    mode "{row["mode"]}"\n    scale {row["scale"]}\n'
                     f'    transform "{display.TRANSFORMS[row["transform"]]}"\n'
                     f'    position x={row["x"]} y={row["y"]}\n')
        else:
            text += '    off\n'
        text += '}\n'
    return text


def _fragment(server, binary='', profile_digest='', layout_digest='', count=0):
    text = MARKER + '\n'
    if profile_digest:
        text += f'# profile={profile_digest} layout={layout_digest or "-"} outputs={count}\n'
    text += f'[General]\nDisplayServer={server}\n'
    if server == 'wayland':
        text += f'[Wayland]\nCompositorCommand={binary} --config {PROFILE}\n'
    return text


def _ownership(fragment, profile):
    """Accept precisely the two generated files, including the saved KDL digest."""
    if fragment is None:
        return False, profile is not None, '', 0
    match = re.fullmatch(re.escape(MARKER) +
                         r'\n(?:# profile=([0-9a-f]{64}) layout=(-|[0-9a-f]{64}) outputs=([0-9]{1,2})\n)?'
                         r'\[General\]\nDisplayServer=(x11|x11-user|wayland)\n'
                         r'(?:\[Wayland\]\nCompositorCommand=(/usr/(?:local/)?bin/niri) --config ' +
                         re.escape(PROFILE) + r'\n)?', fragment)
    if not match:
        return False, True, '', 0
    digest, layout, n, server, binary = match.groups()
    if ((profile is not None) != bool(digest) or (server == 'wayland') != bool(binary) or
        (server == 'wayland' and profile is None) or
        (digest and (_sha(profile) != digest or not profile.startswith(BASE_CONFIG)))):
        return False, True, '', 0
    return True, False, layout if layout and layout != '-' else '', int(n or 0)


def _is_executable(root, path):
    if not Path(path).is_absolute() or '..' in Path(path).parts:
        return False
    actual = root / path.lstrip('/')
    return actual.is_file() and os.access(actual, os.X_OK)


def _system_niri(root, path):
    if not _is_executable(root, path):
        return False
    if root != Path('/'):
        return True  # offline fixture uses an injected validation runner
    original = Path(path)
    target = original.resolve(strict=True)
    # The privileged validator must never execute a link to a private build
    # that the desktop user can replace after authorization.
    for item in {original, *original.parents, target, *target.parents}:
        status = item.stat()
        if status.st_uid != 0 or status.st_mode & 0o022:
            return False
    return True


def _wayland_prerequisites(root, sddm):
    binary = next((p for p in NIRI if _system_niri(root, p)), '')
    if not binary:
        return '', '未找到系统安装的 Niri。'
    locations = ('usr/lib/sddm', 'usr/libexec', 'usr/libexec/sddm', 'usr/lib/sddm/libexec',
                 'usr/lib/*-linux-gnu/sddm', 'usr/lib/*-linux-gnu/libexec', 'usr/lib64/sddm')
    if not any(p.is_file() and os.access(p, os.X_OK) for folder in locations
               for p in root.glob(folder + '/sddm-helper-start-wayland')):
        return binary, '当前 SDDM 缺少 Wayland 登录助手。'
    # Distributions may ship the Qt 5 and Qt 6 greeters separately. Inspect the
    # selected theme's QtVersion when its matching greeter is installed.
    qt_dirs = ['qt', 'qt5', 'qt6']
    if sddm['current'] in sddm['themes']:
        metadata = sddm['theme_dir'].rstrip('/') + '/' + sddm['current'] + '/metadata.desktop'
        version = boot._ini(boot._read(root, metadata)).get('SddmGreeterTheme', 'QtVersion', fallback='5')
        if version == '6' and _is_executable(root, '/usr/bin/sddm-greeter-qt6'):
            qt_dirs = ['qt6']
        elif version == '5' and _is_executable(root, '/usr/bin/sddm-greeter'):
            qt_dirs = ['qt', 'qt5']
    plugin_dirs = [f'{lib}/{qt}/plugins/platforms' for lib in ('usr/lib', 'usr/lib64', 'usr/lib/*-linux-gnu')
                   for qt in qt_dirs]
    if not any(p.is_file() for directory in plugin_dirs for name in ('libqwayland.so', 'libqwayland-generic.so')
               for p in root.glob(directory + '/' + name)):
        return binary, '登录主题所用的 Qt 缺少 Wayland 平台插件。'
    return binary, ''


def _layout_digest(rows):
    return _sha(json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(',', ':')))


def _state(root, runner):
    root = Path(root).resolve()
    info = boot.detect(root, runner, login_only=True)
    inputs = {path: boot._state(boot._system(root, path)) for path in set(info['inputs']) | {FRAGMENT, PROFILE}}
    text = {path: boot._read(root, path) if inputs[path] is not None else None for path in (PROFILE, FRAGMENT)}
    managed, occupied, digest, count = _ownership(text[FRAGMENT], text[PROFILE])
    if root == Path('/'):
        # The greeter reads this KDL later, outside this transaction. Its
        # contents and parent directories must stay under system ownership.
        for relative in (FRAGMENT, PROFILE):
            target = boot._system(root, relative)
            for item in (target, *target.parents):
                if item.exists():
                    status = item.stat()
                    if status.st_uid != 0 or status.st_mode & 0o022:
                        occupied = True
        if inputs[PROFILE] is not None and not inputs[PROFILE]['mode'] & 0o004:
            occupied = True

    # boot.detect enumerates SDDM's vendor dirs and local fragments in load order.
    # /etc/sddm.conf, the legacy monolithic file, is always read last.
    server = underlying = 'x11'
    compositor_command = ''
    x_server = '/usr/bin/X'
    late_server = late_compositor = None
    for path in dict.fromkeys(info['inputs']):
        if not (path.endswith('.conf') and 'sddm' in path):
            continue
        cfg = boot._ini(boot._read(root, path))
        value = cfg.get('General', 'DisplayServer', fallback=None)
        later = path == '/etc/sddm.conf' or (path.startswith('/etc/sddm.conf.d/') and path > FRAGMENT)
        if value is not None:
            server = value.strip().lower()
            if path != FRAGMENT:
                underlying = server
            if later:
                late_server = (server, path)
        if cfg.has_option('Wayland', 'CompositorCommand'):
            compositor_command = cfg.get('Wayland', 'CompositorCommand').strip()
            if later:
                late_compositor = (compositor_command, path)
        x_server = cfg.get('X11', 'ServerPath', fallback=x_server)
    binary, missing = _wayland_prerequisites(root, info['sddm'])
    common = ''
    if info['warnings']:
        common = '；'.join(info['warnings'])
    elif info['login_manager']['id'] != 'sddm':
        common = '仅适用于使用 SDDM 的系统。'
    elif occupied:
        common = '登录显示配置含有自定义改动，请先检查：' + FRAGMENT + '、' + PROFILE
    def server_conflict(requested):
        if late_server and late_server[0] != requested:
            return '优先级更高的 SDDM 配置：' + late_server[1]
        return ''
    compositor = ''
    if late_compositor and late_compositor[0] != binary + ' --config ' + PROFILE:
        compositor = '优先级更高的合成器配置：' + late_compositor[1]
    wayland = common or server_conflict('wayland') or compositor or missing
    x11 = common or server_conflict('x11-user' if underlying == 'x11-user' else 'x11')
    if not x11 and not _is_executable(root, x_server):
        x11 = '未找到 SDDM 配置的 X11 服务器。'
    active_profile = managed and server == 'wayland' and compositor_command in {niri + ' --config ' + PROFILE for niri in NIRI}
    summary = {'server': server, 'managed': managed, 'wayland_profile_active': active_profile, 'can_wayland': not wayland, 'can_x11': not x11,
               'can_restore': managed and not common, 'wayland_reason': wayland, 'x11_reason': x11,
               'conflict': common, 'sync_count': count, 'synced_layout_digest': digest or None,
               'session_layout_digest': None, 'sync_matches_session': None}
    summary['revision'] = _sha(json.dumps([summary, inputs, binary, underlying], sort_keys=True))
    return summary, inputs, text, binary, underlying


def inspect(root=Path('/'), runner=subprocess.run):
    from adws_sddm import localized_error
    state, *_ = _state(root, runner)
    for key in ('conflict', 'wayland_reason', 'x11_reason'):
        state[key] = localized_error(state[key])
    if Path(root) == Path('/') and state['wayland_profile_active'] and state['synced_layout_digest']:
        try:
            state['session_layout_digest'] = _layout_digest(capture_layout())
            state['sync_matches_session'] = state['session_layout_digest'] == state['synced_layout_digest']
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            pass
    return state


def plan(request, root, runner):
    root = Path(root).resolve()
    if not isinstance(request, dict) or set(request) != {'action', 'outputs', 'revision'}:
        raise ValueError('Invalid SDDM display request')
    action, outputs = request['action'], request['outputs']
    if action not in ('x11', 'wayland', 'restore', 'sync') or (action != 'sync' and outputs != []):
        raise ValueError('Invalid SDDM display action')
    state, inputs, old, binary, underlying = _state(root, runner)
    if state['revision'] != request['revision']:
        raise ValueError('登录配置已改变，请刷新后重试。')
    if action == 'sync' and state['server'] != 'wayland':
        raise ValueError('请先为 SDDM 启用 Wayland。')
    if not state['can_' + ('wayland' if action == 'sync' else action)]:
        reason = state['x11_reason'] if action == 'x11' else state['wayland_reason']
        raise ValueError(state['conflict'] or reason or '当前无法修改登录显示配置。')

    profile = old[PROFILE]
    digest, count = state['synced_layout_digest'] or '', state['sync_count']
    if action == 'restore':
        targets = [(FRAGMENT, None), (PROFILE, None)]
    else:
        server = ('x11-user' if underlying == 'x11-user' else 'x11') if action == 'x11' else 'wayland'
        if action == 'sync':
            rows = normalize(outputs)
            profile = render_profile(rows)
            digest, count = _layout_digest(rows), len(rows)
        if server == 'wayland':
            profile = profile or render_profile([])
            with tempfile.TemporaryDirectory() as folder:
                candidate = Path(folder) / 'greeter.kdl'
                candidate.write_text(profile)
                reply = runner([str(root / binary.lstrip('/')), 'validate', '-c', str(candidate)],
                               capture_output=True, text=True, timeout=10, env=dict(boot.SYSTEM_ENV))
                if reply.returncode:
                    raise ValueError('Niri 登录配置校验失败：' + (reply.stderr or reply.stdout)[-1500:])
        fragment = _fragment(server, binary, _sha(profile) if profile is not None else '', digest, count)
        # Install the profile before enabling Niri. Release the fragment first on restore.
        targets = [(PROFILE, profile), (FRAGMENT, fragment)]
    changes = [{'path': path, 'before': inputs[path], 'content': content}
               for path, content in targets if content != old[path]]
    return {'schema_version': boot.SCHEMA, 'root': str(root),
            'selection': {'login_theme': 'preserve', 'boot_theme': 'preserve', 'login_only': True,
                          'greeter_display': request}, 'changes': changes, 'inputs': inputs,
            'commands': [], 'artifacts': [], 'conflicts': [], 'activation': ['next_sddm_start']}


def _perform(request, root, runner):
    proposal = plan(request, root, runner)
    backup = root / boot.BACKUP_ROOT.relative_to('/') / uuid.uuid4().hex
    return boot.apply(proposal, backup, runner=runner)


def _change(action, snapshot, outputs):
    from adws_sddm import authorized_change
    return authorized_change(Path(__file__), {'action': action, 'outputs': outputs, 'revision': snapshot['revision']})


def apply(server, snapshot):
    if server not in ('wayland', 'x11'):
        raise ValueError('Invalid SDDM display server')
    return _change(server, snapshot, [])


def sync(snapshot):
    result = _change('sync', snapshot, capture_layout())
    from adws_sddm_reminder import mark_synced
    mark_synced()
    return result


def restore(snapshot):
    return _change('restore', snapshot, [])


if __name__ == '__main__':
    if sys.argv[1:] != ['--change'] or os.geteuid() != 0:
        raise SystemExit('The SDDM display helper requires administrator authorization.')
    try:
        data = sys.stdin.buffer.read(131073)
        if len(data) > 131072:
            raise ValueError('SDDM display request exceeds size limit')
        print(json.dumps(_perform(json.loads(data), Path('/'), subprocess.run)))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
