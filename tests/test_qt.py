import os
import sys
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


if __name__ == "__main__":
    unittest.main()
