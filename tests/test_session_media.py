"""Check file imports without needing a compositor or a graphics device."""
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import adws_session_media as media


class MediaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_animated_gif_plays_once_and_preserves_frame_timing(self):
        path = self.root/'two frames.GIF'
        Image.new('RGB', (4, 3), 'red').save(
            path, save_all=True, append_images=[Image.new('RGB', (4, 3), 'blue')],
            duration=[70, 90], loop=0)
        media.validate_media(path)
        with media.gif_frames(path) as frames:
            self.assertEqual([(im.getpixel((0, 0)), ms) for im, ms in frames],
                             [((255, 0, 0, 255), 70), ((0, 0, 255, 255), 90)])

    def test_reject_truncated_and_disguised_files(self):
        for name, data in [('empty.GIF', b'GIF89a'), ('wrong.mp4', b'GIF89a'),
                           ('wrong.webm', b'not a movie'), ('other.avi', b'RIFF')]:
            with self.subTest(name=name):
                path = self.root/name
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    media.validate_media(path)


if __name__ == '__main__':
    unittest.main()
