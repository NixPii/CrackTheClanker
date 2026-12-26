"""Leave the terminal whip was started from.

Otherwise the Ctrl+C that whip sends to that terminal would also stop whip itself.
"""

import os
import subprocess
import sys

_ready = None


def in_terminal():
    if sys.platform == "win32":
        # Git Bash connects programs through pipes, so isatty() can't tell. Only
        # CrackTheClanker.exe, which never has a terminal, has no stderr at all.
        return sys.stderr is not None
    return any(stream and stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))


def _command():
    if getattr(sys, "frozen", False):  # the packaged programs have no Python command line
        return [sys.executable]
    return [sys.executable, "-c", f"import sys; sys.path[:0] = {sys.path!r}; from whip.__main__ import main; main()"]


def detach():
    """Carry on in the background. The original process waits until started() and exits."""
    global _ready
    if sys.platform == "win32":
        subprocess.Popen(
            [*_command(), *sys.argv[1:], "--foreground"], close_fds=True, env={**os.environ, "WHIP_BACKGROUND": "1"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        sys.exit(0)
    read_end, write_end = os.pipe()
    if sys.platform == "darwin":  # the system's frameworks don't survive a plain fork
        subprocess.Popen([*_command(), *sys.argv[1:], "--foreground"], pass_fds=[write_end], start_new_session=True,
                         env={**os.environ, "WHIP_READY": str(write_end)})
        os.close(write_end)
        sys.exit(0 if os.read(read_end, 1) == b"1" else 1)
    sys.stdout.flush()
    sys.stderr.flush()
    if os.fork():
        os.close(write_end)
        ok = os.read(read_end, 1) == b"1"  # empty if the background process died
        os._exit(0 if ok else 1)
    os.close(read_end)
    os.setsid()
    _ready = write_end


def _opened_from_finder():
    return sys.platform == "darwin" and os.fstat(2).st_rdev == os.stat(os.devnull).st_rdev


def started(log):
    """Startup worked, so stop writing to the terminal and let the original process exit."""
    global _ready
    if sys.platform == "win32":
        # In the background, or started by a double click, there is nowhere to print to.
        if os.environ.get("WHIP_BACKGROUND") or sys.stderr is None:
            sys.stdout = sys.stderr = open(log, "w", encoding="utf-8", buffering=1)
        return
    if sys.platform == "darwin" and "WHIP_READY" in os.environ:
        _ready = int(os.environ.pop("WHIP_READY"))
    if _ready is None and not _opened_from_finder():
        return
    null = os.open(os.devnull, os.O_RDONLY)
    out = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    os.dup2(null, 0)
    os.dup2(out, 1)
    os.dup2(out, 2)
    os.close(null)
    os.close(out)
    if _ready is not None:
        os.write(_ready, b"1")
        os.close(_ready)
        _ready = None
