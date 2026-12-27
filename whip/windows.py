"""Find the window under the whip, and focus it, on each platform.

Each desktop has windows(), topmost first, in the coordinates the overlay draws in,
plus focused() and focus(). GNOME and KDE on Wayland reveal none of this.
"""

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class Window:
    id: Any
    name: str
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5).stdout.strip()


def ask(*cmd):
    return json.loads(run(*cmd))


def hit(windows, x, y):
    return next((w for w in windows if w.contains(x, y)), None)


class Niri:
    def _active(self):
        outputs = ask("niri", "msg", "--json", "outputs")
        return {w["id"]: outputs[w["output"]]["logical"]
                for w in ask("niri", "msg", "--json", "workspaces")
                if w["is_active"] and outputs.get(w["output"], {}).get("logical")}

    def windows(self):
        screens, found = self._active(), []
        for w in ask("niri", "msg", "--json", "windows"):
            layout = w.get("layout") or {}
            spot, screen = layout.get("tile_pos_in_workspace_view"), screens.get(w["workspace_id"])
            if not spot or not screen:
                continue
            offset, (width, height) = layout["window_offset_in_tile"], layout["window_size"]
            left, top = spot[0] + offset[0], spot[1] + offset[1]
            # Clip to its monitor: columns scrolled out of view reach past the edge.
            right, bottom = min(left + width, screen["width"]), min(top + height, screen["height"])
            left, top = max(left, 0), max(top, 0)
            stamp = w.get("focus_timestamp") or {}
            order = (w["is_floating"], w["is_focused"], stamp.get("secs", 0), stamp.get("nanos", 0))
            found.append((order, Window(w["id"], w.get("app_id") or "", screen["x"] + left, screen["y"] + top,
                                        right - left, bottom - top)))
        return [w for _, w in sorted(found, key=lambda pair: pair[0], reverse=True)]

    def focused(self):
        w = ask("niri", "msg", "--json", "focused-window")
        return w and Window(w["id"], w.get("app_id") or "")

    def focus(self, window):
        run("niri", "msg", "action", "focus-window", "--id", str(window.id))


class Sway:
    @staticmethod
    def _window(node):
        name = node.get("app_id") or (node.get("window_properties") or {}).get("class") or ""
        rect, inner = node["rect"], node.get("window_rect") or {}
        return Window(node["id"], name, rect["x"] + inner.get("x", 0), rect["y"] + inner.get("y", 0),
                      inner.get("width") or rect["width"], inner.get("height") or rect["height"])

    def _leaves(self, node, floating=False):
        children = node.get("nodes", []) + node.get("floating_nodes", [])
        if not children and node.get("pid"):
            yield floating, node
        for child in children:
            yield from self._leaves(child, floating or child.get("type") == "floating_con")

    def _tree(self):
        return list(self._leaves(ask("swaymsg", "-t", "get_tree")))

    def windows(self):
        shown = [pair for pair in self._tree() if pair[1].get("visible")]
        shown.sort(key=lambda pair: (pair[1].get("fullscreen_mode", 0), pair[0], pair[1]["focused"]), reverse=True)
        return [self._window(node) for _, node in shown]

    def focused(self):
        return next((self._window(node) for _, node in self._tree() if node["focused"]), None)

    def focus(self, window):
        run("swaymsg", f"[con_id={window.id}] focus")


class Hyprland:
    def windows(self):
        shown = {m["activeWorkspace"]["id"] for m in ask("hyprctl", "monitors", "-j")}
        shown |= {m["specialWorkspace"]["id"] for m in ask("hyprctl", "monitors", "-j")
                  if m.get("specialWorkspace", {}).get("name")}
        found = [w for w in ask("hyprctl", "clients", "-j")
                 if w["workspace"]["id"] in shown and w.get("mapped", True) and not w.get("hidden")]
        found.sort(key=lambda w: (not w.get("fullscreen"), not w["floating"], w.get("focusHistoryID", 0)))
        return [Window(w["address"], w["class"], *w["at"], *w["size"]) for w in found]

    def focused(self):
        w = ask("hyprctl", "activewindow", "-j")
        return Window(w["address"], w.get("class", "")) if w.get("address") else None

    def focus(self, window):
        run("hyprctl", "dispatch", "focuswindow", f"address:{window.id}")


class X11:
    def __init__(self):
        import ctypes

        self.c = c = ctypes
        try:
            self.x = c.CDLL("libX11.so.6")
        except OSError:
            self.x = c.CDLL(os.environ["WHIP_LIBX11"])
        x, ptr, ulong = self.x, c.c_void_p, c.c_ulong
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = ptr, [c.c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = ulong, [ptr]
        x.XInternAtom.restype, x.XInternAtom.argtypes = ulong, [ptr, c.c_char_p, c.c_int]
        x.XGetWindowProperty.argtypes = [ptr, ulong, ulong, c.c_long, c.c_long, c.c_int, ulong,
                                         ptr, ptr, ptr, ptr, ptr]
        x.XGetGeometry.argtypes = [ptr, ulong] + [ptr] * 7
        x.XTranslateCoordinates.argtypes = [ptr, ulong, ulong, c.c_int, c.c_int, ptr, ptr, ptr]
        x.XGetWindowAttributes.argtypes = [ptr, ulong, ptr]
        x.XFree.argtypes = x.XCloseDisplay.argtypes = [ptr]
        x.XSetErrorHandler.restype, x.XSetErrorHandler.argtypes = ptr, [ptr]
        # Windows can vanish while being looked at. By default Xlib would exit the program.
        self.handler = c.CFUNCTYPE(c.c_int, ptr, ptr)(lambda *_: 0)

    def _open(self):
        display = self.x.XOpenDisplay(None)
        if not display:
            raise OSError("cannot open the X display")
        return display

    def _property(self, d, window, name):
        c = self.c
        kind, form, count, left, data = c.c_ulong(), c.c_int(), c.c_ulong(), c.c_ulong(), c.c_void_p()
        self.x.XGetWindowProperty(d, window, self.x.XInternAtom(d, name, 0), 0, 4096, 0, 0, c.byref(kind),
                                  c.byref(form), c.byref(count), c.byref(left), c.byref(data))
        if not data.value:
            return b"" if form.value == 8 else []
        try:
            if form.value == 8:
                return c.string_at(data, count.value)
            return list(c.cast(data, c.POINTER(c.c_ulong))[:count.value]) if form.value == 32 else []
        finally:
            self.x.XFree(data)

    def _name(self, d, window):
        return (self._property(d, window, b"WM_CLASS") or b"").decode(errors="replace").replace("\0", " ").strip()

    def _session(self, work):
        d = self._open()
        previous = self.x.XSetErrorHandler(self.c.cast(self.handler, self.c.c_void_p))
        try:
            return work(d, self.x.XDefaultRootWindow(d))
        finally:
            self.x.XCloseDisplay(d)
            self.x.XSetErrorHandler(previous)

    def windows(self):
        c = self.c

        def work(d, root):
            stack = (self._property(d, root, b"_NET_CLIENT_LIST_STACKING")
                     or self._property(d, root, b"_NET_CLIENT_LIST"))
            hidden = self.x.XInternAtom(d, b"_NET_WM_STATE_HIDDEN", 0)
            desktop = self._property(d, root, b"_NET_CURRENT_DESKTOP")
            found = []
            for w in reversed(stack):
                on = self._property(d, w, b"_NET_WM_DESKTOP")
                if hidden in (self._property(d, w, b"_NET_WM_STATE") or []):
                    continue
                if desktop and on and on[0] & 0xFFFFFFFF not in (desktop[0], 0xFFFFFFFF):
                    continue
                other, x, y = c.c_ulong(), c.c_int(), c.c_int()
                width, height, border, depth = c.c_uint(), c.c_uint(), c.c_uint(), c.c_uint()
                if not self.x.XGetGeometry(d, w, c.byref(other), c.byref(x), c.byref(y), c.byref(width),
                                           c.byref(height), c.byref(border), c.byref(depth)):
                    continue
                self.x.XTranslateCoordinates(d, w, root, 0, 0, c.byref(x), c.byref(y), c.byref(other))
                found.append(Window(w, self._name(d, w), x.value, y.value, width.value, height.value))
            return found

        return self._session(work)

    def focused(self):
        def work(d, root):
            active = self._property(d, root, b"_NET_ACTIVE_WINDOW")
            return Window(active[0], self._name(d, active[0])) if active and active[0] else None

        return self._session(work)

    def focus(self, window):
        run("xdotool", "windowactivate", str(window.id))


class Windows:
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.c, self.w = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.dwmapi = ctypes.WinDLL("dwmapi")
        hwnd, dword = wintypes.HWND, wintypes.DWORD
        self.user32.GetForegroundWindow.restype = hwnd
        self.user32.GetClassNameW.argtypes = [hwnd, wintypes.LPWSTR, ctypes.c_int]
        self.user32.GetWindowThreadProcessId.argtypes = [hwnd, ctypes.POINTER(dword)]
        self.user32.GetWindowRect.argtypes = [hwnd, ctypes.POINTER(wintypes.RECT)]
        self.user32.SetForegroundWindow.argtypes = [hwnd]
        self.user32.IsWindowVisible.argtypes = self.user32.IsIconic.argtypes = [hwnd]
        self.user32.GetWindowLongW.argtypes = [hwnd, ctypes.c_int]
        self.user32.AttachThreadInput.argtypes = [dword, dword, wintypes.BOOL]
        self.callback = ctypes.WINFUNCTYPE(wintypes.BOOL, hwnd, wintypes.LPARAM)
        self.user32.EnumWindows.argtypes = [self.callback, wintypes.LPARAM]
        self.dwmapi.DwmGetWindowAttribute.argtypes = [hwnd, dword, ctypes.c_void_p, dword]
        self.kernel32.OpenProcess.restype = wintypes.HANDLE
        self.kernel32.OpenProcess.argtypes = [dword, wintypes.BOOL, dword]
        self.kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, dword, wintypes.LPWSTR, ctypes.POINTER(dword)]
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def _pid(self, hwnd):
        pid = self.w.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self.c.byref(pid))
        return pid.value

    def _name(self, hwnd):
        cls, path = self.c.create_unicode_buffer(256), self.c.create_unicode_buffer(1024)
        self.user32.GetClassNameW(hwnd, cls, 256)
        size = self.w.DWORD(1024)
        handle = self.kernel32.OpenProcess(0x1000, False, self._pid(hwnd))
        if handle:
            self.kernel32.QueryFullProcessImageNameW(handle, 0, path, self.c.byref(size))
            self.kernel32.CloseHandle(handle)
        return f"{cls.value} {os.path.basename(path.value)}"

    def windows(self):
        found = []

        def each(hwnd, _):  # called topmost first
            cloaked, rect = self.w.DWORD(), self.w.RECT()
            self.dwmapi.DwmGetWindowAttribute(hwnd, 14, self.c.byref(cloaked), 4)
            click_through = self.user32.GetWindowLongW(hwnd, -20) & 0x20  # such as a graphics driver's overlay
            if (self.user32.IsWindowVisible(hwnd) and not self.user32.IsIconic(hwnd) and not cloaked.value
                    and not click_through and self._pid(hwnd) != os.getpid()
                    and self.user32.GetWindowRect(hwnd, self.c.byref(rect)) and rect.right > rect.left):
                found.append(Window(hwnd, self._name(hwnd), rect.left, rect.top,
                                    rect.right - rect.left, rect.bottom - rect.top))
            return True

        self.user32.EnumWindows(self.callback(each), 0)
        return found

    def focused(self):
        hwnd = self.user32.GetForegroundWindow()
        return Window(hwnd, self._name(hwnd)) if hwnd else None

    def focus(self, window):
        # Windows only lets some programs do this: the one that made the last input event, so
        # make an empty one, and the thread that has the input focus.
        self.user32.mouse_event(1, 0, 0, 0, 0)
        mine = self.kernel32.GetCurrentThreadId()
        front = self.user32.GetWindowThreadProcessId(self.user32.GetForegroundWindow(), None)
        self.user32.AttachThreadInput(mine, front, True)
        try:
            self.user32.SetForegroundWindow(window.id)
        finally:
            self.user32.AttachThreadInput(mine, front, False)


class MacOS:
    """Windows are identified by (process, window number)."""

    def __init__(self):
        from . import mac

        self.mac = mac

    def windows(self):
        found = []
        for w in self.mac.window_list():
            pid, box = w["kCGWindowOwnerPID"], w["kCGWindowBounds"]
            # From normal windows (0) up to, but not including, the Dock (20) and the menu bar
            if 0 <= w["kCGWindowLayer"] < 20 and w.get("kCGWindowAlpha", 1) > 0 and pid != os.getpid():
                # The bundle id too, because macOS translates the names of its own programs.
                name = f"{w.get('kCGWindowOwnerName', '')} {self.mac.bundle_id(pid)}".strip()
                found.append(Window((pid, w["kCGWindowNumber"]), name, box["X"], box["Y"], box["Width"], box["Height"]))
        return found

    @staticmethod
    def _is_at(window, frame):
        spot = (window.x, window.y, window.width, window.height)
        return bool(frame) and all(abs(a - b) < 2 for a, b in zip(spot, frame))

    def focused(self):
        pid = self.mac.front_pid()
        try:
            frame = self.mac.focused_frame(pid)
        except TimeoutError:
            # The program is too busy to say. The window server isn't: take the program's topmost window.
            return next((w for w in self.windows() if w.id[0] == pid), None)
        return next((w for w in self.windows() if w.id[0] == pid and self._is_at(w, frame)), None)

    def focus(self, window):
        self.mac.check_permission()
        self.mac.raise_window(window.id[0], lambda frame: self._is_at(window, frame))


def desktop():
    """The window access for this desktop, or None where there is none."""
    if sys.platform == "darwin":
        return MacOS()
    if sys.platform == "win32":
        return Windows()
    if os.environ.get("WAYLAND_DISPLAY"):
        for variable, cls in (("NIRI_SOCKET", Niri), ("HYPRLAND_INSTANCE_SIGNATURE", Hyprland), ("SWAYSOCK", Sway)):
            if os.environ.get(variable):
                return cls()
        return None
    return X11()


def check_focus(desk, window):
    """The program may have quit, or something else come to the front, since switch_to."""
    end = time.monotonic() + 0.5
    while True:
        now = desk.focused()
        if now and now.id == window.id:
            return
        if time.monotonic() > end:
            break
        time.sleep(0.05)  # a busy program may not tell at once
    if now:
        raise OSError(f"{now.name} came to the front, so whip stopped typing")
    raise OSError("can't tell which window is in front, so whip stopped typing")


def switch_to(desk, window):
    """Focus a window and make sure it worked: typing into the wrong one is the worst outcome."""
    now = desk.focused()
    if now and now.id == window.id:
        return
    desk.focus(window)
    for _ in range(20):
        time.sleep(0.05)
        now = desk.focused()
        if now and now.id == window.id:
            time.sleep(0.1)  # let the program notice, too
            return
    raise OSError(f"could not switch to {window.name}")
