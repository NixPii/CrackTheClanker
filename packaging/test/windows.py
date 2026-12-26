"""Whip real terminal windows on Windows, and check what they and their neighbour receive.

    python packaging/test/windows.py path\\to\\whip.exe [NAME=COMMAND ...]

In COMMAND, {victim} stands for the program to run in that terminal. Without any, the
classic console is tested, which every Windows has.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent.parent))
from whip import keys, windows  # noqa: E402

TEXT = "Gyorsabban! é ő ű ß ж 100%"
WANT = ["ready", "SIGINT", "line:" + TEXT]
user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
desk = windows.Windows()
work = Path(tempfile.mkdtemp())
env = {**os.environ, "WHIP_HOME": str(work / "home"), "PYTHONUTF8": "1", "MSYS": "enable_pcon"}


def read(log):
    try:
        return log.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def wait(ready, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := ready():
            return result
        time.sleep(0.2)


def launch(name, command, left):
    """Start a terminal with the victim in it. Returns its window and log."""
    log = work / f"{name}.log"
    before = {w.id for w in desk.windows()}
    victim = f'"{sys.executable}" "{here / "victim.py"}" "{log}"'
    subprocess.Popen(command.replace("{victim}", victim), env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
    if not wait(lambda: "ready" in read(log), 90):
        raise RuntimeError("the terminal did not start: " + str([w.name for w in desk.windows() if w.id not in before]))
    time.sleep(2)
    new = [w for w in desk.windows() if w.id not in before and w.width > 200 and w.height > 100]
    if not new:
        raise RuntimeError("the terminal has no window")
    window = next((w for w in new if keys.is_terminal(w.name)), new[0])
    user32.ShowWindow(ctypes.c_void_p(window.id), 1)
    user32.SetWindowPos(ctypes.c_void_p(window.id), None, left, 40, 480, 420, 0x14)
    time.sleep(1)
    return window, log


def swing(middle):
    path = [(middle, 200, 1.5)]
    path += [(middle - x * 13, 200, 0.016) for x in range(16)]
    path += [(middle - 200 + x * 48, 215, 0.010) for x in range(9)]
    path += [(middle + 190 - x * 38, 200, 0.010) for x in range(9)] + [(middle, 200, 3)]
    for x, y, pause in path:
        user32.SetCursorPos(x, y)
        time.sleep(pause)


def test(whip, name, command):
    neighbour, neighbour_log = launch(name + "-neighbour", "conhost.exe {victim}", 520)
    target, log = launch(name, command, 10)
    try:
        # The neighbour has the focus, so whip has to switch.
        desk.focus(neighbour)
        time.sleep(0.5)
        started = time.monotonic()
        subprocess.run([whip, "--quiet", "-m", TEXT], env=env, timeout=30, creationflags=subprocess.CREATE_NEW_CONSOLE)
        time.sleep(5)
        swing(target.x + 240)
        got, other = read(log), read(neighbour_log)
        user32.mouse_event(2, 0, 0, 0, 0)
        user32.mouse_event(4, 0, 0, 0, 0)
        time.sleep(2)
        after = read(log)
        quit_says = subprocess.run([whip, "--quit"], env=env, capture_output=True, text=True, timeout=30).stdout.strip()
        if got == WANT and other == ["ready"] and after == got and not quit_says:
            print(f"{name}: ok ({target.name})", flush=True)
            return True
        print(f"{name}: FAILED ({target.name}, {time.monotonic() - started:.0f} s)\n  got {got}\n  neighbour got {other}\n"
              f"  quit says {quit_says!r}\n  log {read(work / 'home' / 'whip.log')}", flush=True)
        return False
    finally:
        for window in (target, neighbour):
            subprocess.run(["taskkill", "/f", "/t", "/pid", str(desk._pid(window.id))], capture_output=True)
        time.sleep(1)


if __name__ == "__main__":
    whip = os.path.abspath(sys.argv[1])
    targets = [arg.split("=", 1) for arg in sys.argv[2:]] or [
        ["cmd", "conhost.exe cmd.exe /k {victim}"], ["powershell", 'conhost.exe powershell.exe -NoProfile -Command "& {victim}"']]
    failed = 0
    for name, command in targets:
        try:
            failed += not test(whip, name, command)
        except Exception as error:
            print(f"{name}: FAILED, {error}", flush=True)
            failed += 1
    sys.exit(1 if failed else 0)
