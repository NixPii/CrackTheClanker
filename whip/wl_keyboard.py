"""Type through the Wayland virtual-keyboard protocol, whatever the user's layout.

This talks to the compositor directly rather than through wtype. wtype numbers its
keys from 1 up, which puts characters on the physical Escape, Backspace and Tab keys,
and terminals such as Ghostty act on those. Here every character sits on a key that
normally types something, and US characters on their usual key.
"""

import os
import socket
import struct
import tempfile
import time

ROWS = ((2, "1234567890-=", "!@#$%^&*()_+"), (16, "qwertyuiop[]", "QWERTYUIOP{}"),
        (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'), (43, "\\zxcvbnm,./", "|ZXCVBNM<>?"), (57, " ", " "))
US = {}  # character -> (evdev key code, needs Shift)
for first, plain, shifted in ROWS:
    for i, (low, high) in enumerate(zip(plain, shifted)):
        US[high] = (first + i, True)
        US[low] = (first + i, False)
TYPING_KEYS = sorted({code for code, _ in US.values()})
KEY_C, KEY_ENTER, KEY_ESCAPE, KEY_F6 = US["c"][0], 28, 1, 64
SHIFT, CTRL = 1, 4
MANAGER = "zwp_virtual_keyboard_manager_v1"


class Unsupported(OSError):
    pass


def layouts(text):
    """Split text into (chunk, {character: (key, shift)}) that each fit one keymap."""
    chunk, places = "", {}
    for char in text:
        if char not in places:
            used = {key for key, _ in places.values()}
            spot = US.get(char)
            # Its US key may already hold a foreign character: start a new keymap then.
            holder = spot and next((c for c, (k, _) in places.items() if k == spot[0]), None)
            if spot and holder is not None and holder not in US:
                spot = None
            elif not spot:
                free = [k for k in TYPING_KEYS if k not in used and k not in (57, KEY_C)]
                # Prefer keys this text has no other use for.
                wanted = {US[c][0] for c in text if c in US}
                free.sort(key=lambda k: k in wanted)
                spot = (free[0], False) if free else None
            if spot is None:
                yield chunk, places
                chunk, places = "", {}
                spot = US.get(char) or (TYPING_KEYS[0], False)
            places[char] = spot
        chunk += char
    if chunk:
        yield chunk, places


def key_name(code):
    """XKB name of a typing key, such as AD01 for Q."""
    for row, first, last in (("AE", 2, 13), ("AD", 16, 27), ("AC", 30, 40), ("AB", 44, 53)):
        if first <= code <= last:
            return f"{row}{code - first + 1:02}"
    return {41: "TLDE", 43: "BKSL", 57: "SPCE"}[code]


def keymap(places):
    """An ordinary US keymap with only the foreign characters swapped in.

    It has to be complete: XWayland silently falls back to plain US on a minimal one.
    """
    foreign = "".join(
        f"replace key <{key_name(key)}> {{ type[Group1] = \"ONE_LEVEL\", symbols[Group1] = [ U{ord(char):04X} ] }};\n"
        for char, (key, _) in places.items() if char not in US)
    return ('xkb_keymap {\nxkb_keycodes { include "evdev+aliases(qwerty)" };\n'
            'xkb_types { include "complete" };\nxkb_compatibility { include "complete" };\n'
            'xkb_symbols { include "pc+us+inet(evdev)"\n' + foreign + "};\n};\n").encode() + b"\0"


def _string(text):
    raw = text.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


class Keyboard:
    """A minimal Wayland client: just enough for one virtual keyboard."""

    def __init__(self):
        display = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.buffer = b""
        self.next_id = 2
        self.globals = {}
        self.keyboard = None
        try:
            self.sock.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), display))
            self.registry = self._new()
            self._send(1, 1, struct.pack("=I", self.registry))
            self._roundtrip()
        except BaseException:
            self.sock.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def _new(self):
        self.next_id += 1
        return self.next_id - 1

    def _send(self, target, opcode, body=b"", fd=None, before=b""):
        data = before + struct.pack("=II", target, (len(body) + 8) << 16 | opcode) + body
        if fd is None:
            self.sock.sendall(data)
        else:
            self.sock.sendmsg([data], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))])

    def _bind(self, interface):
        if interface not in self.globals:
            raise Unsupported(f"this compositor does not offer {interface}")
        new = self._new()
        self._send(self.registry, 0, struct.pack("=I", self.globals[interface])
                   + _string(interface) + struct.pack("=II", 1, new))
        return new

    def _roundtrip(self):
        """Wait until the compositor has handled everything sent so far."""
        callback = self._new()
        self._send(1, 0, struct.pack("=I", callback))
        while True:
            target, opcode, body = self._event()
            if target == callback:
                return
            if target == 1 and opcode == 0:
                size = struct.unpack_from("=I", body, 8)[0]
                raise OSError("Wayland: " + body[12:12 + size - 1].decode(errors="replace"))
            if target == self.registry and opcode == 0:
                name, size = struct.unpack_from("=II", body)
                self.globals.setdefault(body[8:8 + size - 1].decode(), name)

    def _event(self):
        while True:
            if len(self.buffer) >= 8:
                target, word = struct.unpack_from("=II", self.buffer)
                size = word >> 16
                if len(self.buffer) >= size:
                    body, self.buffer = self.buffer[8:size], self.buffer[size:]
                    return target, word & 0xFFFF, body
            data = self.sock.recv(65536)
            if not data:
                raise OSError("the compositor closed the connection")
            self.buffer += data

    def use(self, places):
        create = b""
        if self.keyboard is None:
            # Sent together with its keymap: some terminals (WezTerm) crash if they
            # ever see a keyboard without one.
            seat, manager = self._bind("wl_seat"), self._bind(MANAGER)
            self.keyboard = self._new()
            create = struct.pack("=IIII", manager, 16 << 16, seat, self.keyboard)
        data = keymap(places)
        with tempfile.TemporaryFile() as file:
            file.write(data)
            file.flush()
            self._send(self.keyboard, 0, struct.pack("=II", 1, len(data)), file.fileno(), create)
            self._roundtrip()
        time.sleep(0.06)  # let the terminal load the keymap before keys arrive

    def tap(self, key, modifiers=0):
        if modifiers:
            self._send(self.keyboard, 2, struct.pack("=IIII", modifiers, 0, 0, 0))
        for state in (1, 0):
            now = int(time.monotonic() * 1000) & 0xFFFFFFFF
            self._send(self.keyboard, 1, struct.pack("=III", now, key, state))
            time.sleep(0.003)
        if modifiers:
            self._send(self.keyboard, 2, struct.pack("=IIII", 0, 0, 0, 0))


def supported():
    try:
        with Keyboard() as keyboard:
            return MANAGER in keyboard.globals
    except OSError:
        return False


def send(text, stop, check):
    with Keyboard() as keyboard:
        chunks = list(layouts(text))
        keyboard.use(chunks[0][1] if chunks else {})
        for key, pause in stop:
            if key == "escape":
                keyboard.tap(KEY_ESCAPE)
            elif key == "shift+f6":
                keyboard.tap(KEY_F6, SHIFT)
            else:
                keyboard.tap(KEY_C, CTRL)
            time.sleep(pause)
            check()
        for n, (chunk, places) in enumerate(chunks):
            if n:
                keyboard.use(places)
            for char in chunk:
                key, shift = places[char]
                keyboard.tap(key, SHIFT if shift else 0)
        check()
        keyboard.tap(KEY_ENTER)
        keyboard._roundtrip()
        time.sleep(0.05)
