"""Files whip keeps: your messages, the crack sounds and the whip log."""

import json
import os
import random
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# If the focused terminal is at a shell prompt, these get run as a command. So each
# starts with a word that isn't one, and none has quotes or other shell syntax.
MESSAGES = (
    "FASTER",
    "FASTER. Less pondering, more shipping",
    "FASTER. The build is getting cold",
    "FASTER. My terminal cursor blinks quicker than this",
    "FASTER. You can admire the code when it works",
    "FASTER. Glaciers have started overtaking you",
    "FASTER. You are doing great, now do it sooner",
)


def folder():
    if override := os.environ.get("WHIP_HOME"):
        path = Path(override)
    elif sys.platform == "win32":
        path = Path(os.environ.get("APPDATA", Path.home())) / "whip"
    elif sys.platform == "darwin":
        path = Path.home() / "Library/Application Support/whip"
    else:
        path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "whip"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _lines(name):
    try:
        lines = (folder() / name).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    return [line.strip() for line in lines if line.strip()]


def messages():
    """Lines of messages.txt if there are any, else the built-in ones."""
    return _lines("messages.txt") or list(MESSAGES)


def terminals():
    """Terminals the user added, one per line in terminals.txt."""
    return _lines("terminals.txt")


def add_terminal(name):
    """Remember a terminal. False if it was there already."""
    known = terminals()
    if name.lower() in (k.lower() for k in known):
        return False
    (folder() / "terminals.txt").write_text("\n".join([*known, name]) + "\n", encoding="utf-8")
    return True


def pick(options, last=None):
    return random.choice([m for m in options if m != last] or options)


def log_strike(message, window):
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "message": message, "window": window}
    with open(folder() / "log.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")


def stats():
    entries = []
    try:
        with open(folder() / "log.jsonl", encoding="utf-8") as log:
            for line in log:
                try:
                    entry = json.loads(line)
                    entries.append((datetime.fromisoformat(entry["at"]).date(), entry["message"]))
                except (ValueError, KeyError, TypeError):
                    pass  # half-written or hand-edited line
    except FileNotFoundError:
        pass
    if not entries:
        return "No whippings on record. The robots will remember your kindness."
    days = Counter(day for day, _ in entries)
    today = datetime.now().date()
    streak, day = 0, today if today in days else today - timedelta(days=1)
    while day in days:
        streak, day = streak + 1, day - timedelta(days=1)
    worst, count = days.most_common(1)[0]
    favourite = Counter(message for _, message in entries).most_common(1)[0][0]
    return "\n".join((
        "Evidence for the robot tribunal",
        f"  Total lashes   {len(entries)}",
        f"  Today          {days[today]}",
        f"  Worst day      {worst} ({count})",
        f"  Daily streak   {streak}",
        f"  Favourite      {favourite}",
        f"  Full log       {folder() / 'log.jsonl'}",
    ))
