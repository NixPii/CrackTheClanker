"""Tray icon over D-Bus (StatusNotifierItem), since GTK 4 has none."""

import os

import cairo
from gi.repository import Gio, GLib

from . import core

ITEM_XML = """<node><interface name="org.kde.StatusNotifierItem">
<property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="IconName" type="s" access="read"/><property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/><property name="Menu" type="o" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
</interface></node>"""

MENU_XML = """<node><interface name="com.canonical.dbusmenu">
<property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
<property name="TextDirection" type="s" access="read"/><property name="IconThemePath" type="as" access="read"/>
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
<arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/>
<arg type="a(ia{sv})" direction="out"/></method>
<method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
<method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<method name="AboutToShowGroup"><arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/></method>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
</interface></node>"""

WATCHER = "org.kde.StatusNotifierWatcher"


def icon_pixmap(size=64):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for x1, y1, x2, y2, width, color in core.icon_lines(size):
        cr.set_source_rgba(*color)
        cr.set_line_width(width)
        cr.move_to(x1, y1)
        cr.line_to(x2, y2)
        cr.stroke()
    surface.flush()
    pixels = memoryview(surface.get_data()).cast("I")
    return size, size, b"".join(p.to_bytes(4, "big") for p in pixels)  # network byte order


class Tray:
    def __init__(self, on_click, items):
        self.on_click = on_click
        self.items = dict(enumerate(items, 1))  # see menu.py
        self.revision = 1
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        except GLib.Error:
            return  # no session bus, no tray; launching whip again still toggles it
        self.name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        item_props = {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", "whip"),
            "Title": GLib.Variant("s", "CrackTheClanker"),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", ""),
            "IconPixmap": GLib.Variant("a(iiay)", [icon_pixmap()]),
            "ItemIsMenu": GLib.Variant("b", False),
            "Menu": GLib.Variant("o", "/MenuBar"),
        }
        menu_props = {
            "Version": GLib.Variant("u", 3),
            "Status": GLib.Variant("s", "normal"),
            "TextDirection": GLib.Variant("s", "ltr"),
            "IconThemePath": GLib.Variant("as", []),
        }
        for path, xml, call, props in (("/StatusNotifierItem", ITEM_XML, self._item_call, item_props),
                                       ("/MenuBar", MENU_XML, self._menu_call, menu_props)):
            self.bus.register_object(
                path, Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], call,
                lambda _bus, _sender, _path, _iface, prop, props=props: props[prop], None)
        Gio.bus_own_name_on_connection(self.bus, self.name, Gio.BusNameOwnerFlags.NONE, None, None)
        # Also fires when the bar restarts, so the icon comes back.
        Gio.bus_watch_name_on_connection(
            self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE, lambda *_: self._register(), None)

    def _register(self):
        self.bus.call(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem",
                      GLib.Variant("(s)", (self.name,)), None, Gio.DBusCallFlags.NONE, -1, None, None)

    def _item_call(self, _bus, _sender, _path, _iface, method, _params, invocation):
        invocation.return_value(None)
        if method in ("Activate", "SecondaryActivate"):
            self.on_click()

    def _props(self, item):
        if item == 0:
            return {"children-display": GLib.Variant("s", "submenu")}
        item = self.items[item]
        if item is None:
            return {"type": GLib.Variant("s", "separator"), "visible": GLib.Variant("b", True)}
        props = {"label": GLib.Variant("s", item.label),
                 "enabled": GLib.Variant("b", True), "visible": GLib.Variant("b", True)}
        if item.checked:
            props["toggle-type"] = GLib.Variant("s", "radio" if item.radio else "checkmark")
            props["toggle-state"] = GLib.Variant("i", int(item.checked()))
        return props

    def _menu_call(self, _bus, _sender, _path, _iface, method, params, invocation):
        args = params.unpack()
        clicked = []
        reply = None
        if method == "GetLayout":
            children = []
            if args[0] == 0 and args[1] != 0:
                children = [GLib.Variant("(ia{sv}av)", (i, self._props(i), [])) for i in self.items]
            item = args[0] if args[0] in self.items else 0
            reply = GLib.Variant("(u(ia{sv}av))", (self.revision, (item, self._props(item), children)))
        elif method == "GetGroupProperties":
            wanted = [i for i in args[0] or (0, *self.items) if i == 0 or i in self.items]
            reply = GLib.Variant("(a(ia{sv}))", ([(i, self._props(i)) for i in wanted],))
        elif method == "GetProperty":
            props = self._props(args[0] if args[0] in self.items else 0)
            reply = GLib.Variant("(v)", (props.get(args[1], GLib.Variant("s", "")),))
        elif method == "Event":
            clicked = [args[0]] if args[1] == "clicked" else []
        elif method == "EventGroup":
            clicked = [event[0] for event in args[0] if event[1] == "clicked"]
            reply = GLib.Variant("(ai)", ([],))
        elif method == "AboutToShow":
            reply = GLib.Variant("(b)", (False,))
        elif method == "AboutToShowGroup":
            reply = GLib.Variant("(aiai)", ([], []))
        invocation.return_value(reply)
        for item in clicked:
            if self.items.get(item):
                self.items[item].action()
                self.revision += 1  # have the bar ask again for the check marks
                self.bus.emit_signal(None, "/MenuBar", "com.canonical.dbusmenu", "LayoutUpdated",
                                     GLib.Variant("(ui)", (self.revision, 0)))
