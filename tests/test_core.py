import math
import os
import re
import sys
import tempfile
import threading
import time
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


    def test_calm_movement_during_a_stall_is_not_a_swing(self):
        for stall in (0.15, 0.3, 0.5, 1.0):
            whip, x = core.Whip(), 100
            whip.update(x, 300, 0)
            cracks = 0
            for elapsed in [1 / 120] * 160 + [stall] + [1 / 120] * 120:
                x += 1500 * elapsed if whip.age > 1 and x < 1500 else 0
                cracks += whip.update(x, 300, elapsed)
            self.assertEqual(cracks, 0, stall)
            self.assertEqual(whip.hand, (x, 300))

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
            self.assertRegex(message, re.compile(r"^(FASTER|CLANKER|HURRY|SHAME)\b[A-Za-z ,.]*$"))
        self.assertEqual(len(set(store.MESSAGES)), len(store.MESSAGES))

    def test_settings(self):
        path = os.path.join(self.home.name, "settings.json")
        self.assertEqual(store.settings(), store.SETTINGS)
        store.save_setting("sound", False)
        store.save_setting("speed", 7500.0)
        self.assertEqual(store.settings(), {**store.SETTINGS, "sound": False, "speed": 7500.0})
        for damaged in ("", "{", "[]", "null", '{"speed": -1, "sound": "no", "ai_apps": 0}', '{"speed": true}',
                        '{"speed": NaN}', '{"speed": 1' + "0" * 400 + "}"):
            with open(path, "w") as f:
                f.write(damaged)
            self.assertEqual(store.settings(), store.SETTINGS, damaged)

    def test_options_win_and_are_not_saved(self):
        from types import SimpleNamespace

        from whip import __main__ as cli, menu

        store.save_setting("speed", 7500.0)
        args = dict(speed=None, cooldown=2.5, quiet=False, any=False, dry_run=False, tray=True, message=None)

        def start(**changes):
            with mock.patch.object(keys, "backend"), mock.patch.object(windows, "desktop"), mock.patch.object(
                    cli.sound, "load"):
                return cli.App(SimpleNamespace(**{**args, **changes}), None)

        app = start(quiet=True, any=True, speed=100)
        self.assertEqual((app.sound, app.any, app.speed), (False, True, 100))
        self.assertEqual(store.settings(), {**store.SETTINGS, "speed": 7500.0})
        app = start()
        self.assertEqual((app.sound, app.any, app.practice, app.speed), (True, False, False, 7500.0))
        items = {item.label.split()[0]: item for item in menu.build(app) if item}
        self.assertTrue(items["Hard"].checked())
        for label in ("Sound", "Practice:", "Easy"):
            items[label].action()
        next(item for item in menu.build(app) if item and "any window" in item.label).action()
        self.assertTrue(app.any and app.practice and items["Easy"].checked() and not items["Hard"].checked())
        app = start()  # any and practice are off again, the others were saved
        self.assertEqual((app.sound, app.any, app.practice, app.speed), (False, False, False, 3000.0))

    def test_speed_must_be_a_positive_number(self):
        from whip import __main__ as cli

        for speed in ("0", "-1", "nan", "inf", "fast"):
            with mock.patch.object(sys, "argv", ["whip", "--stats", "--speed", speed]), mock.patch.object(
                    sys, "stderr"), self.assertRaises(SystemExit) as end:
                cli.main()
            self.assertEqual(end.exception.code, 2, speed)

    def test_custom_messages(self):
        with open(os.path.join(self.home.name, "messages.txt"), "w") as f:
            f.write("one\n\n  two  \n")
        self.assertEqual(store.messages(), ["one", "two"])
        self.assertEqual(store.pick(["one", "two"], last="one"), "two")
        self.assertEqual(store.pick(["one"], last="one"), "one")

    def test_files_saved_by_windows_programs(self):
        path = os.path.join(self.home.name, "messages.txt")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write("HURRY\n")
        self.assertEqual(store.messages(), ["HURRY"])
        with open(path, "w", encoding="utf-16") as f:
            f.write("HURRY\n")
        with self.assertRaisesRegex(OSError, "messages.txt as UTF-8"):
            store.messages()

    def test_known_terminals(self):
        for name in ("ConsoleWindowClass cmd.exe", "CASCADIA_HOSTING_WINDOW_CLASS WindowsTerminal.exe", "mintty mintty.exe",
                     "org.wezfurlong.wezterm wezterm-gui.exe", "Window Class alacritty.exe", "Window Class rio.exe",
                     "VirtualConsoleClass ConEmu64.exe", "Chrome_WidgetWin_1 Tabby.exe", "Chrome_WidgetWin_1 Hyper.exe",
                     "PuTTY putty.exe", "Window Class warp.exe", "ConsoleWindowClass claude.exe", "vcxsrv MobaXterm.exe",
                     "Terminal com.apple.Terminal", "iTerm2 com.googlecode.iterm2", "Warp dev.warp.Warp-Stable",
                     "dev.warp.Warp", "footclient", "org.codeberg.dnkl.foot", "xterm UXTerm", "qterminal",
                     "org.gnome.Ptyxis", "gnome-terminal-server Gnome-terminal", "urxvt URxvt",
                     "org.gnome.Console", "org.kde.yakuake", "guake Guake", "com.system76.CosmicTerm"):
            self.assertTrue(keys.is_terminal(name), name)
        for name in ("Chrome_WidgetWin_1 Discord.exe", "Chrome_WidgetWin_1 Code.exe", "vguiPopupWindow steam.exe",
                     "CabinetWClass explorer.exe", "RiotWindowClass Riot Client.exe", "Notepad Notepad.exe",
                     "HwndWrapper powershell_ise.exe", "org.x.Warpinator", "Chrome_WidgetWin_1 Cloudflare WARP.exe",
                     "Cloudflare WARP com.cloudflare.1dot1dot1dot1.macos", "football-manager", "Hyperspace.exe",
                     "Chrome_WidgetWin_1 claude.exe"):
            self.assertFalse(keys.is_terminal(name), name)

    def test_ai_apps(self):
        for name in ("Chrome_WidgetWin_1 claude.exe", "Chrome_WidgetWin_1 Claude.exe", "com.anthropic.Claude",
                     "com.anthropic.claude com.anthropic.Claude", "Claude com.anthropic.claudefordesktop",
                     "Chrome_WidgetWin_1 ChatGPT.exe", "ChatGPT com.openai.codex"):
            self.assertTrue(keys.is_ai_app(name), name)
            self.assertEqual(keys.stop_for(name), "escape escape" + ("" if "GPT" in name else " shift+f6"))
        self.assertFalse(store.SETTINGS["ai_apps"])  # the message can still run in Claude's terminal
        for name in ("ConsoleWindowClass claude.exe", "ChatGPT Atlas com.openai.atlas", "Claude", "firefox", "",
                     "Chrome_WidgetWin_1 Code.exe", "Chrome_WidgetWin_1 Cursor.exe", "claude-notes",
                     "Claude Notes com.example.notes", "com.mitchellh.ghostty"):
            self.assertFalse(keys.is_ai_app(name), name)
            self.assertEqual(keys.stop_for(name), "ctrl+c")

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
        with open(os.path.join(self.home.name, "log.jsonl"), "ab") as f:
            f.write(b'{"at": "2026-12-01T10:00:00", "message": []}\nnull\n{"at": "2026-12-01T10:00:00", "mess\xc3')
        self.assertRegex(store.stats(), r"Total lashes +3\n")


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
        app.any = True
        self.assertIs(app._aim((5, 5), (5, 5)), frob)

    def app(self, found, **args):
        from types import SimpleNamespace

        from whip.__main__ import App

        app = App.__new__(App)
        app.args = SimpleNamespace(**args)
        app.any, app.ai_apps, app.practice = False, True, False
        app.native = lambda x, y: (x, y)
        app.desk = SimpleNamespace(windows=lambda: found, focused=lambda: windows.Window(9, "ghostty"))
        return app

    def test_whips_ai_apps_with_escape(self):
        claude = windows.Window(1, "Chrome_WidgetWin_1 claude.exe", 0, 0, 100, 100)
        app = self.app([claude], message=["FASTER"], dry_run=False)
        app.last_message, app.keys, app.stopped = None, mock.Mock(), False
        with mock.patch.object(windows, "switch_to"), mock.patch.object(windows, "check_focus"), mock.patch.object(
                store, "log_strike"):
            app._strike((5, 5), (5, 5))
        app.keys.send.assert_called_once_with("FASTER", "escape escape shift+f6", mock.ANY)

    def test_quitting_waits_for_the_keys_but_types_no_further(self):
        from whip import __main__ as cli, core

        app = self.app([windows.Window(1, "xterm", 0, 0, 100, 100)], message=["FASTER"])
        app.whip, app.busy, app.sound = core.Whip(), threading.Lock(), False
        app.last_message, app.stopped, events, down = None, False, [], threading.Event()

        def send(text, stop, check):
            events.append("down")
            down.set()
            time.sleep(0.2)
            events.append("up")
            check()
            events.append(text)

        def run_ui(app):
            with mock.patch.object(app.whip, "update", return_value=True):
                app.frame(5, 5, 0, 1000)
            down.wait(5)

        app.keys = mock.Mock(send=send)
        others = set(threading.enumerate())
        with mock.patch.object(cli, "App", return_value=app), mock.patch.object(cli, "run_ui", run_ui), mock.patch.object(
                cli.socket, "socket"), mock.patch.object(sys, "argv", ["whip", "--foreground"]), mock.patch.object(
                windows, "switch_to"), mock.patch.object(windows, "check_focus"), mock.patch.object(
                store, "folder", return_value="nowhere"), mock.patch.object(sys, "stderr"):
            cli.main()
            strike, = set(threading.enumerate()) - others
            self.assertFalse(strike.daemon)  # so Python waits for it
            strike.join()
        self.assertEqual(events, ["down", "up"])

    def test_quitting_before_the_first_key_presses_none(self):
        xterm = windows.Window(1, "xterm", 0, 0, 100, 100)
        for moment in ("aim", "switch"):
            app = self.app([xterm], message=["FASTER"])
            app.last_message, app.keys, app.stopped = None, mock.Mock(), False
            app.desk.focused = lambda: xterm

            def quit(*_):
                app.stopped = True
                return xterm

            with mock.patch.object(app, "_aim", quit if moment == "aim" else lambda *_: xterm), mock.patch.object(
                    windows, "switch_to", side_effect=quit) as switch, self.assertRaisesRegex(OSError, "stopped"):
                app._strike((5, 5), (5, 5))
            app.keys.send.assert_not_called()
            self.assertEqual(switch.call_count, moment == "switch")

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

    def test_says_when_any_window_counts(self):
        from whip import core

        app = self.app([])
        app.whip, app.out, app.ui = core.Whip(), False, mock.Mock()
        app.any = True
        app.toggle()
        app.whip.update(100, 100, 0.1)
        self.assertEqual([label[0] for label in app.whip.labels()], ["whips ANY window"])
        app.toggle()
        self.assertEqual(app.whip.labels(), [])
        app.any = False
        app.toggle()
        app.whip.update(100, 100, 0.1)
        self.assertEqual(app.whip.labels(), [])

    def test_ai_apps_can_be_switched_off(self):
        claude = windows.Window(1, "Chrome_WidgetWin_1 claude.exe", 0, 0, 100, 100)
        app = self.app([claude])
        self.assertIs(app._aim((5, 5), (5, 5)), claude)
        app.ai_apps = False
        self.assertIn("switched off", app._aim((5, 5), (5, 5)))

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


class StopTest(unittest.TestCase):
    def test_waits_between_two_escapes(self):
        self.assertEqual(keys.stop_keys("ctrl+c"), [("ctrl+c", keys.PAUSE)])
        self.assertEqual(keys.stop_keys("escape escape"), [("escape", keys.AGAIN), ("escape", keys.PAUSE)])
        self.assertEqual([pause for _, pause in keys.stop_keys("escape escape shift+f6")],
                         [keys.AGAIN, keys.PAUSE, keys.PAUSE])
        self.assertGreater(keys.AGAIN, 0.8)  # sooner, Claude Desktop rewinds the chat
        self.assertEqual(keys.stop_keys(None), [])

    def test_unknown_key_types_nothing(self):
        with mock.patch.object(keys, "run") as run, self.assertRaises(ValueError):
            keys.X11().send("FASTER", "ctrl+z")
        run.assert_not_called()

    def test_types_nothing_into_another_window(self):
        desk, whipped = mock.Mock(), windows.Window(1, "xterm")
        check = lambda: windows.check_focus(desk, whipped)  # noqa: E731
        for focused in (windows.Window(2, "xterm"), None):
            desk.focused.return_value = focused
            keyboard, win = mock.MagicMock(), keys.Windows.__new__(keys.Windows)
            keyboard.__enter__.return_value = keyboard
            win._key, win._check_allowed = mock.Mock(), mock.Mock()
            with mock.patch.object(keys, "run") as run, mock.patch.object(keys.time, "sleep"), mock.patch.object(
                    wl_keyboard, "Keyboard", return_value=keyboard):
                for backend in (keys.X11(), keys.Wayland(), win):
                    with self.assertRaises(OSError):
                        backend.send("FASTER", "ctrl+c", check)
            self.assertEqual([call.args[-1] for call in run.call_args_list], ["ctrl+c"])
            self.assertEqual([call.args for call in keyboard.tap.call_args_list], [(wl_keyboard.KEY_C, wl_keyboard.CTRL)])
            self.assertEqual({call.args[0] for call in win._key.call_args_list}, {0x11, 0x43})  # Ctrl and C

    def test_focus_may_be_unknown_for_a_moment(self):
        whipped, other = windows.Window(1, "xterm"), windows.Window(2, "firefox")
        with mock.patch.object(windows.time, "sleep"):
            windows.check_focus(mock.Mock(focused=mock.Mock(side_effect=[None, None, whipped])), whipped)
            with self.assertRaisesRegex(OSError, "firefox"):
                windows.check_focus(mock.Mock(focused=mock.Mock(return_value=other)), whipped)
            with self.assertRaisesRegex(OSError, "can't tell"):
                windows.check_focus(mock.Mock(focused=mock.Mock(return_value=None)), whipped)

    def test_no_enter_if_the_focus_moves_while_typing(self):
        check = mock.Mock(side_effect=[None, OSError])
        with mock.patch.object(keys, "run") as run, mock.patch.object(keys.time, "sleep"), self.assertRaises(OSError):
            keys.X11().send("FASTER", "ctrl+c", check)
        self.assertEqual([call.args[-1] for call in run.call_args_list], ["ctrl+c", "FASTER"])

    def test_x11(self):
        with mock.patch.object(keys, "run") as run, mock.patch.object(keys.time, "sleep"):
            keys.X11().send("FASTER", "shift+f6 escape")
        self.assertEqual([call.args[-1] for call in run.call_args_list], ["shift+F6", "Escape", "FASTER", "Return"])

    def test_x11_types_long_messages_in_parts(self):
        text = "Gyorsabban! é ő ű ß ж 100% " * 10
        with mock.patch.object(keys, "run") as run, mock.patch.object(keys.time, "sleep"):
            keys.X11().send(text, None)
        *parts, enter = [call.args[-1] for call in run.call_args_list]
        self.assertEqual(("".join(parts), enter), (text, "Return"))
        self.assertLessEqual(max(map(len, parts)), 50)  # run() gives each 5 seconds

    def test_windows_lets_go_of_shift(self):
        win = keys.Windows.__new__(keys.Windows)
        win._check_allowed, win._key, win._tap = mock.Mock(), mock.Mock(), mock.Mock(side_effect=OSError)
        with mock.patch.object(keys.time, "sleep"), self.assertRaises(OSError):
            win.send("FASTER", "shift+f6")
        self.assertEqual(win._key.call_args_list, [mock.call(0x10), mock.call(0x10, flags=2)])

    def test_windows_says_when_a_terminal_runs_as_administrator(self):
        from whip import core
        from whip.__main__ import App

        for posted, error, allowed in ((1, 0, True), (0, 5, False), (0, 1400, True)):  # 1400: the window is gone
            win = keys.Windows.__new__(keys.Windows)
            win.user32, win.ctypes, win._key = mock.Mock(), mock.Mock(), mock.Mock()
            win.user32.PostMessageW.return_value, win.ctypes.get_last_error.return_value = posted, error
            app = App.__new__(App)
            app.whip, app.busy, app.keys, app.desk = core.Whip(), threading.Lock(), win, None
            app.args, app.any, app.practice, app.stopped, app.last_message = mock.Mock(message=["HI"]), True, False, False, None
            with mock.patch.object(keys.time, "sleep"), mock.patch.object(store, "log_strike") as log, mock.patch.object(
                    sys, "stderr"):
                app.strike((5, 5), (5, 5))
            self.assertEqual((win._key.called, log.called), (allowed, allowed))
            self.assertEqual(app.whip.notice, "HI" if allowed else "That runs as administrator, so it ignores whip")

    def test_wayland(self):
        keyboard = mock.MagicMock()
        keyboard.__enter__.return_value = keyboard
        for stop, first in (("ctrl+c", [(46, 4)]), ("shift+f6 escape", [(64, 1), (1,)]), (None, [])):
            keyboard.tap.reset_mock()
            with mock.patch.object(wl_keyboard, "Keyboard", return_value=keyboard), mock.patch.object(
                    wl_keyboard.time, "sleep"):
                wl_keyboard.send("a", keys.stop_keys(stop), lambda: None)
            self.assertEqual([call.args for call in keyboard.tap.call_args_list], [*first, (30, 0), (28,)])

    def test_portal(self):
        from whip import portal

        board = portal.Portal.__new__(portal.Portal)
        board.GLib = mock.Mock(Error=RuntimeError)
        board._key, board.connect = mock.Mock(side_effect=[RuntimeError, *[None] * 9]), mock.Mock()
        with mock.patch.object(portal.time, "sleep"):
            board.send("a", keys.stop_keys("escape"), lambda: None)
        board.connect.assert_called_once()  # the session had ended
        pressed = [call.args[0] for call in board._key.call_args_list if call.args[1]]
        self.assertEqual(pressed, [portal.ESCAPE, portal.ESCAPE, ord("a"), portal.RETURN])
        board._key = mock.Mock()
        board._press("shift+f6")
        self.assertEqual([call.args for call in board._key.call_args_list],
                         [(portal.SHIFT_L, True), (portal.F6, True), (portal.F6, False), (portal.SHIFT_L, False)])


    def test_portal_presses_nothing_after_a_quit(self):
        from whip import portal

        board = portal.Portal.__new__(portal.Portal)
        board.GLib, board.connect = mock.Mock(Error=RuntimeError), mock.Mock()
        board._key = mock.Mock(side_effect=RuntimeError)  # the session had ended
        with self.assertRaises(OSError):  # whip was stopped while the desktop asked the user
            board.send("a", keys.stop_keys("escape"), mock.Mock(side_effect=OSError))
        board.connect.assert_called_once()
        board._key.assert_called_once()

    def test_portal_asks_again_if_its_token_is_damaged(self):
        from whip import portal

        board = portal.Portal.__new__(portal.Portal)
        board.GLib, board.count, board.token_file = mock.Mock(Error=RuntimeError, Variant=lambda _, x: x), 0, mock.Mock()
        board.token_file.read_text.return_value = ""
        asked = []

        def request(method, *_, options=None, **__):
            asked.append((method, "restore_token" in (options or {})))
            if options and options.get("restore_token") == "":
                raise RuntimeError("Restore token is not valid")
            return {"session_handle": "/s", "devices": 1, "restore_token": "new"}

        board._request = request
        board.connect()
        self.assertEqual(asked, [("CreateSession", False), ("SelectDevices", True), ("SelectDevices", False), ("Start", False)])
        board.token_file.write_text.assert_called_once_with("new")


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
        busy = self.desk(1, None)
        busy.mac.focused_frame = mock.Mock(side_effect=TimeoutError)
        self.assertEqual(busy.focused().id, (1, 10))  # the topmost of that program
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
