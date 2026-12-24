"""Leave the terminal whip was started from.

Otherwise the Ctrl+C that whip sends to that terminal would also stop whip itself.
"""

import os
import subprocess
import sys

_ready = None


def in_terminal():
    return any(stream and stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))


def detach():
    """Carry on in the background. The original process waits until started() and exits."""
    global _ready
    if sys.platform == "win32":
        code = f"import sys; sys.path[:0] = {sys.path!r}; from whip.__main__ import main; main()"
        subprocess.Popen(
            [sys.executable, "-c", code, *sys.argv[1:], "--foreground"], close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        sys.exit(0)
    read_end, write_end = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    if os.fork():
        os.close(write_end)
        ok = os.read(read_end, 1) == b"1"  # empty if the background process died
        os._exit(0 if ok else 1)
    os.close(read_end)
    os.setsid()
    _ready = write_end


def started(log):
    """Startup worked, so stop writing to the terminal and let the original process exit."""
    global _ready
    if _ready is None:
        return
    null = os.open(os.devnull, os.O_RDONLY)
    out = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    os.dup2(null, 0)
    os.dup2(out, 1)
    os.dup2(out, 2)
    os.close(null)
    os.close(out)
    os.write(_ready, b"1")
    os.close(_ready)
    _ready = None
