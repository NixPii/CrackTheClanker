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


def tap(key, flags=0, char="", hold=0.004):
    raw = char.encode("utf-16-le")
    for down in (True, False):
        event = services.CGEventCreateKeyboardEvent(None, key, down)
        services.CGEventSetFlags(event, flags)
        if raw:
            services.CGEventKeyboardSetUnicodeString(event, len(raw) // 2, raw)
        services.CGEventPost(0, event)
        time.sleep(hold)


def send(text, stop, pause):
    """stop names the keys to press first, such as "ctrl+c" or "escape escape", or is None."""
    stops = (stop or "").split()
    if unknown := set(stops) - {"ctrl+c", "escape"}:
        raise ValueError(f"can't press {', '.join(unknown)}")
    mac.check_permission()
    for i, name in enumerate(stops):
        if i:
            time.sleep(1.0)  # two quick presses of Escape make Claude Desktop rewind the conversation
        if name == "ctrl+c":
            key = mac.on_main_thread(lambda: key_for("c"))
            tap(8 if key is None else key, CONTROL_FLAG, hold=0.03)
        else:
            tap(ESCAPE, hold=0.03)
    if stops:
        time.sleep(pause)
    for char in text:
        tap(0, char=char)  # carries the character itself, so the layout is irrelevant
    time.sleep(0.1)  # or programs may take the text and Return for one paste
    tap(RETURN, hold=0.03)
    # Only a warning afterwards: permission limited to some programs, which macOS 27.3 introduced,
    # was reported to answer no here. Whether typing works then is unknown, and macOS never says so.
    # https://developer.apple.com/forums/thread/866283
    if not services.CGPreflightPostEventAccess():
        raise PermissionError(f"Perhaps not typed. {mac.NOT_ALLOWED}")
