"""Run the real SDDM Wayland helper and its test greeter on a private Xvfb seat."""
from contextlib import ExitStack
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from check_rust_taskbar_wayland import child_environment, wait_for

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from adws_sddm_display import render_profile
from adws_display import mode_string


def exercise(helper, greeter, theme=None):
    with tempfile.TemporaryDirectory(prefix='adws-sddm-test-') as directory, ExitStack() as stack:
        root = Path(directory)
        env = child_environment(root)
        env.update(QT_QPA_PLATFORM='wayland', QT_QUICK_BACKEND='software')
        def spawn(argv, *, read_address=False):
            log = stack.enter_context((root / (Path(argv[0]).name + '.log')).open('w+'))
            process = subprocess.Popen(argv, env=env, start_new_session=True,
                                       stdout=subprocess.PIPE if read_address else log, stderr=log)
            def stop():
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                if process.stdout:
                    process.stdout.close()
            stack.callback(stop)
            return process
        bus = spawn(['dbus-daemon', '--session', '--nofork', '--print-address=1'], read_address=True)
        env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().decode().strip()
        xvfb = spawn(['Xvfb', '-displayfd', '1', '-screen', '0', '1280x800x24', '-nolisten', 'tcp'],
                     read_address=True)
        env['DISPLAY'] = ':' + xvfb.stdout.readline().decode().strip()
        profile = root/'greeter.kdl'
        profile.write_text(render_profile([]))
        greeter_command = f'{greeter} --test-mode'
        if theme:
            if '"' in str(theme) or not theme.is_dir():
                raise ValueError('Expected an installed SDDM theme directory')
            greeter_command += f' --theme "{theme.resolve()}"'
        proc = spawn([helper, f'niri --config {profile}', greeter_command])
        def mapped():
            if proc.poll() is not None:
                raise RuntimeError((root/(Path(helper).name + '.log')).read_text()[-3000:])
            sock = next((root/'runtime').glob('niri.*.sock'), None)
            if sock:
                response = subprocess.run(['niri', 'msg', '-j', 'windows'], capture_output=True, timeout=3,
                                          env={**env, 'NIRI_SOCKET': str(sock)})
                if response.returncode == 0:
                    return next((win for win in json.loads(response.stdout)
                                 if 'sddm-greeter' in (win.get('app_id') or '').lower()), None)
        try:
            window = wait_for('SDDM greeter mapped on private Niri', mapped, 15)
        except Exception:
            print((root/(Path(helper).name + '.log')).read_text()[-4000:], file=sys.stderr)
            raise
        assert window['is_focused']
        session = {**env, 'NIRI_SOCKET': str(next((root/'runtime').glob('niri.*.sock')))}
        def outputs():
            return json.loads(subprocess.check_output(['niri', 'msg', '-j', 'outputs'], env=session, timeout=3))
        output, = outputs().values()
        mode = output['modes'][output['current_mode']]
        layout = [dict(selector=output['name'], enabled=True, scale=1.25, transform=0, x=0, y=0,
                       mode=mode_string(mode['width'], mode['height'], mode['refresh_rate']/1000))]
        profile.write_text(render_profile(layout))
        wait_for('greeter using the synced monitor scale',
                 lambda: outputs()[output['name']]['logical']['scale'] == 1.25)
        assert mapped()
        print('PASS: SDDM started its test greeter on private Niri and applied the synced 125% output scale.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--theme', type=Path)
    args = parser.parse_args()
    helper = next((str(p) for base in (Path('/usr/lib'), Path('/usr/libexec'), Path('/usr/lib64'))
                   if base.is_dir() for p in base.glob('**/sddm-helper-start-wayland') if os.access(p, os.X_OK)), None)
    greeter = shutil.which('sddm-greeter-qt6') or shutil.which('sddm-greeter')
    if not helper or not greeter or os.geteuid() == 0:
        raise SystemExit('Run as a normal user with SDDM and its Wayland helper installed.')
    exercise(helper, greeter, args.theme)
