import argparse
import os
import random
import socket
import subprocess
import sys
import threading

from . import core, detach, keys, sound, store, windows

# Talks to the running whip. Each user of a computer has their own: the first one on Linux gets 47833.
USER = os.getuid() % 1000 if hasattr(os, "getuid") else 0
ADDRESS = ("127.0.0.1", int(os.environ.get("WHIP_PORT") or 47833 + USER))


class App:
    """Everything the front ends share. They supply show(), hide() and quit()."""

    def __init__(self, args, control):
        self.args = args
        self.control = control
        # Options count for this run only. What the tray menu changes is saved, except any and
        # practice: forgetting that they are on would be a nasty surprise next time.
        saved = store.settings()
        self.any, self.practice, self.ai_apps = args.any, args.dry_run, saved["ai_apps"]
        self.sound = saved["sound"] and not args.quiet
        self.sounds = sound.load(store.folder())
        self.whip = core.Whip(args.speed or saved["speed"], args.cooldown)
        self.keys = keys.backend()
        self.desk = windows.desktop()
        self.native = lambda x, y: (x, y)  # overlay to desktop coordinates, or None; Qt replaces this
        self.busy = threading.Lock()
        self.out = False
        self.stopped = False
        self.last_message = None
        self.ui = None

    def started(self):
        """The front end is up."""
        detach.started(store.folder() / "whip.log")
        if not self.args.tray:
            self.toggle()

    @property
    def speed(self):
        return self.whip.crack_speed

    @speed.setter
    def speed(self, value):
        self.whip.crack_speed = value

    def change(self, name, value):
        """Change a setting from the tray menu."""
        setattr(self, name, value)
        if name in store.SETTINGS:
            try:
                store.save_setting(name, value)
            except OSError as error:
                print(f"whip: can't save the settings: {error}", file=sys.stderr)

    def toggle(self):
        if self.out and not self.whip.dropped:
            self.drop()
            return
        self.whip.put_away()
        self.whip.banner = "practice" if self.practice else "whips ANY window" if self.any else ""
        if not self.out:
            self.out = True
            self.ui.show()

    def drop(self):
        if self.whip.points:
            self.whip.drop()
        else:
            self._hide()

    def _hide(self):
        self.out = False
        self.whip.put_away()
        self.ui.hide()

    def read_control(self):
        """Handle commands from later `whip` launches."""
        while True:
            try:
                command, sender = self.control.recvfrom(16)
            except OSError:
                return
            try:
                self.control.sendto(b"ok", sender)
            except OSError:
                pass
            if command == b"toggle":
                self.toggle()
            elif command == b"quit":
                self.ui.quit()

    def frame(self, x, y, elapsed, floor):
        if self.whip.update(x, y, elapsed):
            # No daemon: whip must not quit between pressing a key and letting go of it.
            threading.Thread(target=self.strike, args=(self.whip.crack_at, (x, y))).start()
            if self.sound:
                try:
                    sound.play(random.choice(self.sounds))
                except (OSError, RuntimeError) as error:  # such as no sound card
                    print(f"whip: {error}", file=sys.stderr)
        if self.whip.fallen(floor):
            self._hide()

    def strike(self, tip, hand):
        if not self.busy.acquire(blocking=False):
            return
        try:
            self.whip.notice = self._strike(tip, hand)
        except subprocess.CalledProcessError as error:
            self.whip.notice = ((error.stderr or "").strip() or str(error)).splitlines()[-1][:90]
            print(f"whip: {(error.stderr or '').strip() or error}", file=sys.stderr)
        except Exception as error:
            self.whip.notice = str(error)[:90]
            print(f"whip: {error}", file=sys.stderr)
        finally:
            self.busy.release()

    def _aim(self, tip, hand):
        """The window that was whipped, or a string saying why there is none."""
        if self.desk is None:
            return None if self.any else "This desktop hides its windows: start whip with --whip-any"
        found = self.desk.windows()
        if found:
            # What the tip hit counts. If whip leaves that alone, what the hand is over does.
            spots = [spot for spot in (self.native(*tip), self.native(*hand)) if spot]
            under = [w for w in (windows.hit(found, *spot) for spot in spots) if w]
        else:  # no positions, as on older niri versions
            under = [w for w in (self.desk.focused(),) if w]
        added = store.terminals()
        for window in under:
            if self.any or keys.is_terminal(window.name, added) or self.ai_apps and keys.is_ai_app(window.name):
                return window
        if not under:
            return "You hit nothing"
        if keys.is_ai_app(under[0].name):
            return "Whipping AI apps is switched off in the tray menu"
        return f"{under[0].name or 'That'} is not a terminal" + (" or AI app" if self.ai_apps else "")

    def _check(self, window):
        """Raise an error if whip should type no further."""
        if self.stopped:
            raise OSError("whip was stopped")
        if window:
            windows.check_focus(self.desk, window)

    def _strike(self, tip, hand):
        window = self._aim(tip, hand)
        if isinstance(window, str):
            print(f"whip: {window}; nothing sent. See --add-terminal and --whip-any", flush=True)
            return window
        message = store.pick(self.args.message or store.messages(), self.last_message)
        self.last_message = message
        name = window.name if window else ""
        stop = keys.stop_for(name)
        if self.practice:
            print(f"whip: would send {stop}, {message!r}, Enter to {name or 'the focused window'}", flush=True)
            return f"(practice) {name}: {message}"
        self._check(None)
        if window:
            windows.switch_to(self.desk, window)
        self._check(window)
        self.keys.send(message, stop, lambda: self._check(window))
        store.log_strike(message, name)
        return message


def positive(text):
    value = float(text)
    if not 0 < value < float("inf"):
        raise ValueError
    return value


def tell_running(command):
    """Pass a command to the whip already running. False if there is none."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(1.0)
        try:
            client.sendto(command, ADDRESS)
            return client.recv(16) == b"ok"
        except OSError:
            return False


def run_ui(app):
    if not app.args.dry_run:
        try:
            app.keys.prepare()
        except Exception as error:
            raise SystemExit(f"whip: can't type on this desktop: {error}")
    if isinstance(app.keys, keys.Wayland):
        try:
            from . import ui_wayland

            return ui_wayland.run(app)
        except (ImportError, OSError, ValueError) as error:
            # No layer-shell (GNOME) or no GTK: draw through XWayland instead.
            print(f"whip: {error}; trying XWayland", file=sys.stderr)
            os.environ["QT_QPA_PLATFORM"] = "xcb"
    try:
        from . import ui_qt
    except ImportError as error:
        raise SystemExit(f"whip: {error}. See the README for what to install.")
    ui_qt.run(app)


def main():
    parser = argparse.ArgumentParser(
        prog="whip", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="CrackTheClanker: crack a whip at your terminal. It gets Ctrl+C and some encouragement.\n"
        "Claude Desktop and ChatGPT can be whipped, too, if you switch that on in the tray menu.\n\n"
        "Run whip to take the whip out, and flick the mouse hard to crack it over a window.\n"
        "Click, or run whip again, to drop it.",
        epilog="examples:\n"
        "  whip                          take the whip out, or drop it\n"
        "  whip -m 'FASTER' -m 'HURRY'   say one of these\n"
        "  whip --add-terminal rio       treat Rio as a terminal from now on\n"
        f"\nyour files: {store.folder()}")
    target = parser.add_argument_group("what to whip")
    target.add_argument("--add-terminal", action="append", metavar="NAME",
                        help="remember a terminal that whip doesn't know, then exit. NAME is what whip shows "
                        "when it says something is not a terminal")
    target.add_argument("--whip-any", "--any", dest="any", action="store_true",
                        help="whip every program, not just terminals. Careful: the message is typed "
                        "and sent there, chat apps included")
    crack = parser.add_argument_group("how to whip")
    crack.add_argument("-m", "--message", action="append", metavar="TEXT", help="say this instead; repeat for several")
    crack.add_argument("--speed", type=positive,
                       help=f"tip speed needed to crack; higher is harder (default {core.CRACK_SPEED:.0f}, "
                       "or what you chose in the tray menu)")
    crack.add_argument("--cooldown", type=float, default=core.COOLDOWN, metavar="SECONDS",
                       help="time between strikes (default %(default)s)")
    crack.add_argument("--quiet", action="store_true", help="no sound")
    crack.add_argument("--dry-run", action="store_true", help="show what would be sent, but type nothing")
    control_group = parser.add_argument_group("running")
    control_group.add_argument("--tray", action="store_true", help="start with the whip put away (for autostart)")
    control_group.add_argument("--quit", action="store_true", help="stop whip completely")
    control_group.add_argument("--stats", action="store_true", help="show how much whipping you have done")
    control_group.add_argument("--foreground", action="store_true",
                               help="stay attached to this terminal; whipping it will then stop whip too")
    args = parser.parse_args()

    if args.add_terminal:
        for name in filter(None, map(str.strip, args.add_terminal)):
            try:
                print(f"whip: added {name}" if store.add_terminal(name) else f"whip: {name} was already added")
            except OSError as error:
                raise SystemExit(f"whip: {error}")
        return
    if args.stats:
        print(store.stats())
        return
    if args.quit:
        if not tell_running(b"quit"):
            print("whip: not running")
        return

    control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    detaching = not (args.foreground or args.dry_run) and detach.in_terminal()
    if detaching and sys.platform == "win32" and not tell_running(b"ping"):
        control.close()
        detach.detach()
    try:
        control.bind(ADDRESS)
    except OSError:
        if not tell_running(b"ping" if args.tray else b"toggle"):
            raise SystemExit(f"whip: port {ADDRESS[1]} is taken by something else; set WHIP_PORT")
        if len(sys.argv) > 1:
            print("whip: already running; new options apply after `whip --quit`")
        return
    control.setblocking(False)
    if detaching:
        if sys.platform == "darwin":
            control.close()  # the new process opens its own
        detach.detach()

    app = App(args, control)
    try:
        run_ui(app)
    except KeyboardInterrupt:
        pass
    finally:
        app.stopped = True
        control.close()  # a strike may still be ending, and a new whip can already start


if __name__ == "__main__":
    main()
