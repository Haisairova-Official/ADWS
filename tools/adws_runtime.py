"""Start and stop ADWS components without matching unrelated command lines."""
from adws_i18n import tr as _tr
from adws_waybar_compat import resolve_waybar
import argparse
import json
import os
from pathlib import Path
import signal
import re
import subprocess
import time
import sys

ROOT = Path(__file__).resolve().parent.parent


def matches(component, argv):
    if not argv:
        return False
    name = Path(argv[0]).name
    if component == "desktop":
        script = argv[1] if name.startswith("python") and len(argv) > 1 else argv[0]
        return Path(script).name == "desktop-layer" and "--preview" not in argv
    if name == "adws-taskbar":
        from adws_taskbar_backend import is_native_argv
        return is_native_argv(argv)
    if name != "waybar":
        return False
    for i, arg in enumerate(argv):
        value = argv[i + 1] if arg in ("-c", "--config") and i + 1 < len(argv) else arg.removeprefix("--config=") if arg.startswith("--config=") else ""
        if value and Path(value).name == "config-bottom.jsonc":
            return True
    return False


def protect_desktop_children(targets):
    """Migrate an already-running legacy unit before sending its main PID a signal.

    setsid() does not escape a systemd cgroup. Killing the whole unit can kill
    application helpers even if GIO has moved their main process to a scope.
    """
    unit = 'niri-desktop-layer.service'
    result = subprocess.run(['systemctl', '--user', 'show', unit,
                             '-p', 'MainPID', '-p', 'KillMode'],
                            capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError('Cannot inspect desktop service before stopping it: ' + result.stderr.strip())
    props = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if int(props.get('MainPID', '0')) not in targets or props.get('KillMode') == 'process':
        return
    folder = Path('/run/user') / str(os.getuid()) / 'systemd/user' / (unit + '.d')
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / '90-adws-preserve-applications.conf'
    path.write_text('[Service]\nKillMode=process\n', encoding='utf-8')
    result = subprocess.run(['systemctl', '--user', 'daemon-reload'],
                            capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError('Cannot protect launched applications: ' + result.stderr.strip())
    result = subprocess.run(['systemctl', '--user', 'show', unit, '-p', 'KillMode', '--value'],
                            capture_output=True, text=True, timeout=5)
    if result.returncode or result.stdout.strip() != 'process':
        raise RuntimeError('Desktop service still uses group termination; stop was cancelled.')


def pids(component):
    if component == "taskbar" and os.environ.get("ADWS_TASKBAR_PREVIEW") == "1":
        return []
    result = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            argv = (entry / 'cmdline').read_bytes().decode(errors='replace').rstrip('\0').split('\0')
            if matches(component, argv):
                result.append(int(entry.name))
        except OSError:
            continue
    return result




def taskbar_environment(environ=None, proc=Path('/proc')):
    """Use the current compositor's locale, not a terminal/tool's overrides.

    NIRI_SOCKET identifies the compositor PID even if several sessions exist.
    Only locale variables are copied; display and other launch settings stay intact.
    If the session cannot be identified/read, retain the caller's environment.
    """
    env = dict(os.environ if environ is None else environ)
    env.pop('GDK_BACKEND', None)
    match = re.fullmatch(r'niri\..+\.(\d+)\.sock', Path(env.get('NIRI_SOCKET', '')).name)
    if not match:
        return env
    entry = proc / match.group(1)
    try:
        if entry.stat().st_uid != os.getuid() or (entry / 'comm').read_text().strip() != 'niri':
            return env
        session = dict(item.split('=', 1) for item in
                       (entry / 'environ').read_bytes().decode(errors='replace').split('\0') if '=' in item)
    except OSError:
        return env
    def is_locale(key):
        return key in ('LANG', 'LANGUAGE') or key.startswith('LC_')
    if not any(session.get(key) for key in ('LANG', 'LC_ALL', 'LC_MESSAGES')):
        return env
    for key in list(env):
        if is_locale(key):
            del env[key]
    env.update((key, value) for key, value in session.items() if is_locale(key))
    return env


def start_taskbar(config, style):
    """Verify files and detect early exit; preserve startup errors in a log."""
    if os.environ.get("ADWS_TASKBAR_PREVIEW") == "1":
        from adws_native_taskbar import reload_preview
        return reload_preview()
    from adws_health import validate_waybar, state_home, waybar_capability_errors
    from adws_taskbar_backend import native_command, selected_backend, session_lock
    log = state_home() / 'adws/taskbar.log'
    env = taskbar_environment()
    try:
        with session_lock():
            if pids('taskbar'):
                return True, ''
            if selected_backend() == 'rust':
                command = native_command(config, style)
                env['ADWS_TASKBAR_BACKEND'] = 'rust'
                env['ADWS_TASKBAR_MANAGED'] = '1'
            else:
                errors = waybar_capability_errors() + validate_waybar(config, style)
                if errors:
                    return False, '\n'.join(errors)
                command = [resolve_waybar() or 'waybar', '-c', str(config), '-s', str(style)]
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open('ab') as output:
                output.write(b'\n--- ADWS taskbar start ---\n')
                output.flush()
                child = subprocess.Popen(command, env=env, start_new_session=True,
                                         stdout=output, stderr=output)
            time.sleep(.5)
            code = child.poll()
            if code is not None:
                return False, ''.join([_tr('任务栏启动失败（退出码 '), f'{code}', _tr('），日志：'), f'{log}'])
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return False, ''.join([_tr('任务栏启动失败：'), f'{error}', _tr('；日志：'), f'{log}'])
    return True, ''

def build_info():
    try:
        info = json.loads((ROOT / 'build-info.json').read_text(encoding='utf-8'))
        return info if isinstance(info, dict) else {}
    except (OSError, ValueError):
        return {}


def version_text(info):
    if info.get('display_name'):
        return info['display_name']
    if info.get('display_version'):
        return info['display_version']
    if info.get('release_label'):
        return f"{info.get('major_version', _tr('未知'))} {info['release_label']}"
    return f"Major {info.get('major_version', _tr('未知'))}    Minor：{info.get('minor_version', _tr('未知'))}"


def help_text(component=None):
    title = "ADWS — Akizuki's Desktop Workspace Solution"
    info = build_info()
    minor = info.get('minor_version', _tr('未知'))
    major = info.get('major_version', _tr('未知'))
    build_date = info.get('build_date', _tr('未知'))
    changes = info.get('changes', [])
    if not isinstance(changes, list):
        changes = []
    summary = '\n'.join(f'  · {_tr(entry)}' for entry in changes if isinstance(entry, str)) or _tr('  暂无更新摘要。')
    if component:
        commands = ""
        usage = ''.join(['adws ', f'{component}', _tr(' <选项>')])
    else:
        usage = _tr('adws <命令> [选项]')
        commands = _tr('全局选项：\n  -v                   仅显示版本\n  --status             同时查看桌面和任务栏状态\n  --uninstall          卸载 ADWS（默认取消，可选择保留配置）\n\n命令：\n  desktop              管理桌面图标和桌面右键菜单\n  taskbar              管理底部任务栏\n  config               打开设置（--tab desktop|taskbar|components）\n  check                检查组件与配置状态\n  install              安装配置和命令入口\n  autostart            桌面登录自启：on / off / status\n  layout               组件布局：show / render / apply / gui\n  mplg                 插件管理：init / build / add / list / run / validate\n  build-taskbar        编译并安装任务栏模块\n  restart              重启组件：desktop / taskbar\n  help                 显示此帮助\n\n')
    if component is None:
        from adws_i18n import chinese
        commands += ('  taskbar-backend [rust|waybar]   查看或选择正式底栏\n' if chinese() else
                     '  taskbar-backend [rust|waybar]   Show or select the installed bottom-bar host\n')
        commands += ('  build-taskbar-preview   构建独立试运行版及配套组件\n'
                     '  taskbar-preview         在独立 Niri 窗口试运行任务栏\n' if chinese() else
                     '  build-taskbar-preview   Build the native trial and its modules\n'
                     '  taskbar-preview         Try the native taskbar in a separate Niri window\n')
        commands += _tr('  niri-compat          可选 Niri 补丁：status / build / install / restore\n')
        commands += _tr('  setup                打开初始设置向导\n')
        commands = commands.replace("  -v", _tr("  -u, --update         检查 GitHub Release 更新，确认后安装\n      --preview        与 -u / --update 合用，检查 Beta 渠道\n") + "  -v", 1)
    if component is None:
        commands += _tr('依赖修复（操作前会询问）：\n  adws check --repair-waybar  检查 Waybar；安装/升级软件包或构建兼容版本\n  adws check --install-fonts  检测并补装 Nerd Fonts 图标字体（约 3 MB）\n  编译版 Waybar 使用用户专用目录；字体安装保留原来的正文字体。\n\n')
    if component in (None, 'desktop'):
        commands += '  adws desktop --mode [workspace|icons|mixed]\n'
    target = component or "desktop"
    commands += _tr('  sidebar              打开侧边栏小工具\n')
    commands += _tr('  start-menu           打开 ADWS 开始菜单\n\n')
    return ''.join([f'{title}', '\n', f'{_tr(info.get("help_version") or version_text(info))}', _tr('     构建日期：'), f'{build_date}', _tr('\n\n最新更新：\n'), f'{summary}', _tr('\n\n用法：'), f'{usage}', '\n\n', f'{commands}', _tr('组件选项（desktop / taskbar；每次选择一项）：\n  -s, --start           后台启动；已运行时不重复启动\n  -S, --stop            正常停止\n  -k, --kill            强制结束\n  -r, --restart         正常停止后重新启动\n  -d, --debug           在当前终端运行并输出日志；Ctrl+C 结束\n      --status          查询运行状态与 PID\n  -h, --help, -?        显示帮助\n\n日志级别（仅用于 --debug，默认 -4）：\n  -1 致命   -2 错误   -3 警告   -4 信息   -5 调试   -6 跟踪\n\n示例：\n  adws -s\n  adws -s '), f'{target}', '\n  adws ', f'{target}', ' -s\n  adws ', f'{target}', ' -d -6\n  adws ', f'{target}', _tr(' --status\n\n组件与选项可前后互换；省略组件时，启停、重启和状态查询同时作用于桌面和任务栏。\n调试须指定一个组件。启动成功不输出提示；失败时输出错误。\n调试模式先停止旧实例；结束后用 -s 恢复后台运行。\n停止 desktop 后桌面右键失效；--status 未运行时返回 1。\n\n我不知道 ADWS 含不含有超级牛力。\n')])


class HelpParser(argparse.ArgumentParser):
    def format_help(self):
        return help_text(self.component_help)


def moo(argv):
    if argv == ['moo']:
        print(_tr('这里应该有个彩蛋吗？'))
        return 0
    others = [arg for arg in argv if arg != 'moo']
    if len(argv) != 2 or argv.count('moo') != 1 or len(others) != 1:
        print(_tr('不，不是这样用的。'))
        return 0
    flag = others[0]
    if not flag.startswith('-v') or set(flag[1:]) != {'v'}:
        print(_tr('不，不是这样用的。'))
        return 0
    count = len(flag) - 1
    messages = (
        _tr('这个程序需要这样的彩蛋吗？'),
        _tr('这个程序我真没打算加入彩蛋。'),
        _tr('你真的有够无聊的。'),
        _tr('别玩了！做点更有意义的事去吧！'),
        _tr('我叫你停下。'),
        _tr('好吧，好吧。如果我给你彩蛋，你会满意吗？'),
    )
    if count <= len(messages):
        print(messages[count - 1], flush=True)
    if count == 7:
        try:
            subprocess.Popen(['xdg-open', 'https://www.bilibili.com/video/BV1GJ411x7h7'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            pass
    if count >= 8:
        print(_tr('喜欢吗？'))
    return 0

def main(argv=None, quiet=False):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "moo" in argv:
        return moo(argv)
    if len(argv) == 1 and argv[0].startswith('-v') and set(argv[0][1:]) == {'v'}:
        if argv[0] == '-v':
            info = build_info()
            print(version_text(info))
        else:
            print(_tr('不，不是这样用的。'))
        return 0
    parser = HelpParser(prog="adws", add_help=False)
    parser.component_help = next((arg for arg in argv if arg in ('desktop', 'taskbar')), None)
    parser.add_argument('-h', '--help', '-?', action='help')
    parser.add_argument('component', nargs='?', choices=('desktop', 'taskbar'))
    action = parser.add_mutually_exclusive_group(required=True)
    from adws_desktop_preferences import MODES
    action.add_argument('--mode', nargs='?', const='current', choices=('current', *MODES))
    action.add_argument('--start', '-s', action='store_true')
    action.add_argument('--stop', '-S', action='store_true')
    action.add_argument('--kill', '-k', action='store_true')
    action.add_argument('--debug', '-d', action='store_true', help=_tr('在当前终端运行并输出调试日志'))
    action.add_argument('--status', action='store_true', help=_tr('查询运行状态'))
    action.add_argument('--restart', '-r', action='store_true', help=_tr('正常停止后重新启动'))
    verbosity = parser.add_mutually_exclusive_group()
    for level in range(1, 7):
        verbosity.add_argument(f'-{level}', dest='log_level', action='store_const', const=level,
                               help=(_tr('致命'), _tr('错误'), _tr('警告'), _tr('信息（默认）'), _tr('调试'), _tr('跟踪'))[level - 1])
    args = parser.parse_args(argv)
    if args.log_level is not None and not args.debug:
        parser.error(_tr('-1 到 -6 仅用于 --debug/-d'))
    if args.mode is not None:
        if args.component != 'desktop':
            parser.error('Usage: adws desktop --mode [workspace|icons|mixed]')
        from adws_desktop_preferences import mode, save_mode
        if args.mode != 'current':
            try:
                save_mode(args.mode)
            except OSError as exc:
                parser.exit(1, str(exc) + '\n')
        print(mode())
        return 0
    if os.environ.get("ADWS_TASKBAR_PREVIEW") == "1" and args.component in (None, "taskbar"):
        if args.start or args.restart:
            from adws_native_taskbar import reload_preview
            ok, message = reload_preview()
            print(message)
            return 0 if ok else 1
        print("This preview is managed by its own window or foreground launcher.")
        return 0
    if args.component is None:
        if args.debug:
            parser.error(_tr('调试需要指定 desktop 或 taskbar，例如 adws -d desktop -6'))
        operation = next('--' + name for name in ('start', 'stop', 'kill', 'restart', 'status') if getattr(args, name))
        results = [main([component, operation], quiet=quiet) for component in ('desktop', 'taskbar')]
        return max(results)
    if (args.start or args.restart or args.debug) and os.environ.get('XDG_SESSION_TYPE', '').casefold() == 'x11':
        print(_tr('ADWS 桌面和任务栏需要 Wayland / Niri 会话；X11 下仍可使用 ADWS 系统设置。'), file=sys.stderr)
        return 1
    level = args.log_level or 4
    targets = pids(args.component)
    if args.status:
        print(f'{args.component}: ' + (_tr('运行中，PID: ') + ', '.join(map(str, targets)) if targets else _tr('未运行')))
        return 0 if targets else 1
    if args.debug or args.restart:
        env = taskbar_environment() if args.component == 'taskbar' else dict(os.environ)
        env.pop('GDK_BACKEND', None)
        if args.debug:
            env['PYTHONUNBUFFERED'] = '1'
            env['ADWS_LOG_LEVEL'] = str(level)
            env.pop('ADWS_PANEL_DEBUG', None)
            if args.component == 'desktop':
                command = [str(ROOT / 'src/niri-desktop-layer/desktop-layer'), '--debug', '--log-level', str(level)]
                options = {}
                for pid in targets:
                    try:
                        running = (Path('/proc') / str(pid) / 'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                        for flag in ('--state', '--config', '--directory', '--monitor'):
                            if flag in running:
                                options[flag] = running[running.index(flag) + 1]
                        break
                    except (OSError, ValueError, IndexError):
                        continue
                options.setdefault('--state', str(ROOT / 'src/niri-desktop-layer/state/layout.json'))
                for flag, value in options.items():
                    command.extend([flag, value])
            else:
                folder = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'waybar'
                config, style = folder / 'config-bottom.jsonc', folder / 'style-bottom.css'
                if not config.is_file() or not style.is_file():
                    parser.exit(1, _tr('缺少任务栏配置，请先运行 adws install。\n'))
                from adws_taskbar_backend import native_command, selected_backend
                try:
                    if selected_backend() == 'rust':
                        command = native_command(config, style)
                        env['ADWS_TASKBAR_BACKEND'] = 'rust'
                        env['ADWS_TASKBAR_MANAGED'] = '1'
                    else:
                        from adws_health import waybar_capability_errors
                        errors = waybar_capability_errors()
                        if errors: parser.exit(1, '\n'.join(errors)+'\n')
                        command = [resolve_waybar(), '-c', str(config), '-s', str(style), '-l', ('critical', 'error', 'warning', 'info', 'debug', 'trace')[level - 1]]
                except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                    parser.exit(1, str(error) + '\n')
                env['RUST_LOG'] = ('off', 'error', 'warn', 'info', 'debug', 'trace')[level - 1]
                if level >= 5:
                    env['ADWS_PANEL_DEBUG'] = '1'
        if targets:
            if main([args.component, '--stop'], quiet=True) != 0:
                return 1
        if args.restart:
            return main([args.component, '--start'])
        try:
            os.execvpe(command[0], command, env)
        except OSError as error:
            parser.exit(1, ''.join([_tr('调试启动失败：'), f'{error}', '\n']))
        return 0
    if args.start:
        from adws_oobe import launch
        from adws_wallpaper import launch_restore
        from adws_power_policy import launch as launch_power
        if targets:
            return 0
        if args.component == 'desktop':
            env = taskbar_environment()
            result = subprocess.call([str(ROOT / 'src/niri-desktop-layer/start-desktop-layer')], env=env, stdout=subprocess.DEVNULL)
            if result == 0:
                launch_restore()
                launch_power()
                launch(automatic=True)
            return result
        folder = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'waybar'
        config, style = folder / 'config-bottom.jsonc', folder / 'style-bottom.css'
        if not config.is_file() or not style.is_file():
            parser.exit(1, _tr('缺少任务栏配置，请先运行 adws install。\n'))
        ok, message = start_taskbar(config, style)
        if not ok:
            parser.exit(1, message + '\n')
        launch_restore()
        launch_power()
        launch(automatic=True)
        return 0
    if args.component == 'desktop' and targets:
        try:
            protect_desktop_children(targets)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            parser.exit(1, str(error) + '\n')
    for pid in targets:
        try:
            os.kill(pid, signal.SIGKILL if args.kill else signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 3
    while set(targets) & set(pids(args.component)):
        if time.monotonic() >= deadline:
            parser.exit(1, _tr('组件尚未退出，可使用 --kill / -k 强制结束。\n'))
        time.sleep(.05)
    if not quiet:
        print(_tr('组件已停止。') if targets else _tr('组件未运行。'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
