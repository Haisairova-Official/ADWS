#!/usr/bin/env python3
"""Exercise desktop modes through Settings on a private Niri desktop."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time

from PIL import Image, ImageChops

from check_rust_taskbar_wayland import ROOT, wait_for
from nested_niri_input import nested_input
sys.path.insert(0, str(ROOT / 'tools'))
from adws_desktop_groups_model import geometry, new_group

DESKTOP = ROOT / 'src/niri-desktop-layer/desktop-layer'
BACKGROUND = (79, 103, 120)


def choose_in_settings(mode):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import GLib
    from adws_system_settings import SystemSettingsWindow
    spec = importlib.util.spec_from_file_location('adws_config', ROOT / 'tools/adws-config.py')
    config = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = config
    spec.loader.exec_module(config)
    window = SystemSettingsWindow(config, tab='desktop')
    choice = window.desktop_mode_choice
    choice.set_active_id(mode)
    assert choice.get_active_id() == mode
    while GLib.MainContext.default().iteration(False):
        pass
    window.destroy()


def prepare(root, config):
    desktop = root / 'Desktop'
    desktop.mkdir()
    (desktop / '收件箱').mkdir()
    (desktop / '阅读清单.txt').write_text('reading fixture')
    group_folder = root / '项目资料'
    group_folder.mkdir()
    (group_folder / '会议记录.txt').write_text('meeting fixture')
    (group_folder / '素材').mkdir()
    group = new_group(group_folder)
    group.update(x=.82, y=.18, width=368, height=242, cells={'素材': [1, 0], '会议记录.txt': [0, 0]})
    (root / 'desktop-groups.json').write_text(json.dumps({
        'version': 1, 'default_monitor': 'primary', 'groups': [group]}))
    config.mkdir(parents=True, exist_ok=True)
    note = dict(instance='desktop-test-note', component='builtin:note', enabled=True, locked=True,
                width=226, height=140, x_percent=90, y_percent=94, settings={'text': '周一 · 整理项目资料'})
    (config / 'desktop-widgets.json').write_text(json.dumps({'version': 1, 'instances': [note]}))
    return desktop, group


def painted(shot, box):
    crop = shot.crop(box)
    clear = Image.new('RGB', crop.size, BACKGROUND)
    diff = ImageChops.difference(crop, clear).convert('L')
    return sum(diff.histogram()[7:]) > 120


def verify_avoidance(root, seat, desktop, group, output):
    """Drag a real card onto a launcher, locate the displaced icon and activate it."""
    icon = root / 'test-launcher.png'
    color = (33, 240, 161)
    Image.new('RGB', (48, 48), color).save(icon)
    activated = root / 'activated'
    launcher = desktop / '00-launch.desktop'
    launcher.write_text('[Desktop Entry]\nType=Application\nName=00 启动测试\n'
                        f'Icon={icon}\nExec=/usr/bin/touch "{activated}"\n')
    launcher.chmod(0o755)

    def find_icon():
        shot = seat.screen()
        mask = None
        for band, value in zip(shot.split(), color):
            matches = band.point(lambda pixel, wanted=value: 255 if abs(pixel - wanted) < 3 else 0)
            mask = matches if mask is None else ImageChops.multiply(mask, matches)
        bounds = mask.getbbox()
        if bounds and bounds[2] - bounds[0] > 12 and bounds[3] - bounds[1] > 12:
            return bounds

    width, height = seat.screen().size
    gx, gy, gw, gh = geometry(group, width, height)
    original = wait_for('original launcher icon', find_icon, 4)
    assert original[2] < gw and original[3] < gh
    # Drag by the header. The group's new rectangle covers the original icon.
    seat.move(gx + 70, gy + 18)
    seat.run('xdotool', 'mousedown', '1')
    seat.move(gx // 2 + 70, gy // 2 + 18)
    seat.move(70, 18)
    seat.run('xdotool', 'mouseup', '1')
    state = root / 'desktop-groups.json'

    def at_corner():
        current = json.loads(state.read_text())['groups'][0]
        x, y, w, h = geometry(current, width, height)
        if x < 10 and y < 10:
            return (x, y, x+w, y+h)

    card = wait_for('group moved over the original desktop icon', at_corner, 4)

    def displaced():
        bounds = find_icon()
        if bounds and (bounds[0] >= card[2] or bounds[1] >= card[3]):
            return bounds

    bounds = wait_for('launcher laid out outside moved card', displaced, 4)
    assert bounds != original
    seat.move((bounds[0]+bounds[2])//2, (bounds[1]+bounds[3])//2)
    seat.run('xdotool', 'click', '--repeat', '2', '--delay', '75', '1')
    wait_for('launch via displaced desktop icon', activated.is_file, 4)
    if output:
        seat.move(width//2, height-12)
        time.sleep(.1)
        seat.screen().save(output / 'mixed-avoidance.png')


def exercise(root, output):
    with nested_input(root) as seat:
        config = Path(seat.env['XDG_CONFIG_HOME']) / 'adws'
        desktop, group = prepare(root, config)
        seat.spawn('wallpaper', ['swaybg', '-c', '#4f6778'])
        wait_for('test wallpaper', lambda: seat.screen().getpixel((12, 12)) == BACKGROUND)
        width, height = seat.screen().size
        gx, gy, gw, gh = geometry(group, width, height)
        loose_box = (8, 8, 195, 145)
        group_box = (gx+5, gy+4, gx+gw-5, gy+gh-5)
        note_box = (width-213, height-118, width-86, height-45)
        seat.move(15, height-5)

        def start():
            child = seat.spawn('desktop', [str(DESKTOP), '--directory', str(desktop),
                                           '--state', str(root / 'layout.json')])
            wait_for('mapped desktop', lambda: 'niri-desktop-layer' in seat.layers())
            return child

        def snapshot(name, loose, grouped, widget=True):
            def probe():
                shot = seat.screen()
                expected = (loose, grouped, widget)
                if tuple(painted(shot, box) for box in (loose_box, group_box, note_box)) == expected:
                    return shot
            try:
                shot = wait_for(name, probe, 6)
            except RuntimeError:
                if output:
                    seat.screen().save(output / ('failed-' + name + '.png'))
                raise
            if output:
                shot.save(output / (name + '.png'))

        def set_mode(value):
            seat.run(sys.executable, str(Path(__file__).resolve()), '--choose-in-settings', value)
            assert json.loads((config / 'desktop.json').read_text())['mode'] == value
            wait_for('settings closed', lambda: not json.loads(seat.run('niri', 'msg', '-j', 'windows')))

        process = start()
        snapshot('workspace', False, True)
        # Open the desktop menu on empty space and choose the second radio row.
        seat.move(width // 3, height // 2)
        seat.run('xdotool', 'click', '3')
        seat.run('xdotool', 'key', '--delay', '90', 'Home', 'Down', 'Down', 'Down', 'Down',
                 'Right', 'Home', 'Down', 'Return')
        def icons_selected():
            pref = config / 'desktop.json'
            return pref.is_file() and json.loads(pref.read_text()).get('mode') == 'icons'
        wait_for('Icon mode from the desktop context menu', icons_selected, 5)
        snapshot('icons', True, False)
        set_mode('mixed')
        snapshot('mixed', True, True)
        seat.run(str(DESKTOP), '--toggle-widgets')
        snapshot('widgets-hidden', True, True, False)
        set_mode('workspace')
        snapshot('workspace-widgets-hidden', False, True, False)
        seat.run(str(DESKTOP), '--toggle-widgets')
        set_mode('icons')
        seat.run(str(DESKTOP), '--stop')
        process.wait(timeout=5)
        wait_for('desktop stopped', lambda: 'niri-desktop-layer' not in seat.layers())
        start()
        snapshot('icons-after-restart', True, False)
        set_mode('mixed')
        snapshot('mixed-restored', True, True)
        restored = json.loads((root / 'desktop-groups.json').read_text())['groups'][0]
        assert all(restored[key] == group[key] for key in ('id', 'directory', 'x', 'y', 'cells'))
        assert (desktop / '阅读清单.txt').read_text() == 'reading fixture'
        verify_avoidance(root, seat, desktop, group, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', type=Path)
    parser.add_argument('--choose-in-settings', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.choose_in_settings:
        choose_in_settings(args.choose_in_settings)
        return
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='adws-desktop-modes-') as scratch:
        exercise(Path(scratch), args.screenshots)
    print('PASS: grouped, ordinary and mixed desktops, independent widgets, retained layout and restart')


if __name__ == '__main__':
    main()
