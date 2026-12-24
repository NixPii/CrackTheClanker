"""Swing a virtual mouse hard enough to crack the whip, then click to drop it."""
import os
import struct
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/whip")
from whip.wl_keyboard import Keyboard

PATH = [(600, 200, 1.5)]
PATH += [(600 - x * 13, 200, 0.016) for x in range(16)]
PATH += [(400 + x * 48, 215, 0.010) for x in range(11)]
PATH += [(880 - x * 38, 200, 0.010) for x in range(9)] + [(560, 200, 3)]


class Mouse(Keyboard):
    def __init__(self):
        super().__init__()
        manager = self._bind("zwlr_virtual_pointer_manager_v1")
        self.mouse = self._new()
        self._send(manager, 0, struct.pack("=II", 0, self.mouse))
        self._roundtrip()

    def move(self, x, y):
        self._send(self.mouse, 1, struct.pack("=IIIII", int(time.monotonic() * 1000) & 0xFFFFFFFF, x, y, 1280, 800))
        self._send(self.mouse, 4)
        self._roundtrip()

    def click(self):
        for state in (1, 0):
            self._send(self.mouse, 2, struct.pack("=III", int(time.monotonic() * 1000) & 0xFFFFFFFF, 0x110, state))
            self._send(self.mouse, 4)
        self._roundtrip()


if os.environ.get("WAYLAND_DISPLAY"):
    with Mouse() as mouse:
        for x, y, wait in PATH:
            mouse.move(x, y)
            time.sleep(wait)
        mouse.click()
        time.sleep(3)
else:
    subprocess.run(["xdotool", *" ".join(f"mousemove {x} {y} sleep {w}" for x, y, w in PATH).split(), "click", "1"])
    time.sleep(3)
