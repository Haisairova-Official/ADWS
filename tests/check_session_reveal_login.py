"""Confirm Niri itself starts the manually chosen animation at login."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from PIL import Image

from check_rust_taskbar_wayland import ROOT, wait_for
from nested_niri_input import nested_input

sys.path.insert(0, str(ROOT / 'tools'))
import adws_reveal_library as library
import adws_session_reveal as reveal


def exercise(root, media):
    config = root / 'config.kdl'
    original = 'hotkey-overlay { skip-at-startup; }\n'
    config.write_text(original)
    with patch.dict(os.environ, XDG_DATA_HOME=str(root / '.local/share')):
        if media:
            asset = root / '动画 示例.gif'
            frames = [Image.new('RGB', (64, 48), color) for color in ('red', 'green')]
            frames[0].save(asset, save_all=True, append_images=frames[1:], duration=1200, loop=0)
            key = library.add_media('片头', asset)
            asset.unlink()
        else:
            program = root / '动画 程序'
            program.write_text(
                '#!/usr/bin/env python3\nimport json, os, sys\n'
                'from pathlib import Path\n'
                'Path("started.json").write_text(json.dumps([sys.argv[1:], os.environ["NIRI_SOCKET"]]))\n')
            program.chmod(0o700)
            key = library.add_program('外部程序', program, '"屏幕 A" 第二项')
        reveal.apply(key, reveal.inspect(config), config)
        assert not (root / 'started.json').exists()
        with nested_input(root, config=config) as seat:
            if media:
                def animation_visible():
                    if 'adws-session-reveal' in seat.layers():
                        shot = seat.screen()
                        pixel = shot.getpixel((shot.width // 2, shot.height // 2))
                        return pixel[0] > 200 or pixel[1] > 100
                wait_for('imported animation pixels at Niri startup', animation_visible)
                wait_for('animation to relinquish all overlay surfaces',
                         lambda: 'adws-session-reveal' not in seat.layers())
            else:
                receipt = root / 'started.json'
                wait_for('custom login program', lambda: receipt.is_file() and receipt.stat().st_size)
                argv, socket = json.loads(receipt.read_text())
                assert argv == ['屏幕 A', '第二项'] and socket == seat.env['NIRI_SOCKET']
        reveal.apply('system', reveal.inspect(config), config)
        reveal.remove_custom(key, path=config)
        assert config.read_text() == original


if __name__ == '__main__':
    for media in (False, True):
        with tempfile.TemporaryDirectory(prefix='adws-reveal-login-') as directory:
            exercise(Path(directory), media)
    print('PASS: Niri launched the registered program and rendered imported media on login.')
