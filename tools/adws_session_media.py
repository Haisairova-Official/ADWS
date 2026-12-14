"""Play one silent, input-transparent login animation across the Niri outputs."""
from contextlib import contextmanager
from pathlib import Path
import os
import sys

from adws_i18n import tr

MAX_SECONDS = 15


def _file_type(path):
    suffix = path.suffix.lower()
    if not path.is_file() or suffix not in ('.gif', '.mp4', '.webm'):
        raise ValueError(tr('请选择本地 GIF、MP4 或 WebM 文件。'))
    with path.open('rb') as stream:
        header = stream.read(256)
    matches = {
        '.gif': header.startswith((b'GIF87a', b'GIF89a')),
        '.mp4': header[4:8] == b'ftyp',
        '.webm': header.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in header,
    }
    if not matches[suffix]:
        raise ValueError(tr('文件内容与动画格式不符。'))
    if suffix == '.gif':
        width = int.from_bytes(header[6:8], 'little')
        height = int.from_bytes(header[8:10], 'little')
        if not 0 < width * height <= 4096 * 4096:
            raise ValueError(tr('GIF 尺寸过大或格式无效。'))
    return suffix


@contextmanager
def gif_frames(path):
    from PIL import Image
    with Image.open(path) as image:
        if image.format != 'GIF':
            raise ValueError(tr('文件内容与动画格式不符。'))

        def frames():
            index = 0
            while True:
                try:
                    image.seek(index)
                except EOFError:
                    return
                except Image.DecompressionBombError as error:
                    raise ValueError(tr('GIF 尺寸过大或格式无效。')) from error
                if image.width * image.height > 4096 * 4096:
                    raise ValueError(tr('GIF 尺寸过大或格式无效。'))
                rgba = image.convert('RGBA')
                # Very short or unspecified GIF delays follow common browser playback.
                duration = image.info.get('duration') or 100
                yield rgba, (100 if duration < 20 else duration)
                index += 1
        yield frames()


@contextmanager
def video_frames(path):
    try:
        import gi
        for name in ('Gst', 'GstApp', 'GstVideo'):
            gi.require_version(name, '1.0')
        from gi.repository import Gst, GstApp, GstVideo
    except (ImportError, ValueError) as error:
        raise ValueError(tr('播放视频开屏动画需要 GStreamer 及其基础插件。')) from error
    Gst.init(None)
    play = Gst.ElementFactory.make('playbin')
    if play is None:
        raise ValueError(tr('播放视频开屏动画需要 GStreamer 及其基础插件。'))
    from gi.repository import GLib
    try:
        # A single decoder feeds all outputs. Keep only the latest presented frame.
        sink_bin = Gst.parse_bin_from_description(
            'videoconvert ! videoscale ! video/x-raw,format=RGBA,width=(int)[1,1920],'
            'height=(int)[1,1080],pixel-aspect-ratio=1/1 ! '
            'appsink name=frames sync=true max-buffers=1 drop=true', True)
    except GLib.Error as error:
        raise ValueError(tr('播放视频开屏动画需要 GStreamer 及其基础插件。')) from error
    sink = sink_bin.get_by_name('frames')
    play.props.uri = path.resolve().as_uri()
    play.props.flags = 1  # GstPlayFlags.VIDEO; do not open audio, text or visualization outputs.
    play.props.video_sink = sink_bin
    try:
        play.set_state(Gst.State.PAUSED)
        state, *_ = play.get_state(4 * Gst.SECOND)
        sample = sink.try_pull_preroll(0)
        if state != Gst.StateChangeReturn.SUCCESS or sample is None:
            raise ValueError(tr('无法解码此视频。请检查文件并安装对应的 GStreamer 视频解码器。'))
        yield Gst, GstVideo, play, sink, sample
    finally:
        play.set_state(Gst.State.NULL)


def validate_media(path):
    """Decode a real frame offscreen before adding a media file to the library."""
    path = Path(path)
    if _file_type(path) == '.gif':
        try:
            with gif_frames(path) as frames:
                next(frames)
        except (OSError, EOFError, StopIteration, SyntaxError) as error:
            raise ValueError(tr('无法读取 GIF 动画。')) from error
    else:
        with video_frames(path):
            pass


def play_media(path):
    import cairo
    import gi
    if os.environ.get('NIRI_SOCKET'):
        os.environ['GDK_BACKEND'] = 'wayland'
    gi.require_version('Gdk', '3.0')
    gi.require_version('Gtk', '3.0')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell as Layer
    if not Gtk.init_check()[0] or not Layer.is_supported():
        return 1
    if not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
        return 0
    display = Gdk.Display.get_default()
    monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
    if not monitors:
        return 1
    windows = []
    frame = None
    failed = False

    def show(rgba, width, height, stride):
        nonlocal frame
        frame = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgba), GdkPixbuf.Colorspace.RGB,
                                                True, 8, width, height, stride)
        for window in windows:
            window.queue_draw()

    def draw(window, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        width, height = window.get_allocated_width(), window.get_allocated_height()
        w, h = frame.get_width(), frame.get_height()
        ratio = min(width / w, height / h)
        cr.translate((width - w * ratio) / 2, (height - h * ratio) / 2)
        cr.scale(ratio, ratio)
        Gdk.cairo_set_source_pixbuf(cr, frame, 0, 0)
        cr.paint()
        return True

    def quit_loop(*_):
        Gtk.main_quit()
        return False

    def overlay(start):
        for monitor in monitors:
            window = Gtk.Window()
            window.set_visual(window.get_screen().get_rgba_visual())
            window.set_app_paintable(True)
            Layer.init_for_window(window)
            Layer.set_namespace(window, 'adws-session-reveal')
            Layer.set_layer(window, Layer.Layer.OVERLAY)
            Layer.set_monitor(window, monitor)
            Layer.set_keyboard_mode(window, Layer.KeyboardMode.NONE)
            Layer.set_exclusive_zone(window, -1)
            for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT, Layer.Edge.TOP, Layer.Edge.BOTTOM):
                Layer.set_anchor(window, edge, True)
            window.connect('realize', lambda w: w.get_window().input_shape_combine_region(cairo.Region(), 0, 0))
            window.connect('draw', draw)
            windows.append(window)
            window.show()
        GLib.timeout_add(MAX_SECONDS * 1000, quit_loop)
        try:
            start()
            Gtk.main()
        finally:
            for window in windows:
                window.destroy()
        return int(failed)

    if _file_type(path) == '.gif':
        with gif_frames(path) as frames:
            def gif_step():
                nonlocal failed
                try:
                    image, delay = next(frames)
                    show(image.tobytes(), image.width, image.height, image.width * 4)
                except StopIteration:
                    quit_loop()
                except (OSError, ValueError, SyntaxError):
                    failed = True
                    quit_loop()
                else:
                    GLib.timeout_add(delay, gif_step)
                return False
            image, delay = next(frames)
            show(image.tobytes(), image.width, image.height, image.width * 4)
            return overlay(lambda: GLib.timeout_add(delay, gif_step))

    with video_frames(path) as (Gst, GstVideo, play, sink, sample):
        def show_sample(value):
            layout = GstVideo.VideoInfo.new_from_caps(value.get_caps())
            buffer = value.get_buffer()
            show(buffer.extract_dup(0, buffer.get_size()), layout.width, layout.height, layout.stride[0])

        def tick(*_):
            value = sink.try_pull_sample(0)
            if value is not None:
                show_sample(value)
            return True

        def error_message(_bus, message):
            nonlocal failed
            failed = True
            print(message.parse_error()[0].message, file=sys.stderr)
            quit_loop()

        show_sample(sample)
        bus = play.get_bus()
        bus.add_signal_watch()
        try:
            bus.connect('message::eos', quit_loop)
            bus.connect('message::error', error_message)
            def start_video():
                windows[0].add_tick_callback(tick)
                play.set_state(Gst.State.PLAYING)
            return overlay(start_video)
        finally:
            bus.remove_signal_watch()


if __name__ == '__main__':
    try:
        if len(sys.argv) != 2:
            raise ValueError('Expected a path to a local animation file')
        sys.exit(play_media(Path(sys.argv[1])))
    except (OSError, ValueError, ImportError, EOFError, StopIteration, SyntaxError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
