import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

if sys.platform.startswith("linux"):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from whip import ui_qt
except ImportError:
    ui_qt = None

from whip import __main__ as cli


@unittest.skipUnless(ui_qt, "no Qt bindings installed")
class QtTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        patch = mock.patch.dict(os.environ, WHIP_HOME=home.name)
        patch.start()
        self.addCleanup(patch.stop)

    def test_tray_menu(self):
        qt = ui_qt.QApplication.instance() or ui_qt.QApplication([])  # noqa: F841
        args = SimpleNamespace(speed=None, cooldown=2.5, quiet=False, any=False, dry_run=False, tray=False)
        with mock.patch.object(cli.keys, "backend"), mock.patch.object(cli.windows, "desktop"):
            app = cli.App(args, None)
        menu, changed = ui_qt.QMenu(), mock.Mock()
        ui_qt.fill_menu(menu, app, changed)
        actions = {action.text().split(" (")[0]: action for action in menu.actions()}

        def on():
            return {label for label, action in actions.items() if action.isChecked()}

        self.assertEqual(on(), {"Sound", "Normal"})
        for label in ("Whip AI apps, such as Claude Desktop", "Whip any window", "Sound", "Hard to crack",
                      "Hard to crack"):
            actions[label].trigger()
        self.assertEqual(on(), {"Whip AI apps, such as Claude Desktop", "Whip any window", "Hard to crack"})
        self.assertEqual((app.any, app.sound, app.speed, changed.call_count), (True, False, 7500.0, 6))

    def test_overlay_shows_draws_and_drops(self):
        qt = ui_qt.QApplication.instance() or ui_qt.QApplication([])
        args = SimpleNamespace(speed=4500, cooldown=2.5, quiet=True, message=None,
                               any=False, dry_run=True, tray=False)
        with mock.patch.object(cli.keys, "backend"), mock.patch.object(cli.windows, "desktop", return_value=None):
            app = cli.App(args, None)
        overlay = ui_qt.Overlay(app, qt)
        app.toggle()
        self.assertTrue(app.out)
        for _ in range(5):
            app.frame(200, 100, 1 / 60, 10000)
        app.whip.since_crack, app.whip.notice = 0.0, "FASTER"
        self.assertFalse(overlay.windows[0].grab().isNull())
        app.toggle()
        app.frame(200, 100, 1 / 60, -10000)
        self.assertFalse(app.out)
        self.assertEqual(overlay.windows, [])

    def test_tip_outside_a_scaled_screen_hits_nothing(self):
        def screen(x, width, height, ratio):
            area = mock.Mock(**{"left.return_value": x, "top.return_value": 0, "width.return_value": width,
                                "height.return_value": height})
            return mock.Mock(**{"geometry.return_value": area, "devicePixelRatio.return_value": ratio})

        overlay = ui_qt.Overlay.__new__(ui_qt.Overlay)
        overlay.qt = mock.Mock(screens=lambda: [screen(0, 1920, 1080, 2.0), screen(3840, 1920, 1080, 1.0)])
        self.assertEqual(overlay._native(1000, 500), (2000, 1000))
        self.assertEqual(overlay._native(4000, 500), (4000, 500))
        app = cli.App.__new__(cli.App)
        app.native, app.any, app.ai_apps = overlay._native, False, False
        middle = cli.windows.Window(1, "xterm", 1900, 400, 200, 200)
        hand = cli.windows.Window(2, "kitty", 3000, 400, 800, 1000)
        app.desk = mock.Mock(windows=lambda: [middle, hand])
        with mock.patch.object(cli.store, "terminals", return_value=[]):
            self.assertIs(app._aim((2000, 500), (1800, 500)), hand)  # not the window at pixel 2000, 500

    @unittest.skipUnless(sys.platform == "darwin", "macOS only")
    def test_main_thread_calls(self):
        import threading
        import time

        from whip import mac, mac_type

        qt = ui_qt.QApplication.instance() or ui_qt.QApplication([])
        found = []
        threading.Thread(target=lambda: found.append(mac.on_main_thread(lambda: mac_type.key_for("c"))), daemon=True).start()
        end = time.monotonic() + 5
        while not found and time.monotonic() < end:
            qt.processEvents()
        self.assertIn(found, ([8], [None]))


if __name__ == "__main__":
    unittest.main()
