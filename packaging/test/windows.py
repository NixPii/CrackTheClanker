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
env = {**os.environ, "WHIP_HOME": str(work / "home"), "PYTHONUTF8": "1"}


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
    # %WHIP_VICTIM% is for terminals that take the program from a settings file.
    process = subprocess.Popen(command.replace("{victim}", victim), env={**env, "WHIP_VICTIM": victim}, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def new():
        return [w for w in desk.windows() if w.id not in before and w.width > 200 and w.height > 100]

    if not wait(lambda: "ready" in read(log) and new(), 45):
        names = [w.name for w in new()]
        close(process.pid, *(desk._pid(w.id) for w in new()))
        raise RuntimeError(f"it did not start: log {read(log)}, windows {names}, exit code {process.poll()}")
    time.sleep(2)
    window = next((w for w in new() if keys.is_terminal(w.name)), new()[0])
    user32.ShowWindow(ctypes.c_void_p(window.id), 1)
    user32.SetWindowPos(ctypes.c_void_p(window.id), None, left, 40, 480, 420, 0x14)
    time.sleep(1)
    return next(w for w in desk.windows() if w.id == window.id), log, process.pid  # where it is now


def close(*pids):
    for pid in pids:
        subprocess.run(["taskkill", "/f", "/t", "/pid", str(pid)], capture_output=True)
    time.sleep(1)


def swing(middle):
    path = [(middle, 200, 1.5)]
    path += [(middle - x * 13, 200, 0.016) for x in range(16)]
    path += [(middle - 200 + x * 48, 215, 0.010) for x in range(9)]
    path += [(middle + 190 - x * 38, 200, 0.010) for x in range(9)] + [(middle, 200, 3)]
    for x, y, pause in path:
        user32.SetCursorPos(x, y)
        time.sleep(pause)


def test(whip, name, command):
    neighbour, neighbour_log, neighbour_pid = launch(name + "-neighbour", "conhost.exe {victim}", 520)
    pids = [neighbour_pid, desk._pid(neighbour.id)]
    try:
        target, log, pid = launch(name, command, 10)
        pids += [pid, desk._pid(target.id)]
        # Type something, as everybody has before whipping. Tabby sends Ctrl+C twice if it is the
        # first key ever pressed there.
        windows.switch_to(desk, target)
        keyboard = keys.Windows()
        for key in (0x58, 0x08):  # x, Backspace
            keyboard._tap(key, hold=0.03)
            time.sleep(0.1)
        # The neighbour has the focus, so whip has to switch.
        desk.focus(neighbour)
        time.sleep(0.5)
        started = time.monotonic()
        # whip.exe goes to the background and exits; CrackTheClanker.exe keeps running.
        subprocess.Popen([whip, "--quiet", "--speed", "3000", "-m", TEXT], env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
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
              f"  quit says {quit_says!r}\n  log {read(work / 'home' / 'whip.log')} {read(work / 'home' / 'log.jsonl')[-1:]}", flush=True)
        return False
    finally:
        close(*pids)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    whip = os.path.abspath(sys.argv[1])
    targets = [arg.split("=", 1) for arg in sys.argv[2:]] or [
        ["cmd", "conhost.exe cmd.exe /k {victim}"], ["powershell", "conhost.exe powershell.exe -NoProfile -NoExit -Command iex ('& ' + $env:WHIP_VICTIM)"]]
    failed = 0
    for name, command in targets:
        try:
            failed += not test(whip, name, command)
        except Exception as error:
            print(f"{name}: FAILED, {error}", flush=True)
            failed += 1
    sys.exit(1 if failed else 0)
