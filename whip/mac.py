"""The macOS system calls whip needs, through ctypes."""

import ctypes
import os
import plistlib
import sys
import threading
from ctypes import c_bool, c_char_p, c_double, c_float, c_int, c_int16, c_long, c_uint32, c_ulong, c_void_p
from functools import lru_cache


def framework(name):
    return ctypes.CDLL(f"/System/Library/Frameworks/{name}.framework/{name}")


def declare(function, result, *arguments):
    function.restype, function.argtypes = result, arguments


cf, services, carbon = framework("CoreFoundation"), framework("ApplicationServices"), framework("Carbon")
framework("AppKit")
objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
declare(cf.CFRelease, None, c_void_p)


class Owned(c_void_p):
    """A Core Foundation object that is ours to release."""

    def __del__(self, release=cf.CFRelease):
        if self:
            release(self)


declare(cf.CFStringCreateWithCString, Owned, c_void_p, c_char_p, c_uint32)
declare(cf.CFPropertyListCreateData, Owned, c_void_p, c_void_p, c_long, c_ulong, c_void_p)
declare(cf.CFDataGetBytePtr, c_void_p, c_void_p)
declare(cf.CFDataGetLength, c_long, c_void_p)
declare(cf.CFArrayGetCount, c_long, c_void_p)
declare(cf.CFArrayGetValueAtIndex, c_void_p, c_void_p, c_long)
declare(cf.CFDictionaryCreate, Owned, c_void_p, c_void_p, c_void_p, c_long, c_void_p, c_void_p)
declare(services.CGWindowListCopyWindowInfo, Owned, c_uint32, c_uint32)
declare(services.CGPreflightPostEventAccess, c_bool)
declare(services.AXIsProcessTrusted, c_bool)
declare(services.AXIsProcessTrustedWithOptions, c_bool, c_void_p)
declare(services.AXUIElementCreateApplication, Owned, c_int)
declare(services.AXUIElementCreateSystemWide, Owned)
declare(services.AXUIElementSetMessagingTimeout, c_int, c_void_p, c_float)
declare(services.AXUIElementCopyAttributeValue, c_int, c_void_p, c_void_p, c_void_p)
declare(services.AXUIElementSetAttributeValue, c_int, c_void_p, c_void_p, c_void_p)
declare(services.AXUIElementPerformAction, c_int, c_void_p, c_void_p)
declare(services.AXValueGetValue, c_bool, c_void_p, c_uint32, c_void_p)
declare(objc.objc_getClass, c_void_p, c_char_p)
declare(objc.sel_registerName, c_void_p, c_char_p)
declare(system.dispatch_sync_f, None, c_void_p, c_void_p, c_void_p)
TRUE = c_void_p.in_dll(cf, "kCFBooleanTrue")


def message(target, selector, *arguments, types=(), result=c_void_p):
    """Send an Objective-C message to an object, or to a class given by name."""
    if isinstance(target, bytes):
        target = objc.objc_getClass(target)
    call = ctypes.CFUNCTYPE(result, c_void_p, c_void_p, *types)(("objc_msgSend", objc))
    return call(target, objc.sel_registerName(selector), *arguments)


@lru_cache(maxsize=None)
def string(text):
    return cf.CFStringCreateWithCString(None, text.encode(), 0x08000100)  # kCFStringEncodingUTF8


def on_main_thread(work):
    """Some calls end the program when made on any other thread. Needs a running event loop."""
    if threading.current_thread() is threading.main_thread():
        return work()
    result = []
    callback = ctypes.CFUNCTYPE(None, c_void_p)(lambda _: result.append(work()))
    system.dispatch_sync_f(ctypes.byref(ctypes.c_char.in_dll(system, "_dispatch_main_q")), None, callback)
    return result[0]


# Permission. The setting's name differs between versions of macOS; see the README.

WHO = "your terminal" if "TERM" in os.environ else "CrackTheClanker"
NOT_ALLOWED = f"Let {WHO} control the Mac in Settings > Privacy & Security"


def ask_permission():
    """Have macOS show its own question, if whip may not control other programs yet."""
    keys = (c_void_p * 1)(c_void_p.in_dll(services, "kAXTrustedCheckOptionPrompt").value)
    values = (c_void_p * 1)(TRUE.value)
    services.AXIsProcessTrustedWithOptions(cf.CFDictionaryCreate(
        None, keys, values, 1, ctypes.byref(c_void_p.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
        ctypes.byref(c_void_p.in_dll(cf, "kCFTypeDictionaryValueCallBacks"))))


def check_permission():
    if not services.AXIsProcessTrusted():
        raise PermissionError(NOT_ALLOWED)


# Windows

def window_list():
    """What the window server tells about each window on screen, topmost first."""
    found = services.CGWindowListCopyWindowInfo(1 | 16, 0)  # on screen, without the desktop
    data = found and cf.CFPropertyListCreateData(None, found, 200, 0, None)  # binary format
    if not data:
        raise OSError("macOS does not say which windows there are")
    return plistlib.loads(ctypes.string_at(cf.CFDataGetBytePtr(data), cf.CFDataGetLength(data)))


def bundle_id(pid):
    app = message(b"NSRunningApplication", b"runningApplicationWithProcessIdentifier:", pid, types=[c_int])
    name = message(message(app, b"bundleIdentifier"), b"UTF8String", result=c_char_p)
    return (name or b"").decode()


def front_pid():
    app = message(message(b"NSWorkspace", b"sharedWorkspace"), b"frontmostApplication")
    return message(app, b"processIdentifier", result=c_int)


def attribute(element, name, strict=False):
    """An Accessibility attribute, or null. strict raises TimeoutError if the program is too busy to answer."""
    value = Owned()
    error = services.AXUIElementCopyAttributeValue(element, string(name), ctypes.byref(value))
    if strict and error == -25204:  # kAXErrorCannotComplete
        raise TimeoutError("the program does not answer")
    return value


def frame(window, strict=False):
    """x, y, width and height of an Accessibility window, or None."""
    numbers = []
    for name, kind in (("AXPosition", 1), ("AXSize", 2)):  # kAXValueCGPointType, kAXValueCGSizeType
        value, pair = attribute(window, name, strict), (c_double * 2)()
        if not value or not services.AXValueGetValue(value, kind, pair):
            return None
        numbers += pair
    return numbers


def focused_frame(pid):
    """Where the focused window of a program is, or None. Raises TimeoutError if the program is too busy."""
    window = attribute(services.AXUIElementCreateApplication(pid), "AXFocusedWindow", strict=True)
    return frame(window, strict=True) if window else None


def raise_window(pid, matches):
    """Switch to the program, with the first of its windows whose frame matches on top."""
    app = services.AXUIElementCreateApplication(pid)
    windows = attribute(app, "AXWindows")
    for i in range(cf.CFArrayGetCount(windows) if windows else 0):
        window = cf.CFArrayGetValueAtIndex(windows, i)
        if matches(frame(window)):
            services.AXUIElementSetAttributeValue(window, string("AXMain"), TRUE)
            services.AXUIElementPerformAction(window, string("AXRaise"))
            break
    services.AXUIElementSetAttributeValue(app, string("AXFrontmost"), TRUE)


# Don't wait the default 6 seconds for each answer. On the system-wide element, this counts for all.
services.AXUIElementSetMessagingTimeout(services.AXUIElementCreateSystemWide(), 1.0)

# whip's own windows

if not getattr(sys, "frozen", False):
    # Python counts as an ordinary program, which macOS puts in front when Qt starts. This makes it one
    # without a Dock icon, like the packaged app, whose Info.plist says the same.
    message(message(message(b"NSBundle", b"mainBundle"), b"infoDictionary"), b"setObject:forKey:",
            string("1"), string("LSUIElement"), types=[c_void_p, c_void_p], result=None)
front_at_start = front_pid()


def hide_from_dock():
    message(message(b"NSApplication", b"sharedApplication"), b"setActivationPolicy:", 1, types=[c_long])


def float_above_all(view):
    """Keep the overlay over everything, full-screen programs too, and clicks on it from activating whip."""
    window = message(view, b"window")
    style = message(window, b"styleMask", result=c_ulong)
    message(window, b"setStyleMask:", style | 1 << 7, types=[c_ulong], result=None)  # nonactivating panel
    # Without this, macOS ignores a change to that style after the window was made. It is no public API.
    prevent = b"_setPreventsActivation:"
    if message(window, b"respondsToSelector:", objc.sel_registerName(prevent), types=[c_void_p], result=c_bool):
        message(window, prevent, True, types=[c_bool], result=None)
    # On every Space, not moved by Mission Control, skipped by Cmd+`, beside full-screen windows
    message(window, b"setCollectionBehavior:", 1 | 1 << 4 | 1 << 6 | 1 << 8, types=[c_ulong], result=None)
    message(window, b"setLevel:", 1000, types=[c_long], result=None)  # as a screen saver
    message(window, b"setIgnoresMouseEvents:", False, types=[c_bool], result=None)  # get clicks where transparent


def give_focus_back(pid):
    """Starting whip should not take the focus from the program in front, but if it did, undo that."""
    if front_pid() == os.getpid() != pid:
        print("whip took the focus, and gives it back", flush=True)
        raise_window(pid, lambda frame: False)


def on_reopen(action):
    """Call action when the app is opened while it is running: macOS then starts no second one."""
    def handler(*_):
        action()
        return 0

    on_reopen.handler = ctypes.CFUNCTYPE(c_int16, c_void_p, c_void_p, c_void_p)(handler)  # keep it alive
    declare(services.AEInstallEventHandler, c_int16, c_uint32, c_uint32, c_void_p, c_void_p, c_bool)
    services.AEInstallEventHandler(int.from_bytes(b"aevt", "big"), int.from_bytes(b"rapp", "big"),
                                   on_reopen.handler, None, False)
