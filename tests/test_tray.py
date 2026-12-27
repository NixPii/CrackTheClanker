import sys
import unittest
from types import SimpleNamespace
from unittest import mock

try:
    from whip import tray_linux
except (ImportError, ValueError):
    tray_linux = None

from whip import menu


@unittest.skipUnless(tray_linux and sys.platform.startswith("linux"), "no GLib or cairo")
class TrayTest(unittest.TestCase):
    def test_menu_over_dbus(self):
        app = mock.Mock(any=False, ai_apps=True, practice=False, sound=True, speed=4500.0,
                        args=SimpleNamespace(dry_run=False))
        app.change = lambda name, value: setattr(app, name, value)
        tray = tray_linux.Tray.__new__(tray_linux.Tray)
        tray.items, tray.revision, tray.bus = dict(enumerate(menu.build(app), 1)), 1, mock.Mock()

        def call(method, signature, *args):
            invocation = mock.Mock()
            params = tray_linux.GLib.Variant(signature, args)
            tray._menu_call(None, None, None, None, method, params, invocation)
            reply = invocation.return_value.call_args.args[0]
            return reply and reply.unpack()

        def layout():
            revision, (_, _, children) = call("GetLayout", "(iias)", 0, -1, [])
            return revision, {props.get("label", "line"): (number, props) for number, props, _ in children}

        revision, items = layout()
        number, props = next(item for label, item in items.items() if "any window" in label)
        self.assertEqual((revision, props["toggle-type"], props["toggle-state"]), (1, "checkmark", 0))
        self.assertEqual(items["Normal"][1]["toggle-state"], 1)
        self.assertEqual(items["line"][1]["type"], "separator")
        call("Event", "(isvu)", number, "clicked", tray_linux.GLib.Variant("s", ""), 0)
        self.assertTrue(app.any)
        revision, items = layout()
        self.assertEqual((revision, next(p for label, (_, p) in items.items() if "any window" in label)["toggle-state"]), (2, 1))
        call("Event", "(isvu)", items["line"][0], "clicked", tray_linux.GLib.Variant("s", ""), 0)  # does nothing
        tray.bus.emit_signal.assert_called_once()


if __name__ == "__main__":
    unittest.main()
