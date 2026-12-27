"""Whip real terminal windows on macOS, and check what they and their neighbour receive.

    CI=1 python packaging/test/macos.py path/to/whip [CrackTheClanker.app] [NAME=COMMAND ...]

It takes over the mouse and the keyboard, so it is only for machines that nobody is using.
In COMMAND, {victim} stands for the program to run in that terminal. If it isn't there, the
test types the program's name into the terminal. Without any NAME=COMMAND, Terminal is tested. The app, if given, is opened as the Finder does. Everything that may help to
understand a failure goes to build/evidence, and into annotations on GitHub.
"""
import ctypes
import json
import os
import platform
import plistlib
import pty
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from ctypes import c_bool, c_double, c_long, c_uint32, c_ulong, c_void_p
from pathlib import Path
from unittest import mock

if not os.environ.get("CI"):
    sys.exit("This moves the mouse and types. Set CI=1 if nobody is using this Mac.")

here = Path(__file__).resolve().parent
root = here.parent.parent
sys.path.insert(0, str(root))
from whip import keys, mac, mac_type, windows  # noqa: E402

TEXT = "Gyorsabban! é ő ű ß ж 100%"
WANT = ["ready", "SIGINT", "line:" + TEXT]
BUNDLE = "io.github.nixpii.cracktheclanker"
started = time.time()
work = Path(tempfile.mkdtemp())
evidence = root / "build" / "evidence" / os.environ.get("EVIDENCE", "test")
evidence.mkdir(parents=True, exist_ok=True)
desk = windows.MacOS()
report, failures = [], []


class CannotRun(Exception):
    """This machine can't show that terminal, for example because it has no OpenGL."""


class Point(ctypes.Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


mac.declare(mac.cf.CFGetTypeID, c_ulong, c_void_p)
mac.declare(mac.cf.CFStringGetTypeID, c_ulong)
mac.declare(mac.cf.CFRunLoopRunInMode, ctypes.c_int32, c_void_p, c_double, c_bool)
mac.declare(mac.services.AXValueCreate, mac.Owned, c_uint32, c_void_p)
mac.declare(mac.services.CGEventCreateMouseEvent, mac.Owned, c_void_p, c_uint32, Point, c_uint32)


def say(text):
    print(text, flush=True)
    report.append(text)


def check(name, ok, detail=""):
    say(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + str(detail) if detail != '' else ''}")
    if not ok:
        failures.append(f"{name}: {detail}")
    return ok


def output(*command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        return (result.stdout + result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)


def pause(seconds):
    """Sleep, but let macOS tell this process which program is in front."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        mac.cf.CFRunLoopRunInMode(c_void_p.in_dll(mac.cf, "kCFRunLoopDefaultMode"), 0.02, False)
        time.sleep(0.02)


def wait(ready, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := ready():
            return result
        pause(0.2)


def front_by_tool():
    """The front process according to another source than whip uses."""
    pid = output("lsappinfo", "info", "-only", "pid", output("lsappinfo", "front"))
    return int(pid.rpartition("=")[2]) if "=" in pid else 0


def front():
    with mock.patch.object(mac, "front_pid", front_by_tool):
        return desk.focused()


def is_front(window):
    now = front()
    return bool(now) and now.id == window.id


def describe_front():
    pid = front_by_tool()
    return f"{mac.bundle_id(pid) or pid} with {front()}"


def watch_focus(seconds):
    """Which programs and windows are in front, and from when on."""
    start, seen = time.monotonic(), []
    while time.monotonic() < start + seconds:
        now = describe_front()
        if not seen or seen[-1][1] != now:
            seen.append((round(time.monotonic() - start, 1), now))
        pause(0.05)
    return seen


def text_of(element, name):
    value = mac.attribute(element, name)
    if not value or mac.cf.CFGetTypeID(value) != mac.cf.CFStringGetTypeID():
        return ""
    data = mac.cf.CFPropertyListCreateData(None, value, 200, 0, None)
    return plistlib.loads(ctypes.string_at(mac.cf.CFDataGetBytePtr(data), mac.cf.CFDataGetLength(data)))


def contents(element, depth=6):
    """What a window shows: (role, text, element) for everything in it."""
    text = " ".join(filter(None, (text_of(element, name) for name in ("AXTitle", "AXValue", "AXDescription"))))
    yield text_of(element, "AXRole"), text[-600:], element
    children = mac.attribute(element, "AXChildren") if depth else None
    for i in range(min(mac.cf.CFArrayGetCount(children), 40) if children else 0):
        yield from contents(mac.cf.CFArrayGetValueAtIndex(children, i), depth - 1)


def words_in(window):
    try:
        element, _list = ax_window(window)
        return [f"{role}: {text}" for role, text, _ in contents(element) if text][:25]
    except RuntimeError as error:
        return [str(error)]


def read(log):
    try:
        return log.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def screenshot(name):
    path = evidence / f"{name}.png"
    problem = output("screencapture", "-x", str(path))
    return path if path.exists() else say(f"     no screenshot: {problem}")


def screen():
    mac.declare(mac.services.CGDisplayPixelsWide, c_long, c_uint32)
    mac.declare(mac.services.CGDisplayPixelsHigh, c_long, c_uint32)
    main = mac.services.CGMainDisplayID()
    return mac.services.CGDisplayPixelsWide(main), mac.services.CGDisplayPixelsHigh(main)


def list_windows():
    for w in mac.window_list():
        box = w["kCGWindowBounds"]
        say(f"     window {w['kCGWindowNumber']} of {w.get('kCGWindowOwnerName')} ({w['kCGWindowOwnerPID']}, "
            f"{mac.bundle_id(w['kCGWindowOwnerPID'])}), layer {w['kCGWindowLayer']}, alpha {w.get('kCGWindowAlpha')}, "
            f"{box['Width']:.0f}x{box['Height']:.0f} at {box['X']:.0f},{box['Y']:.0f}")


def ax_window(window):
    """The Accessibility side of a window, with the list that keeps it alive."""
    found = mac.attribute(mac.services.AXUIElementCreateApplication(window.id[0]), "AXWindows")
    for i in range(mac.cf.CFArrayGetCount(found) if found else 0):
        element = mac.cf.CFArrayGetValueAtIndex(found, i)
        if desk._is_at(window, mac.frame(element)):
            return element, found
    raise RuntimeError(f"no Accessibility window for {window}")


def press_run(window):
    """Some terminals first ask whether to run the program."""
    try:
        element, _list = ax_window(window)
    except RuntimeError:
        return
    for role, text, button in contents(element):
        if role == "AXButton" and text.strip() in ("OK", "Run"):
            say(f"     pressing {text.strip()} in {words_in(window)}")
            mac.services.AXUIElementPerformAction(button, mac.string("AXPress"))
            return


def victim(name):
    """A program that logs what it gets, and its log."""
    log, script = work / f"{name}.log", work / f"{name}.command"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{here / "victim.py"}" "{log}"\n')
    script.chmod(0o755)
    return script, log


def launch(name, command, left):
    """Start a terminal with the victim in it. Returns its window and log."""
    script, log = victim(name)
    before = {w.id for w in desk.windows()}
    # WHIP_VICTIM is for terminals that only start a shell: the shell's settings can run it.
    process = subprocess.Popen(command.replace("{victim}", str(script)), shell=True, start_new_session=True,
                               env={**os.environ, "WHIP_VICTIM": str(script)}, stdin=subprocess.DEVNULL,
                               stdout=open(evidence / f"{name}.txt", "w"), stderr=subprocess.STDOUT)

    def new():
        return [w for w in desk.windows() if w.id not in before and w.width > 200 and w.height > 100]

    def ready():
        for w in new():
            if "ready" not in read(log) and keys.is_terminal(w.name):
                press_run(w)
        return "ready" in read(log) and new()

    if "{victim}" not in command and wait(new, 30):
        pause(12)  # for the shell in it
        press_run(new()[0])
        desk.focus(new()[0])
        pause(1)
        say(f"     typing the command into {describe_front()}")
        mac_type.send(f"exec {script}", [], lambda: None)
    if not wait(ready, 45):
        said = f"log {read(log)}, exit code {process.poll()}, output {read(evidence / f'{name}.txt')[-4:]}"
        if not new() and "Terminal" not in command:
            raise CannotRun(said)
        shown = {w.name: words_in(w) for w in new()}
        for window in new():
            if keys.is_terminal(window.name):
                os.kill(window.id[0], signal.SIGTERM)
        raise RuntimeError(f"it did not start: {said}, windows {shown}")
    pause(2)
    window = next((w for w in new() if keys.is_terminal(w.name)), new()[0])
    element, _list = ax_window(window)
    for attribute, kind, pair in (("AXPosition", 1, (left, 60)), ("AXSize", 2, (480, 420)), ("AXPosition", 1, (left, 60))):
        value = mac.services.AXValueCreate(kind, (c_double * 2)(*pair))
        mac.services.AXUIElementSetAttributeValue(element, mac.string(attribute), value)
    pause(1)
    return next(w for w in desk.windows() if w.id == window.id), log


def close(window, log, others):
    """End the victim, then its window, and the terminal too unless it runs other windows."""
    output("pkill", "-9", "-f", str(log))
    pause(1)
    pid = window.id[0]
    if pid not in others:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif any(w.id == window.id for w in desk.windows()):
        element, _list = ax_window(next(w for w in desk.windows() if w.id == window.id))
        mac.services.AXUIElementPerformAction(mac.attribute(element, "AXCloseButton"), mac.string("AXPress"))
    pause(1)


def mouse(kind, x, y):
    mac.services.CGEventPost(0, mac.services.CGEventCreateMouseEvent(None, kind, Point(x, y), 0))


def swing(middle):
    path = [(middle, 200, 1.5)]
    path += [(middle - x * 13, 200, 0.016) for x in range(16)]
    path += [(middle - 200 + x * 48, 215, 0.010) for x in range(9)]
    path += [(middle + 190 - x * 38, 200, 0.010) for x in range(9)] + [(middle, 200, 3)]
    for x, y, seconds in path:
        mouse(5, x, y)
        time.sleep(seconds)


def click(x, y):
    for kind in (1, 2):
        mouse(kind, x, y)
        time.sleep(0.05)


def overlay():
    return [w for w in mac.window_list() if w["kCGWindowLayer"] == 1000 and w["kCGWindowOwnerPID"] != os.getpid()]


def brown(picture, middle):
    """How many leather-coloured pixels there are where the whip hangs."""
    from PySide6.QtGui import QImage

    image = QImage(str(picture))
    scale, found = image.width() / screen()[0], 0
    for x in range(int((middle - 60) * scale), int((middle + 60) * scale)):
        for y in range(int(190 * scale), int(470 * scale)):
            c = image.pixelColor(x, y)
            found += 60 < c.red() < 200 and c.green() < c.red() * 0.75 and c.blue() < c.green() * 0.8
    return found


def crack(home, middle):
    """Swing until something happened: slow machines draw too few frames for a crack each time."""
    for tries in range(1, 5):
        swing(middle)
        # A strike takes a while on a slow machine. Another swing now would be another strike.
        if wait(lambda: read(home / "log.jsonl") or any("whip:" in line for line in read(home / "whip.log")), 8):
            break
    say(f"     swung {tries} times; whip.log {read(home / 'whip.log')}, log.jsonl {read(home / 'log.jsonl')}")


def facts():
    say(f"macOS {output('sw_vers', '-productVersion')} {platform.machine()}, Python {platform.python_version()}, "
        f"{output('csrutil', 'status')}, screen {screen()}")
    check("this machine lets the test use Accessibility", mac.services.AXIsProcessTrusted())
    check("this machine lets the test post events", mac.services.CGPreflightPostEventAccess())
    say(f"     key for c: {mac_type.key_for('c')}")
    output("open", "-a", "Terminal")  # its first window, so that later ones are only ours
    pause(6)
    for window in desk.windows():  # it would cover others when Terminal comes to the front
        if "com.apple.Terminal" in window.name:
            element, _list = ax_window(window)
            mac.services.AXUIElementPerformAction(mac.attribute(element, "AXCloseButton"), mac.string("AXPress"))
    pause(2)
    left = [w for w in desk.windows() if "com.apple.Terminal" in w.name]
    check("Terminal has no windows of its own", not left, [(w, words_in(w)) for w in left])
    say(f"     in front: {mac.front_pid()} for whip, {front_by_tool()} for lsappinfo")
    list_windows()
    screenshot("start")


def native():
    """The parts of whip that find, switch and type, without whip itself."""
    one, one_log = launch("native-1", "open -a Terminal {victim}", 10)
    two, two_log = launch("native-2", "open -a Terminal {victim}", 520)
    try:
        say(f"     {one}\n     {two}")
        for name, window in (("first", one), ("second", two), ("first again", one)):
            before = time.monotonic()
            desk.focus(window)
            check(f"switches to the {name} of two windows of one program", wait(lambda: is_front(window), 3),
                  f"after {time.monotonic() - before:.1f} s, whip sees {desk.focused()}")
        before = time.monotonic()
        for _ in range(10):
            desk.windows()
        say(f"     listing the windows takes {(time.monotonic() - before) * 100:.0f} ms")
        for stop, message, want in ((None, "plain", "line:plain"), ("escape", "esc", "line:\x1besc"), ("escape escape", "twice", "line:\x1b\x1btwice"),
                                    ("ctrl+c", TEXT, "SIGINT")):
            try:
                mac_type.send(message, keys.stop_keys(stop), lambda: None)
            except PermissionError as error:
                check(f"macOS says typing is allowed ({stop})", False, error)
            sent = time.monotonic()
            got = wait(lambda: want in read(one_log), 15)
            check(f"types with stop={stop}", got, f"after {time.monotonic() - sent:.1f} s: {read(one_log)[-3:]}")
        got = wait(lambda: read(one_log)[-1] == "line:" + TEXT, 5)
        check("types every character", got, f"{read(one_log)[-3:]}, front {describe_front()}, window {words_in(one)}")
        check("the other window got nothing", read(two_log) == ["ready"], read(two_log))
    finally:
        screenshot("native")
        close(one, one_log, {one.id[0]})
        close(two, two_log, {one.id[0]})


def terminal(whip, name, command):
    home = work / f"{name}-home"
    env = {**os.environ, "WHIP_HOME": str(home)}
    neighbour, neighbour_log = launch(name + "-neighbour", "open -a Terminal {victim}", 520)
    running = {w.id[0] for w in desk.windows()}
    target = None
    try:
        target, log = launch(name, command, 10)
        say(f"     {target}")
        middle = target.x + 240
        before = brown(screenshot(name + "-0-before"), middle)
        check(f"{name}: is known as a terminal", keys.is_terminal(target.name), target.name)
        # The neighbour has the focus, so whip has to switch.
        desk.focus(neighbour)
        check(f"{name}: the neighbour has the focus", wait(lambda: is_front(neighbour), 5), front())
        mouse(5, middle, 200)
        under = windows.hit(desk.windows(), middle, 200)
        check(f"{name}: nothing covers it", under and under.id == target.id, under)

        held = front()  # some terminals insist on being in front
        _, tty = pty.openpty()  # as if started in a terminal, so that it goes to the background
        clock = time.monotonic()
        with open(evidence / f"{name}-whip.txt", "w") as out:
            code = subprocess.run([whip, "--quiet", "--speed", "3000", "-m", TEXT], env=env, stdin=tty, stdout=out,
                                  stderr=out, timeout=60).returncode
        check(f"{name}: whip goes to the background", code == 0,
              f"exit code {code} after {time.monotonic() - clock:.1f} s {read(evidence / f'{name}-whip.txt')}")
        shown = wait(overlay, 5) or []
        check(f"{name}: the overlay covers the screen", any(
            (w["kCGWindowBounds"]["Width"], w["kCGWindowBounds"]["Height"]) == screen() for w in shown),
            [(w["kCGWindowOwnerName"], w["kCGWindowBounds"]) for w in shown])
        seen = watch_focus(3)
        now = front()
        check(f"{name}: the overlay leaves the focus alone", now and held and now.id == held.id, seen)
        after = brown(screenshot(name + "-1-out"), middle)
        check(f"{name}: the whip is drawn", after > before + 200, f"{before} brown pixels before, {after} after")

        crack(home, middle)
        wait(lambda: read(log) == WANT, 15)
        screenshot(name + "-2-cracked")
        got, other = read(log), read(neighbour_log)
        check(f"{name}: gets Ctrl+C and the message", got == WANT, got)
        check(f"{name}: the neighbour gets nothing", other == ["ready"], other)
        check(f"{name}: has the focus now", is_front(target), front())
        click(middle, 200)
        check(f"{name}: a click drops the whip", wait(lambda: not overlay(), 8), len(overlay()))
        check(f"{name}: the click leaves the focus alone", is_front(target), front())
        check(f"{name}: gets nothing more", read(log) == got, read(log))
        said = output("env", f"WHIP_HOME={home}", whip, "--quit")
        check(f"{name}: --quit works", said == "", said)
        problems = [line for line in read(home / "whip.log") if "whip:" in line or "Traceback" in line]
        check(f"{name}: no complaints", not problems, problems)
    finally:
        output(whip, "--quit")
        if target:
            close(target, log, running)
        close(neighbour, neighbour_log, running)


def focus(whip):
    """Whether whip takes the focus when it starts, which happened now and then."""
    neighbour, log = launch("focus", "open -a Terminal {victim}", 520)
    home = work / "focus-home"
    try:
        for number in range(1, 9):
            desk.focus(neighbour)
            pause(0.5)
            _, tty = pty.openpty()
            process = subprocess.Popen([whip, "--quiet"], env={**os.environ, "WHIP_HOME": str(home)}, stdin=tty,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            seen = watch_focus(4)
            check(f"start {number} leaves the focus alone", is_front(neighbour),
                  f"{seen}, whip.log {read(home / 'whip.log')}")
            process.wait(20)
            output(whip, "--quit")
            pause(0.5)
        check("the neighbour got nothing", read(log) == ["ready"], read(log))
    finally:
        output(whip, "--quit")
        close(neighbour, log, {neighbour.id[0]})


def finder(app):
    """Opened as an app, whip needs its own permission, which nobody gave it here."""
    whip = str(app / "Contents/MacOS/whip")
    home = work / "app-home"
    home.mkdir()
    (home / "messages.txt").write_text(TEXT, encoding="utf-8")
    target, log = launch("app", "open -a Terminal {victim}", 10)
    try:
        say("     open: " + output("open", "--env", f"WHIP_HOME={home}", str(app), "--args", "--speed", "3000"))
        check("app: takes the whip out", wait(overlay, 30))
        kind = output("lsappinfo", "info", "-only", "ApplicationType", BUNDLE)
        check("app: stays out of the Dock", "UIElement" in kind, kind)
        pause(2)
        screenshot("app-1-out")
        crack(home, target.x + 240)
        screenshot("app-2-cracked")
        got, said = read(log), "\n".join(read(home / "whip.log"))
        check("app: without permission, says so and types nothing", "Privacy & Security" in said and got == ["ready"], (got, said))
        output("open", str(app))
        check("app: opening it again drops the whip", wait(lambda: not overlay(), 8))
        output("open", str(app))
        check("app: and again takes it out", wait(overlay, 8))
        said = output(whip, "--quit")
        check("app: --quit works", said == "", said)
    finally:
        list_windows()
        output(whip, "--quit")
        close(target, log, {target.id[0]})


def crashes():
    folder = Path.home() / "Library/Logs/DiagnosticReports"
    for path in sorted(folder.glob("*.ips")) if folder.exists() else []:
        if path.stat().st_mtime < started:
            continue
        shutil.copy(path, evidence)
        try:
            crash = json.loads(path.read_text(errors="replace").split("\n", 1)[1])
            thread = crash["threads"][crash.get("faultingThread", 0)]
            say(f"crash {crash.get('procName')}: {crash.get('exception')} {crash.get('termination')} {crash.get('asi')}\n     "
                + " < ".join(frame.get("symbol", "?") for frame in thread["frames"][:15]))
            if crash.get("procName") in ("whip", "Python"):
                check("whip does not crash", False, path.name)
        except (ValueError, KeyError, IndexError, TypeError) as error:
            say(f"crash {path.name}, unreadable: {error!r}")


def annotate():
    """Annotations are public, unlike logs, but short and at most ten of a kind."""
    (evidence / "report.txt").write_text("\n".join(report), encoding="utf-8")
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    for kind, title, lines in (("error", f"{len(failures)} failed", failures), ("notice", "report", report)):
        pieces = [""]
        for line in lines:
            line = line[:1800].replace("%", "%25").replace("\n", "%0A").replace("\r", "") + "%0A"
            if len(pieces[-1]) + len(line) > 3900:
                pieces.append("")
            pieces[-1] += line
        for number, piece in enumerate(pieces[:9] if lines else [], 1):
            print(f"::{kind} title={evidence.name} - {title} {number} of {len(pieces)}::{piece}")


def part(name, work, *arguments):
    say(f"== {name}")
    try:
        work(*arguments)
    except CannotRun as error:
        say(f"skip {name}: {error}")
    except Exception as error:
        check(f"{name}: runs to the end", False, f"{error} at {traceback.format_exc(limit=-2)[:300]}")
        try:
            screenshot(name + "-failed")
            list_windows()
        except Exception as error:
            say(f"     {error!r}")


if __name__ == "__main__":
    whip = os.path.abspath(sys.argv[1])
    apps = [Path(arg).resolve() for arg in sys.argv[2:] if arg.endswith(".app")]
    targets = [arg.split("=", 1) for arg in sys.argv[2:] if not arg.endswith(".app")]
    part("facts", facts)
    if not targets:
        part("native", native)
    for name, command in targets or [["Terminal", "open -a Terminal {victim}"]]:
        part(name, terminal, whip, name, command)
    if len(targets) < 2:
        part("focus", focus, whip)
    for app in apps:
        part("app", finder, app)
    part("crashes", crashes)
    say(f"{len(failures)} failed" if failures else "all ok")
    annotate()
    sys.exit(1 if failures else 0)
