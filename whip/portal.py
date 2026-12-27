"""Type through the desktop's RemoteDesktop portal, for GNOME and KDE on Wayland.

The desktop asks the user once, then remembers. Keys are sent as characters (keysyms),
so the keyboard layout does not matter.
"""

import os
import time

from . import store

BUS = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
REMOTE = "org.freedesktop.portal.RemoteDesktop"
CONTROL_L, SHIFT_L, RETURN, ESCAPE, F6 = 0xFFE3, 0xFFE1, 0xFF0D, 0xFF1B, 0xFFC3


def keysym(char):
    code = ord(char)
    return code if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF else 0x01000000 + code


class Portal:
    def __init__(self):
        from gi.repository import Gio, GLib

        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.session = None
        self.count = 0
        self.token_file = store.folder() / "portal-token"

    def _call(self, method, signature, *args):
        return self.bus.call_sync(BUS, PATH, REMOTE, method, self.GLib.Variant(signature, args),
                                  None, self.Gio.DBusCallFlags.NONE, 10000, None).unpack()

    def _request(self, method, signature, *args, options=None, timeout=20):
        """Call a portal method and wait for its Response signal."""
        GLib, Variant = self.GLib, self.GLib.Variant
        self.count += 1
        token = f"whip{os.getpid()}_{self.count}"
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        answer = []
        context = GLib.MainContext.new()  # private, so this works from any thread
        context.push_thread_default()
        try:
            watch = self.bus.signal_subscribe(
                BUS, "org.freedesktop.portal.Request", "Response", f"{PATH}/request/{sender}/{token}",
                None, self.Gio.DBusSignalFlags.NONE, lambda *event: answer.append(event[5].unpack()))
            try:
                self._call(method, signature, *args, {**(options or {}), "handle_token": Variant("s", token)})
                deadline = time.monotonic() + timeout
                while not answer and time.monotonic() < deadline:
                    if not context.iteration(False):
                        time.sleep(0.02)
            finally:
                self.bus.signal_unsubscribe(watch)
        finally:
            context.pop_thread_default()
        if not answer:
            raise OSError("the desktop did not answer the keyboard permission request")
        code, results = answer[0]
        if code:
            raise OSError("permission to type was refused")
        return results

    def connect(self):
        """Get permission to type. Shows the desktop's dialog the first time."""
        Variant = self.GLib.Variant
        session = self._request("CreateSession", "(a{sv})", options={
            "session_handle_token": Variant("s", f"whip{os.getpid()}_{self.count}")})["session_handle"]
        options = {"types": Variant("u", 1), "persist_mode": Variant("u", 2)}  # keyboard; until revoked
        if self.token_file.exists():
            options["restore_token"] = Variant("s", self.token_file.read_text(errors="replace").strip())
        try:
            self._request("SelectDevices", "(oa{sv})", session, options=options)
        except self.GLib.Error:
            if options.pop("restore_token", None) is None:
                raise
            self._request("SelectDevices", "(oa{sv})", session, options=options)  # the token was damaged: ask again
        results = self._request("Start", "(osa{sv})", session, "", timeout=120)
        if not results.get("devices", 0) & 1:
            raise OSError("permission to type was refused")
        if token := results.get("restore_token"):
            self.token_file.touch(mode=0o600)
            self.token_file.write_text(token)
        self.session = session

    def _key(self, sym, pressed):
        self._call("NotifyKeyboardKeysym", "(oa{sv}iu)", self.session, {}, sym, int(pressed))
        time.sleep(0.004)

    def _tap(self, sym):
        self._key(sym, True)
        self._key(sym, False)

    def send(self, text, stop, check):
        for key, pause in stop:
            try:
                self._press(key)
            except self.GLib.Error:  # the desktop ended the session, e.g. after a screen lock
                self.connect()
                check()  # the user may have taken a while to answer
                self._press(key)
            time.sleep(pause)
            check()
        for char in text:
            self._tap(keysym(char))
        check()
        self._tap(RETURN)

    def _press(self, key):
        if key == "escape":
            return self._tap(ESCAPE)
        modifier, sym = (CONTROL_L, ord("c")) if key == "ctrl+c" else (SHIFT_L, F6)
        self._key(modifier, True)
        try:
            self._tap(sym)
        finally:
            self._key(modifier, False)
