"""Wayland overlay: one GTK 4 layer-shell surface per monitor, never taking keyboard focus."""

import ctypes
import os
import signal

# Must be loaded before GTK pulls in libwayland-client.
ctypes.CDLL(os.environ.get("WHIP_LAYER_SHELL", "libgtk4-layer-shell.so.0"))

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
import cairo
from gi.repository import Gdk, GLib, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from . import menu
from .tray_linux import Tray


class Overlay:
    def __init__(self, app):
        self.app = app
        app.ui = self
        self.loop = GLib.MainLoop()
        self.windows = []
        self.pointer = None
        self.floor = 0
        self.timer = 0

    def show(self):
        self.pointer = None
        self.floor = 0
        for monitor in Gdk.Display.get_default().get_monitors():
            self.floor = max(self.floor, monitor.get_geometry().y + monitor.get_geometry().height)
            self.windows.append(self._window(monitor))
        self.last = GLib.get_monotonic_time()
        self.timer = GLib.timeout_add(8, self._frame)

    def hide(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        for window in self.windows:
            window.destroy()
        self.windows = []

    def quit(self):
        self.loop.quit()

    def _window(self, monitor):
        window = Gtk.Window()
        window.add_css_class("whip")
        LayerShell.init_for_window(window)
        LayerShell.set_namespace(window, "whip")
        LayerShell.set_monitor(window, monitor)
        LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
        LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(window, -1)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(window, edge, True)
        window.set_cursor(Gdk.Cursor.new_from_name("none"))

        # The whip lives in desktop coordinates, so it can cross monitors.
        left, top = monitor.get_geometry().x, monitor.get_geometry().y

        def moved(_controller, x, y):
            self.pointer = (left + x, top + y)

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", moved)
        motion.connect("motion", moved)
        window.add_controller(motion)
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", lambda *_: self.app.drop())
        window.add_controller(click)

        area = Gtk.DrawingArea()
        area.set_draw_func(lambda _area, cr, _w, _h: self._draw(cr, left, top))
        window.set_child(area)
        window.present()
        return window

    def _frame(self):
        now = GLib.get_monotonic_time()
        elapsed, self.last = (now - self.last) / 1e6, now
        if self.pointer:
            self.app.frame(*self.pointer, elapsed, self.floor)
            for window in self.windows:
                window.get_child().queue_draw()
        return self.app.out

    def _draw(self, cr, left, top):
        cr.translate(-left, -top)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for x1, y1, x2, y2, width, color in self.app.whip.lines():
            cr.set_source_rgba(*color)
            cr.set_line_width(width)
            cr.move_to(x1, y1)
            cr.line_to(x2, y2)
            cr.stroke()
        cr.select_font_face("sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        for text, x, y, size, color in self.app.whip.labels():
            cr.set_font_size(size)
            cr.move_to(x - cr.text_extents(text).width / 2, y)
            cr.text_path(text)
            cr.set_source_rgba(0, 0, 0, color[3])
            cr.set_line_width(size / 6)
            cr.stroke_preserve()
            cr.set_source_rgba(*color)
            cr.fill()


def run(app):
    if not Gtk.init_check() or not LayerShell.is_supported():
        raise OSError("this compositor has no layer-shell support")
    css = Gtk.CssProvider()
    css.load_from_data(b"window.whip { background: transparent; }")
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    overlay = Overlay(app)
    tray = Tray(app.toggle, menu.build(app))  # noqa: F841 (kept alive)

    def control(*_):
        app.read_control()
        return True

    GLib.io_add_watch(app.control.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, control)
    for number in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, overlay.quit)
    app.started()
    overlay.loop.run()
    overlay.hide()
    Gdk.Display.get_default().sync()
