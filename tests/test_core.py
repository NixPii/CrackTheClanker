import math
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

from whip import core, keys, store, windows, wl_keyboard


def swing(path, seconds, fps=120):
    """Drive the whip along path(t) and count cracks."""
    whip = core.Whip()
    whip.update(*path(0), 0)
    cracks = 0
    for i in range(1, int(seconds * fps)):
        cracks += whip.update(*path(i / fps), 1 / fps)
    return whip, cracks


def flick(t):
    """Rest, wind up to the left, then snap right and back."""
    if t < 1.0:
        return 800, 400
    if t < 1.4:
        return 800 - 300 * (t - 1.0) / 0.4, 400
    if t < 1.52:
        return 500 + 500 * (t - 1.4) / 0.12, 400
    if t < 1.64:
        return 1000 - 350 * (t - 1.52) / 0.12, 400
    return 650, 400


class WhipTest(unittest.TestCase):
    def test_still_hand_never_cracks(self):
        self.assertEqual(swing(lambda t: (500, 300), 4)[1], 0)

    def test_gentle_movement_never_cracks(self):
        self.assertEqual(swing(lambda t: (500 + 150 * math.sin(t * 3), 300), 6)[1], 0)

    def test_flick_cracks_once(self):
        self.assertEqual(swing(flick, 3)[1], 1)

    def test_cooldown_limits_frantic_shaking(self):
        cracks = swing(lambda t: (600 + 250 * math.sin(t * 22), 300), 8)[1]
        self.assertGreaterEqual(cracks, 1)
        self.assertLessEqual(cracks, 4)

    def test_pointer_jump_is_not_a_swing(self):
        self.assertEqual(swing(lambda t: (100, 100) if t < 1 else (1800, 900), 3)[1], 0)
        self.assertEqual(swing(lambda t: (640, 400) if t < 1 else (950, 200), 3)[1], 0)


    def test_dropped_whip_falls_off_screen(self):
        whip = core.Whip()
        whip.update(500, 300, 0)
        whip.drop()
        for _ in range(240):
            self.assertFalse(whip.update(500, 300, 1 / 120))
        self.assertTrue(all(p[1] > 1080 for p in whip.points))
        self.assertTrue(whip.fallen(1080))

    def test_rope_does_not_stretch_much(self):
        whip = core.Whip()
        for i in range(400):
            whip.update(*flick(i / 120), 1 / 120)
            length = sum(math.dist(a, b) for a, b in zip(whip.points, whip.points[1:]))
            self.assertLess(length, core.SEGMENTS * core.SEG_LEN * 1.35)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        patch = mock.patch.dict(os.environ, WHIP_HOME=self.home.name)
        patch.start()
        self.addCleanup(patch.stop)

    def test_default_messages_are_harmless_in_a_shell(self):
        for message in store.MESSAGES:
            self.assertRegex(message, re.compile(r"^FASTER\b[A-Za-z ,.]*$"))

    def test_custom_messages(self):
        with open(os.path.join(self.home.name, "messages.txt"), "w") as f:
            f.write("one\n\n  two  \n")
        self.assertEqual(store.messages(), ["one", "two"])
        self.assertEqual(store.pick(["one", "two"], last="one"), "two")
        self.assertEqual(store.pick(["one"], last="one"), "one")

    def test_known_terminals(self):
        for name in ("ConsoleWindowClass cmd.exe", "CASCADIA_HOSTING_WINDOW_CLASS WindowsTerminal.exe", "mintty mintty.exe",
                     "org.wezfurlong.wezterm wezterm-gui.exe", "Window Class alacritty.exe", "Window Class rio.exe",
                     "VirtualConsoleClass ConEmu64.exe", "Chrome_WidgetWin_1 Tabby.exe", "Chrome_WidgetWin_1 Hyper.exe",
                     "PuTTY putty.exe"):
            self.assertTrue(keys.is_terminal(name), name)
        for name in ("Chrome_WidgetWin_1 Discord.exe", "Chrome_WidgetWin_1 Code.exe", "vguiPopupWindow steam.exe",
                     "CabinetWClass explorer.exe", "RiotWindowClass Riot Client.exe", "Notepad Notepad.exe"):
            self.assertFalse(keys.is_terminal(name), name)

    def test_added_terminals(self):
        self.assertTrue(store.add_terminal("Frob"))
        self.assertTrue(store.add_terminal("tt"))
        self.assertFalse(store.add_terminal("frob"))
        added = store.terminals()
        self.assertEqual(added, ["Frob", "tt"])
        for name in ("frob", "com.example.frob", "frob Frob", "Window Class frob.exe", "tt"):
            self.assertTrue(keys.is_terminal(name, added), name)
        for name in ("mutter", "Frobnicator", "firefox"):
            self.assertFalse(keys.is_terminal(name, added), name)

    def test_stats(self):
        self.assertIn("No whippings", store.stats())
        store.log_strike("FASTER", "ghostty")
        store.log_strike("FASTER", "ghostty")
        self.assertRegex(store.stats(), r"Total lashes +2\n")


class AimTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(store, "terminals", return_value=[])
        self.added = patch.start()
        self.addCleanup(patch.stop)

    def test_added_terminal_and_whip_any(self):
        frob = windows.Window(1, "frob", 0, 0, 100, 100)
        app = self.app([frob])
        self.assertIn("not a terminal", app._aim((5, 5), (5, 5)))
        self.added.return_value = ["Frob"]
        self.assertIs(app._aim((5, 5), (5, 5)), frob)
        self.added.return_value = []
        app.args.any = True
        self.assertIs(app._aim((5, 5), (5, 5)), frob)

    def app(self, found, **args):
        from types import SimpleNamespace

        from whip.__main__ import App

        app = App.__new__(App)
        app.args = SimpleNamespace(any=False, **args)
        app.native = lambda x, y: (x, y)
        app.desk = SimpleNamespace(windows=lambda: found, focused=lambda: windows.Window(9, "ghostty"))
        return app

    def test_whips_what_was_hit_not_what_is_focused(self):
        ghostty = windows.Window(1, "com.mitchellh.ghostty", 0, 0, 100, 100)
        xterm = windows.Window(2, "XTerm", 100, 0, 100, 100)
        browser = windows.Window(3, "firefox", 200, 0, 100, 100)
        app = self.app([ghostty, xterm, browser])
        self.assertIs(app._aim((150, 50), (50, 50)), xterm)
        self.assertIs(app._aim((50, 50), (150, 50)), ghostty)
        self.assertIs(app._aim((250, 50), (150, 50)), xterm)  # tip overshot the terminal
        self.assertIn("firefox", app._aim((250, 50), (250, 50)))
        self.assertIn("nothing", app._aim((500, 50), (500, 50)))

    def test_topmost_window_wins(self):
        app = self.app([windows.Window(3, "firefox", 0, 0, 50, 50), windows.Window(1, "kitty", 0, 0, 100, 100)])
        self.assertIn("firefox", app._aim((10, 10), (10, 10)))

    def test_does_not_type_when_the_switch_fails(self):
        from types import SimpleNamespace

        desk = SimpleNamespace(focused=lambda: windows.Window(9, "firefox"), focus=lambda w: None)
        with mock.patch.object(windows.time, "sleep"), self.assertRaises(OSError):
            windows.switch_to(desk, windows.Window(1, "xterm"))

    def test_niri_clips_scrolled_columns_and_maps_monitors(self):
        def window(id, workspace, x, focused=False):
            return {"id": id, "app_id": str(id), "workspace_id": workspace, "is_focused": focused, "is_floating": False,
                    "layout": {"tile_pos_in_workspace_view": x and [x, 40], "window_offset_in_tile": [0, 0],
                               "window_size": [1200, 1000]}}

        replies = {
            "outputs": {"A": {"logical": {"x": 0, "y": 0, "width": 2560, "height": 1440}},
                        "B": {"logical": {"x": 2560, "y": 0, "width": 1920, "height": 1080}}},
            "workspaces": [{"id": 1, "output": "A", "is_active": True}, {"id": 2, "output": "B", "is_active": True},
                           {"id": 3, "output": "A", "is_active": False}],
            "windows": [window(1, 1, 5), window(2, 1, 2000, True), window(3, 2, 5), window(4, 3, 5), window(5, 1, None)]}
        with mock.patch.object(windows, "ask", lambda *cmd: replies[cmd[-1]]):
            found = windows.Niri().windows()
        self.assertEqual({w.id for w in found}, {1, 2, 3})
        self.assertEqual(windows.hit(found, 2500, 500).id, 2)
        self.assertEqual(windows.hit(found, 2600, 500).id, 3)  # window 2 reaches here, but off its monitor
        self.assertEqual(windows.hit(found, 100, 500).id, 1)


class WaylandKeymapTest(unittest.TestCase):
    def test_every_character_gets_its_own_typing_key(self):
        every = "".join(map(chr, range(32, 127)))
        for text in ("FASTER", every, "Gyorsabban! é ő ű ß ж", every + "áéíóöőúüűж" * 3,
                     "".join(map(chr, range(0x430, 0x480))) + "abc", ""):
            chunks = list(wl_keyboard.layouts(text))
            self.assertEqual("".join(chunk for chunk, _ in chunks), text)
            for chunk, places in chunks:
                self.assertEqual(len(set(places.values())), len(places))
                foreign = [k for c, (k, _) in places.items() if c not in wl_keyboard.US]
                known = {k for c, (k, _) in places.items() if c in wl_keyboard.US}
                self.assertEqual(len(set(foreign)), len(foreign))
                self.assertFalse(known & set(foreign))
                self.assertNotIn(wl_keyboard.KEY_C, foreign)  # needed for Ctrl+C
                for char in chunk:
                    self.assertIn(places[char][0], wl_keyboard.TYPING_KEYS)


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class MacTest(unittest.TestCase):
    def test_finds_c_in_the_us_layout(self):
        from whip import mac_type

        self.assertIn(mac_type.key_for("c"), (8, None))

    def test_window_list(self):
        found = windows.desktop().windows()
        self.assertTrue(all(len(w.id) == 2 and w.width >= 0 for w in found))
        from whip import mac

        self.assertGreater(mac.front_pid(), -2)

    def test_unknown_stop_key(self):
        with self.assertRaises(ValueError):
            keys.MacOS().send("text", "f13")


class MacWindowsTest(unittest.TestCase):
    """The logic only, so it can run anywhere."""

    def desk(self, front, focused):
        from types import SimpleNamespace

        def window(pid, number, x, layer=0, **more):
            return {"kCGWindowOwnerPID": pid, "kCGWindowNumber": number, "kCGWindowOwnerName": f"P{pid}", **more,
                    "kCGWindowLayer": layer, "kCGWindowBounds": {"X": x, "Y": 0, "Width": 100, "Height": 100}}

        desk = windows.MacOS.__new__(windows.MacOS)
        self.raised = []
        desk.mac = SimpleNamespace(
            window_list=lambda: [window(1, 9, 0, 24), window(os.getpid(), 8, 0), window(1, 7, 0, kCGWindowAlpha=0),
                                 window(1, 10, 0), window(1, 11, 200), window(2, 12, 0)],
            bundle_id=lambda pid: "com.apple.Terminal" if pid == 1 else "", front_pid=lambda: front,
            focused_frame=lambda pid: focused, check_permission=lambda: None,
            raise_window=lambda pid, matches: self.raised.append((pid, matches([200.4, 0, 100, 100]), matches(None))))
        return desk

    def test_only_real_windows(self):
        found = self.desk(1, None).windows()
        self.assertEqual([w.id for w in found], [(1, 10), (1, 11), (2, 12)])
        self.assertEqual([w.name for w in found], ["P1 com.apple.Terminal", "P1 com.apple.Terminal", "P2"])
        self.assertTrue(keys.is_terminal(found[0].name))

    def test_tells_windows_of_one_program_apart(self):
        self.assertEqual(self.desk(1, [200, 0, 100, 100]).focused().id, (1, 11))
        self.assertEqual(self.desk(2, [0, 0, 100, 100]).focused().id, (2, 12))
        self.assertIsNone(self.desk(1, None).focused())
        desk = self.desk(1, None)
        desk.focus(desk.windows()[1])
        self.assertEqual(self.raised, [(1, True, False)])


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsTest(unittest.TestCase):
    def test_backend(self):
        backend = keys.backend()
        self.assertEqual(backend.ctypes.sizeof(backend.INPUT), 40 if sys.maxsize > 2**32 else 28)
        found = windows.desktop().windows()
        self.assertTrue(all(w.width > 0 for w in found))


class TerminalTest(unittest.TestCase):
    def test_terminal_detection(self):
        self.assertTrue(keys.is_terminal("com.mitchellh.ghostty"))
        self.assertFalse(keys.is_terminal("firefox"))


if __name__ == "__main__":
    unittest.main()
