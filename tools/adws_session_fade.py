"""A short, input-transparent, frame-clocked Niri session opening."""
import os
import sys


def main():
    import cairo
    import gi
    if os.environ.get('NIRI_SOCKET'):
        os.environ['GDK_BACKEND'] = 'wayland'
    gi.require_version('Gdk', '3.0')
    gi.require_version('Gtk', '3.0')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as Layer
    if not Gtk.init_check()[0] or not Layer.is_supported():
        return 1
    if not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
        return 0
    display = Gdk.Display.get_default()
    windows = []
    elapsed = [None]
    def draw(window, cr):
        clock = window.get_frame_clock()
        now = clock.get_frame_time() if clock else GLib.get_monotonic_time()
        if elapsed[0] is None:
            elapsed[0] = now
        progress = min(1.0, max(0.0, (now - elapsed[0]) / 780000))
        alpha = 1.0 - progress * progress * (3.0 - 2.0 * progress)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.065, 0.072, 0.10, alpha)
        cr.paint()
        return True

    def frame(window, clock):
        if elapsed[0] is not None and clock.get_frame_time() - elapsed[0] >= 780000:
            Gtk.main_quit()
            return False
        window.queue_draw()
        return True

    for i in range(display.get_n_monitors()):
        window = Gtk.Window()
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if not visual:
            return 1
        window.set_visual(visual)
        Layer.init_for_window(window)
        Layer.set_monitor(window, display.get_monitor(i))
        Layer.set_namespace(window, 'adws-session-reveal')
        Layer.set_layer(window, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(window, Layer.KeyboardMode.NONE)
        Layer.set_exclusive_zone(window, -1)
        for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT, Layer.Edge.TOP, Layer.Edge.BOTTOM):
            Layer.set_anchor(window, edge, True)
        window.connect('realize', lambda w: w.get_window().input_shape_combine_region(cairo.Region(), 0, 0))
        window.connect('draw', draw)
        window.add_tick_callback(frame)
        windows.append(window)
        window.show()
    if windows:
        GLib.timeout_add(2000, Gtk.main_quit)
        Gtk.main()
        for window in windows:
            window.destroy()
    return 0


if __name__ == '__main__':
    sys.exit(main())
