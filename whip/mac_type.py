"""Type into the focused window on macOS."""

import ctypes
import time
from ctypes import c_bool, c_uint8, c_uint16, c_uint32, c_uint64, c_ulong, c_void_p

from . import mac
from .mac import carbon, cf, declare, services

RETURN, ESCAPE, CONTROL_FLAG = 36, 53, 1 << 18

declare(carbon.TISCopyCurrentKeyboardLayoutInputSource, mac.Owned)
declare(carbon.TISGetInputSourceProperty, c_void_p, c_void_p, c_void_p)
declare(carbon.LMGetKbdType, c_uint8)
declare(services.CGEventCreateKeyboardEvent, mac.Owned, c_void_p, c_uint16, c_bool)
declare(services.CGEventSetFlags, None, c_void_p, c_uint64)
declare(services.CGEventKeyboardSetUnicodeString, None, c_void_p, c_ulong, c_void_p)
declare(services.CGEventPost, None, c_uint32, c_void_p)


def key_for(wanted):
    """Key that types a character in the current layout, or None (e.g. Cyrillic). Main thread only."""
    source = carbon.TISCopyCurrentKeyboardLayoutInputSource()
    data = source and carbon.TISGetInputSourceProperty(
        source, c_void_p.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData"))
    if not data:
        return None
    layout = c_void_p(cf.CFDataGetBytePtr(data))
    for key in range(51):
        dead, length = c_uint32(0), c_ulong(0)
        chars = (c_uint16 * 4)()
        carbon.UCKeyTranslate(layout, c_uint16(key), c_uint16(3), c_uint32(0),
                              c_uint32(carbon.LMGetKbdType()), c_uint32(1),
                              ctypes.byref(dead), c_ulong(4), ctypes.byref(length), chars)
        if length.value == 1 and chars[0] == ord(wanted):
            return key
    return None


def tap(key, flags=0, char=""):
    raw = char.encode("utf-16-le")
    for down in (True, False):
        event = services.CGEventCreateKeyboardEvent(None, key, down)
        services.CGEventSetFlags(event, flags)
        if raw:
            services.CGEventKeyboardSetUnicodeString(event, len(raw) // 2, raw)
        services.CGEventPost(0, event)
        time.sleep(0.004)


def send(text, stop, pause):
    mac.check_permission()
    if stop == "ctrl+c":
        key = mac.on_main_thread(lambda: key_for("c"))
        tap(8 if key is None else key, CONTROL_FLAG)
    elif stop == "escape":
        tap(ESCAPE)
    if stop:
        time.sleep(pause)
    for char in text:
        tap(0, char=char)  # carries the character itself, so the layout is irrelevant
    tap(RETURN)
    if not services.CGPreflightPostEventAccess():
        # Since macOS 27.3 the permission can be limited in a way that may silently drop typing.
        raise PermissionError(f"Perhaps not typed. {mac.NOT_ALLOWED}")
