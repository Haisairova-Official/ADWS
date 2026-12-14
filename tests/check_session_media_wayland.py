"""Verify manual login animation playback and expiry on a private Wayland seat."""
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from check_rust_taskbar_wayland import ROOT, wait_for
from nested_niri_input import nested_input

sys.path.insert(0, str(ROOT / 'tools'))
from adws_session_media import validate_media


def check(root):
    gif = root / 'animation.gif'
    Image.new('RGB', (64, 64), 'red').save(
        gif, save_all=True, append_images=[Image.new('RGB', (64, 64), 'blue')],
        duration=700, loop=0)
    files = [gif]
    for extension, codec in (('mp4', 'libx264'), ('webm', 'libvpx')):
        path = root / ('film.' + extension)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=red:size=64x64:duration=1.4', '-c:v', codec,
                        '-pix_fmt', 'yuv420p', str(path)], check=True, timeout=12)
        files.append(path)

    with nested_input(root) as seat:
        seat.spawn('wallpaper', ['swaybg', '-c', '#183148'])
        background = (24, 49, 72)
        wait_for('wallpaper', lambda: seat.screen().getpixel((0, 0)) == background)
        def painted(color):
            image = seat.screen()
            w, h = image.size
            pixel = image.getpixel((w // 2, h // 2))
            return (max(abs(a-b) for a, b in zip(pixel, color)) < 8 and
                    image.getpixel((3, h // 2)) == background)
        for path in files:
            validate_media(path)
            child = seat.spawn(path.suffix[1:], [sys.executable, str(ROOT/'tools/adws_session_media.py'), str(path)])
            wait_for('login overlay', lambda: 'adws-session-reveal' in seat.layers(), 5)
            wait_for('red center and transparent side margins', lambda: painted((255, 0, 0)), 4)
            if path.suffix == '.gif':
                wait_for('GIF second frame', lambda: painted((0, 0, 255)), 3)
            assert child.wait(timeout=4) == 0
            wait_for('login overlay removed', lambda: 'adws-session-reveal' not in seat.layers())
            print('PASS', path.suffix, flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='adws-animation-check-') as folder:
        check(Path(folder))
