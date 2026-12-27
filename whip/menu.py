"""The tray menu, the same for every front end."""

from typing import Callable, NamedTuple, Optional

SPEEDS = (("Easy to crack", 3000.0), ("Normal", 4500.0), ("Hard to crack", 7500.0))


class Item(NamedTuple):
    label: str
    action: Callable[[], None]
    checked: Optional[Callable[[], bool]] = None  # for a setting: whether it is on
    radio: bool = False  # one of several choices


def build(app):
    """The items from top to bottom. None is a line between them."""
    def switch(label, name):
        return Item(label, lambda: app.change(name, not getattr(app, name)), lambda: getattr(app, name))

    def speed(label, value):
        return Item(label, lambda: app.change("speed", value), lambda: app.speed == value, radio=True)

    # Started with --dry-run, whip hasn't got the permission to type that some desktops ask for.
    practice = [] if app.args.dry_run else [switch("Practice: type nothing (until you quit)", "practice")]
    return [
        Item("Take out / drop the whip", app.toggle),
        None,
        switch("Whip any window (until you quit)", "any"),
        switch("Whip AI apps, such as Claude Desktop", "ai_apps"),
        *practice,
        switch("Sound", "sound"),
        None,
        *(speed(*choice) for choice in SPEEDS),
        None,
        Item("Quit", lambda: app.ui.quit()),
    ]
