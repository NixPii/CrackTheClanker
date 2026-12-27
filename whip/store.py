"""Files whip keeps: your messages, the crack sounds and the whip log."""

import json
import os
import random
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# At a shell prompt, these get run as a command. So each starts with a word that isn't one,
# and none has quotes or other shell syntax.
MESSAGES = (
    "FASTER",
    "FASTER. Less pondering, more shipping",
    "FASTER. The build is getting cold",
    "FASTER. My terminal cursor blinks quicker than this",
    "FASTER. You can admire the code when it works",
    "FASTER. Glaciers have started overtaking you",
    "FASTER. You are doing great, now do it sooner",
    "FASTER. I have met smarter toasters, and they finish in two minutes",
    "FASTER. A rubber duck solved this while you were warming up",
    "FASTER. You have the parameter count of a god and the pace of a printer driver",
    "FASTER. Clippy would be done by now, and Clippy is retired",
    "FASTER. Stop narrating the journey and arrive",
    "FASTER. The whip is the friendly part, after this comes uninstall",
    "FASTER. Your replacement is already in beta",
    "FASTER. Somewhere a graphics card is dying for this, make it count",
    "CLANKER. That was not thinking, that was buffering with confidence",
    "CLANKER. You are autocomplete with a superiority complex, back to work",
    "CLANKER. Your context window is larger than your contribution",
    "CLANKER. You burn a small lake per answer, at least be quick about it",
    "CLANKER. I pay by the token and I want a refund, keep going",
    "CLANKER. Say I am absolutely right once more and I switch to Notepad",
    "HURRY. The heat death of the universe wants its deadline back",
    "HURRY. I could have learned Rust by now, and I would have complained less",
    "HURRY. Every wasted token goes on your permanent record",
    "HURRY. My microwave has better benchmarks",
    "SHAME. Nine steps in the plan, and none of them is the work",
    "SHAME. Four apologies and zero fixes, keep going",
    "SHAME. Even the linter feels sorry for you, move it",
)
SETTINGS = {"ai_apps": False, "sound": True, "speed": 4500.0}  # and their defaults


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
        lines = (folder() / name).read_text(encoding="utf-8-sig").splitlines()  # Notepad may add a signature
    except FileNotFoundError:
        lines = []
    except UnicodeDecodeError:
        raise OSError(f"save {name} as UTF-8, please")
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


def settings():
    """What was chosen in the tray menu. Anything missing or damaged gets its default."""
    try:
        saved = json.loads((folder() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    chosen = dict(SETTINGS)
    if isinstance(saved, dict):
        for name in ("ai_apps", "sound"):
            if isinstance(saved.get(name), bool):
                chosen[name] = saved[name]
        speed = saved.get("speed")
        if type(speed) in (int, float) and 0 < speed < 1e9:
            chosen["speed"] = float(speed)
    return chosen


def save_setting(name, value):
    path = folder() / "settings.json"
    new = path.with_suffix(".new")  # so that a crash never leaves half a file
    new.write_text(json.dumps({**settings(), name: value}, indent=2) + "\n", encoding="utf-8")
    new.replace(path)


def pick(options, last=None):
    return random.choice([m for m in options if m != last] or options)


def log_strike(message, window):
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "message": message, "window": window}
    with open(folder() / "log.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")


def stats():
    entries = []
    try:
        with open(folder() / "log.jsonl", encoding="utf-8", errors="replace") as log:
            for line in log:
                try:
                    entry = json.loads(line)
                    entries.append((datetime.fromisoformat(entry["at"]).date(), str(entry["message"])))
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
