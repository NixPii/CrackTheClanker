"""The Windows and macOS code, with the system calls faked, so that it runs anywhere."""

import ctypes
import unittest
from ctypes import wintypes
from unittest import mock

from whip import windows


class WindowsTest(unittest.TestCase):
    def desk(self, frames, dwm_works=True):
        """Windows where each window has a visible frame, with a 7 pixel wide invisible border around it."""
        desk = windows.Windows.__new__(windows.Windows)
        desk.c, desk.w, desk.callback = ctypes, wintypes, lambda function: function
        desk.user32, desk.dwmapi = mock.Mock(), mock.Mock()

        def fill(pointer, hwnd, border):
            left, top, right, bottom = frames[hwnd]
            rect = pointer._obj
            rect.left, rect.top, rect.right, rect.bottom = left - border, top, right + border, bottom + border
            return True

        def attribute(hwnd, which, pointer, _size):
            if which == 9 and dwm_works:
                fill(pointer, hwnd, 0)
            return 0 if dwm_works else -2147024809

        desk.dwmapi.DwmGetWindowAttribute = attribute
        desk.user32.GetWindowRect = lambda hwnd, pointer: fill(pointer, hwnd, 7)
        desk.user32.GetWindowLongW.return_value = desk.user32.IsIconic.return_value = 0
        desk.user32.EnumWindows = lambda each, _: [each(hwnd, 0) for hwnd in frames]
        desk._name = lambda hwnd: f"window {hwnd}"
        desk._pid = lambda hwnd: 0
        return desk

    def test_invisible_borders_do_not_cover_the_neighbour(self):
        side_by_side = {1: (-640, 0, 0, 760), 2: (0, 0, 640, 760)}
        found = self.desk(side_by_side).windows()
        self.assertEqual([windows.hit(found, x, 300).id for x in (-640, -1, 0, 6, 639)], [1, 1, 2, 2, 2])
        self.assertIsNone(windows.hit(found, 641, 300))

    def test_windows_without_a_size_are_left_out(self):
        self.assertEqual([w.id for w in self.desk({1: (5, 5, 5, 5), 2: (0, 0, 10, 10)}).windows()], [2])

    def test_without_the_visible_frame_the_whole_one_counts(self):
        [window] = self.desk({1: (100, 0, 200, 50)}, dwm_works=False).windows()
        self.assertEqual((window.x, window.y, window.width, window.height), (93, 0, 114, 57))


if __name__ == "__main__":
    unittest.main()
