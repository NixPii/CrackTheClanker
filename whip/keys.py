"""Type into the focused window, per platform. The keyboard layout never matters."""

import os
import sys
import time

from . import wl_keyboard
from .windows import run

TERMINALS = (
    "ghostty", "kitty", "alacritty", "wezterm", "foot", "konsole", "gnome-terminal",
    "ptyxis", "xterm", "urxvt", "tilix", "terminator", "st-256color", "terminal",
    "iterm", "warp", "windowsterminal", "consolewindowclass", "conhost", "cmd.exe",
    "powershell", "pwsh", "mintty", "hyper", "tabby", "conemu", "virtualconsoleclass",
    "cmder", "putty", "termius", "waveterm", "securecrt", "xshell",
)
WHOLE_NAMES = ("rio", "st")  # too short to look for inside other names
PAUSE = 0.35  # give the program time to handle Ctrl+C before typing


def is_terminal(name, added=()):
    """Whether a window name is a known terminal, or one the user added."""
    name = name.lower()
    if any(t in name for t in TERMINALS):
        return True
    # These must match a whole name, so that "st" does not include Steam.
    # "org.example.Term", "term Term" (X11) and "TermClass term.exe" (Windows) are all Term.
    parts = {name, *name.split()}
    parts |= {part.rsplit(".", 1)[-1] for part in parts} | {part.removesuffix(".exe") for part in parts}
    return any(a.lower() in parts for a in (*WHOLE_NAMES, *added))


class Backend:
    def prepare(self):
        pass


class MacOS(Backend):
    def prepare(self):
        from . import mac

        mac.ask_permission()

    def send(self, text, stop="ctrl+c"):
        from . import mac_type

        mac_type.send(text, stop, PAUSE)


class Windows(Backend):
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes, self.wintypes = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class MOUSEINPUT(ctypes.Structure):  # only here so the union has the right size
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", UNION)]

        self.INPUT, self.KEYBDINPUT, self.UNION = INPUT, KEYBDINPUT, UNION

    def _key(self, vk=0, scan=0, flags=0):
        if vk:
            scan = self.user32.MapVirtualKeyW(vk, 0)
        event = self.INPUT(1, self.UNION(ki=self.KEYBDINPUT(vk, scan, flags, 0, 0)))
        if self.user32.SendInput(1, self.ctypes.byref(event), self.ctypes.sizeof(event)) != 1:
            raise OSError("SendInput was blocked (is the terminal running as administrator?)")

    def _tap(self, vk=0, scan=0, flags=0, hold=0.0):
        self._key(vk, scan, flags)
        time.sleep(hold)
        self._key(vk, scan, flags | 2)  # KEYEVENTF_KEYUP

    def send(self, text):
        front = self.user32.GetForegroundWindow()
        # Some terminals (ConEmu, Tabby) miss keys that are pressed for no time at all.
        self._key(0x11)  # Ctrl down
        time.sleep(0.03)
        self._tap(0x43, hold=0.03)  # C
        time.sleep(0.03)
        self._key(0x11, flags=2)
        time.sleep(PAUSE)
        if self.user32.GetForegroundWindow() != front:
            raise OSError("another window came to the front, so the message was not typed")
        raw = text.encode("utf-16-le")
        for i in range(0, len(raw), 2):  # KEYEVENTF_UNICODE: independent of the layout
            self._tap(scan=int.from_bytes(raw[i:i + 2], "little"), flags=4)
            time.sleep(0.003)
        time.sleep(0.1)  # or programs may take the text and Enter for one paste
        self._tap(0x0D, hold=0.03)  # Enter


class X11(Backend):
    def send(self, text):
        run("xdotool", "key", "--clearmodifiers", "ctrl+c")
        time.sleep(PAUSE)
        run("xdotool", "type", "--clearmodifiers", "--", text)
        run("xdotool", "key", "Return")


class Wayland(Backend):
    def __init__(self):
        self.portal = None

    def prepare(self):
        """Ask for permission now, before the overlay covers the dialog."""
        if not wl_keyboard.supported():
            from .portal import Portal

            self.portal = Portal()
            self.portal.connect()

    def send(self, text):
        (self.portal or wl_keyboard).send(text, PAUSE)


def backend():
    if sys.platform == "darwin":
        return MacOS()
    if sys.platform == "win32":
        return Windows()
    if os.environ.get("WAYLAND_DISPLAY"):
        return Wayland()
    return X11()
