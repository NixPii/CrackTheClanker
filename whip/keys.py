"""Type into the focused window, per platform. The keyboard layout never matters."""

import os
import re
import sys
import time

from . import wl_keyboard
from .windows import run

# Names are looked for at the end of a word: "xterm" is in "MobaXterm.exe", but not in "xterminate".
TERMINALS = (
    "ghostty", "kitty", "alacritty", "wezterm", "konsole", "gnome-terminal",
    "ptyxis", "xterm", "urxvt", "tilix", "terminator", "st-256color", "terminal",
    "iterm", "windowsterminal", "consolewindowclass", "conhost", "cmd.exe",
    "powershell", "pwsh", "mintty", "tabby", "conemu", "virtualconsoleclass",
    "org.gnome.console", "kgx", "yakuake", "guake", "cosmicterm",
    "cmder", "putty", "termius", "waveterm", "securecrt", "xshell",
)
WHOLE_NAMES = ("rio", "st", "foot", "footclient", "hyper", "warp")  # too common inside other names
# Dedicated AI apps, by the last word of the window name: the program on Windows, the bundle on
# macOS, the app_id or class on Linux. Code editors are left out, as the message could end up in
# a file, and so are browsers.
AI_APPS = (
    "claude.exe", "com.anthropic.claudefordesktop", "com.anthropic.claude",
    "chatgpt.exe", "com.openai.codex", "chatgpt",
)
PAUSE = 0.35  # give the program time to stop before typing
# The apps want Escape twice. If it comes twice within 0.8 s while Claude is idle, it rewinds the chat.
AGAIN = 1.0


def is_terminal(name, added=()):
    """Whether a window name is a known terminal, or one the user added."""
    name = name.lower()
    if "cloudflare warp" in name:  # a VPN
        return False
    if any(re.search(re.escape(t) + "(?![a-z_])", name) for t in TERMINALS):
        return True
    # These must match a whole name, so that "st" does not include Steam.
    # "org.example.Term", "term Term" (X11) and "TermClass term.exe" (Windows) are all Term.
    parts = {name, *name.split()}
    parts |= {part.rsplit(".", 1)[-1] for part in parts} | {part.removesuffix(".exe") for part in parts}
    return any(a.lower() in parts for a in (*WHOLE_NAMES, *added))


def is_ai_app(name):
    # Claude Code started without a terminal has a console window that belongs to claude.exe.
    return not is_terminal(name) and name.lower().rpartition(" ")[2] in AI_APPS


def stop_for(name):
    """How to interrupt what runs in a window."""
    if not is_ai_app(name):
        return "ctrl+c"
    # Claude can have a file open next to the chat, and would write the message into it. Shift+F6
    # takes the cursor out of the file, but not out of Claude's terminal.
    return "escape escape shift+f6" if "claude" in name.lower() else "escape escape"


def stop_keys(stop):
    """The keys to press, each with the time to wait after it. None presses nothing."""
    keys = (stop or "").split()
    if not {"ctrl+c", "escape", "shift+f6"}.issuperset(keys):
        raise ValueError(f"whip can't press {stop!r}")
    return [(key, AGAIN if keys[i:i + 2] == ["escape", "escape"] else PAUSE) for i, key in enumerate(keys)]


class Backend:
    def prepare(self):
        pass

    def send(self, text, stop="ctrl+c", check=lambda: None):
        """Interrupt, then type the text and Enter. check raises an error if the focus has moved."""
        raise NotImplementedError


class MacOS(Backend):
    def prepare(self):
        from . import mac

        mac.ask_permission()

    def send(self, text, stop="ctrl+c", check=lambda: None):
        from . import mac_type

        mac_type.send(text, stop_keys(stop), check)


class Windows(Backend):
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes, self.wintypes = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        self.user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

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

    def _check_allowed(self):
        """Windows drops keys for a program with more rights, without an error. Messages do get one."""
        front = self.user32.GetForegroundWindow()
        harmless = self.user32.RegisterWindowMessageW("whip")  # no program knows it
        if front and not self.user32.PostMessageW(front, harmless, 0, 0) and self.ctypes.get_last_error() == 5:
            raise OSError("That runs as administrator, so it ignores whip")

    def _key(self, vk=0, scan=0, flags=0):
        if vk:
            scan = self.user32.MapVirtualKeyW(vk, 0)
        event = self.INPUT(1, self.UNION(ki=self.KEYBDINPUT(vk, scan, flags, 0, 0)))
        if self.user32.SendInput(1, self.ctypes.byref(event), self.ctypes.sizeof(event)) != 1:
            raise OSError("SendInput was blocked")

    def _tap(self, vk=0, scan=0, flags=0, hold=0.0):
        self._key(vk, scan, flags)
        time.sleep(hold)
        self._key(vk, scan, flags | 2)  # KEYEVENTF_KEYUP

    def send(self, text, stop="ctrl+c", check=lambda: None):
        self._check_allowed()
        # Some terminals (ConEmu, Tabby) miss keys that are pressed for no time at all.
        for key, pause in stop_keys(stop):
            if key == "escape":
                self._tap(0x1B, hold=0.03)
            else:
                modifier, vk = (0x11, 0x43) if key == "ctrl+c" else (0x10, 0x75)
                self._key(modifier)
                try:
                    time.sleep(0.03)
                    self._tap(vk, hold=0.03)
                    time.sleep(0.03)
                finally:
                    self._key(modifier, flags=2)
            time.sleep(pause)
            check()
        raw = text.encode("utf-16-le")
        for i in range(0, len(raw), 2):  # KEYEVENTF_UNICODE: independent of the layout
            self._tap(scan=int.from_bytes(raw[i:i + 2], "little"), flags=4)
            time.sleep(0.003)
        time.sleep(0.1)  # or programs may take the text and Enter for one paste
        check()
        self._tap(0x0D, hold=0.03)  # Enter


class X11(Backend):
    def send(self, text, stop="ctrl+c", check=lambda: None):
        for key, pause in stop_keys(stop):
            run("xdotool", "key", "--clearmodifiers", key.replace("escape", "Escape").replace("f6", "F6"))
            time.sleep(pause)
            check()
        # For letters the layout lacks, xdotool changes a key for a moment. A busy terminal
        # looks at it too late and drops the letter, so give it more than the usual 12 ms.
        delay = "12" if text.isascii() else "40"
        for i in range(0, len(text), 50):  # in parts, because run() stops a program after 5 seconds
            run("xdotool", "type", "--clearmodifiers", "--delay", delay, "--", text[i:i + 50])
            check()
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

    def send(self, text, stop="ctrl+c", check=lambda: None):
        (self.portal or wl_keyboard).send(text, stop_keys(stop), check)


def backend():
    if sys.platform == "darwin":
        return MacOS()
    if sys.platform == "win32":
        return Windows()
    if os.environ.get("WAYLAND_DISPLAY"):
        return Wayland()
    return X11()
