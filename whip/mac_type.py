"""macOS typing, run as its own process: the layout lookup must be on a main thread."""

import ctypes
import ctypes.util
import sys
import time

RETURN, CONTROL_FLAG = 36, 1 << 18


def _framework(name):
    return ctypes.CDLL(ctypes.util.find_library(name))


def key_for(wanted):
    """Key that types a character in the current layout, or None (e.g. Cyrillic)."""
    carbon, cf = _framework("Carbon"), _framework("CoreFoundation")
    carbon.TISCopyCurrentKeyboardLayoutInputSource.restype = ctypes.c_void_p
    carbon.TISGetInputSourceProperty.restype = ctypes.c_void_p
    carbon.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    cf.CFDataGetBytePtr.restype = ctypes.c_void_p
    cf.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
    source = carbon.TISCopyCurrentKeyboardLayoutInputSource()
    data = source and carbon.TISGetInputSourceProperty(
        source, ctypes.c_void_p.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData"))
    if not data:
        return None
    layout = ctypes.c_void_p(cf.CFDataGetBytePtr(data))
    for key in range(51):
        dead, length = ctypes.c_uint32(0), ctypes.c_ulong(0)
        chars = (ctypes.c_uint16 * 4)()
        carbon.UCKeyTranslate(layout, ctypes.c_uint16(key), ctypes.c_uint16(3), ctypes.c_uint32(0),
                              ctypes.c_uint32(carbon.LMGetKbdType()), ctypes.c_uint32(1),
                              ctypes.byref(dead), ctypes.c_ulong(4), ctypes.byref(length), chars)
        if length.value == 1 and chars[0] == ord(wanted):
            return key
    return None


def main(text, pause):
    services = _framework("ApplicationServices")
    services.AXIsProcessTrusted.restype = ctypes.c_bool
    if not services.AXIsProcessTrusted():
        raise SystemExit("Allow this app under Privacy & Security > Accessibility")
    services.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    services.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    services.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    services.CGEventKeyboardSetUnicodeString.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    services.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    services.CFRelease.argtypes = [ctypes.c_void_p]

    def tap(key, flags=0, char=None):
        for down in (True, False):
            event = services.CGEventCreateKeyboardEvent(None, key, down)
            services.CGEventSetFlags(event, flags)
            if char:
                raw = char.encode("utf-16-le")
                units = (ctypes.c_uint16 * (len(raw) // 2)).from_buffer_copy(raw)
                services.CGEventKeyboardSetUnicodeString(event, len(units), units)
            services.CGEventPost(0, event)
            services.CFRelease(event)
            time.sleep(0.004)

    key = key_for("c")
    tap(8 if key is None else key, CONTROL_FLAG)
    time.sleep(pause)
    for char in text:
        tap(0, char=char)  # carries the character itself, so the layout is irrelevant
    tap(RETURN)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
