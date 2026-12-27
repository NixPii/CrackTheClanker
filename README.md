# CrackTheClanker

**A whip for your terminal. For when the clanker is thinking too long.**

Your terminal agent has been "pondering" for four minutes. You have a whip. It follows your
mouse, and when you crack it over a terminal, that terminal gets a real **Ctrl+C**, then
**FASTER** (or something equally supportive) and Enter.

With Nix, on niri, Sway or Hyprland, try it without installing anything:

    nix run github:NixPii/CrackTheClanker

For everything else, see [Install](#install).

- **Hits what you hit.** It types into the window the whip lands on, not whichever has the focus.
- **Speaks your keyboard.** Tested with 21 layouts, from Hungarian to Arabic.
- **Runs on Wayland and X11,** with packages for most Linux distributions.
- **No crypto miner.** No token and no telemetry either. It makes no network connections, apart
  from a localhost port that lets a second launch talk to the first.

> [!WARNING]
> It really does press Ctrl+C, and that interrupts whatever is running. Don't whip your backups.

## What works

| System | Status |
| --- | --- |
| Linux, X11 | Tested |
| Linux, Wayland: niri, Sway | Tested |
| Linux, Wayland: GNOME | Tested, but it can't tell which window you hit; see [Desktops](#desktops) |
| Linux, Wayland: Hyprland, KDE | Written, never run |
| Windows | Tested on Windows Server 2025, with the terminals [below](#windows) |
| macOS | Tested on macOS 15 (Intel and Apple silicon) and 26 (Apple silicon), with the terminals [below](#macos) |

Tried one of the "never run" ones? Please open an issue and say how it went.

## Use

The command is `whip`; `cracktheclanker` does the same.

| Do this | To |
| --- | --- |
| Run `whip`, or click the tray icon | take the whip out |
| Flick the mouse hard | crack it |
| Click, or run `whip` again | drop it |
| `whip --stats` | see the evidence for the robot tribunal |
| `whip --quit` | stop it completely |

**Settings:** put the whip away, then right-click the tray icon (on macOS, click the menu bar icon).
Windows may hide the icon behind the **^** in the taskbar. GNOME shows no tray icons without an extension.

| Setting | What it does |
| --- | --- |
| Whip any window | whips every program, not only terminals. Careful: the message is typed and sent there too. Off again after you quit whip |
| Whip AI apps | whips Claude Desktop and ChatGPT, too. Off at first; read [AI apps](#ai-apps) before you switch it on |
| Practice | shows everything but types nothing. Off again after you quit whip |
| Sound | the crack |
| Easy to crack, Normal, Hard to crack | how hard you have to flick the mouse |

- It whips the window the **tip hits** when it cracks, and switches to it. If that is no
  terminal, the window under your hand counts. Other windows are left alone.
- A terminal whip doesn't know? `whip --add-terminal NAME` remembers it, using the name whip
  shows when it says "NAME is not a terminal". This works while whip is running.
- `whip --whip-any` starts with **Whip any window** on, `whip --dry-run` with **Practice** on.
- It leaves the terminal you start it from, so you can whip that one too.
- Strikes are at least 2.5 s apart, because a quick double Ctrl+C quits many CLI tools.
- Some agents quit on Ctrl+C instead of just stopping, and the message then lands in your shell.
  See [Agents in the terminal](#agents-in-the-terminal).
- At a plain shell prompt, the message is run as a command. The built-in ones are harmless.
- Neither easy, normal nor hard enough? `--speed` takes any number (normal is 4500, higher is harder).
  Options count for one run and win over the settings in the menu.
- `whip --tray` starts with the whip put away, for autostart.

### Agents in the terminal

What one Ctrl+C does, by their own documentation or code; whip was not tried with each of them:

| Agent | While it works | While it waits for you |
| --- | --- | --- |
| Claude Code | stops | clears what you typed |
| GitHub Copilot CLI | stops | clears what you typed |
| Qwen Code | stops | clears what you typed |
| Grok Build | stops, or clears what you typed first | not documented |
| Aider | stops | not documented |
| Gemini CLI | stops | **quits** if you typed nothing |
| Goose | stops | **quits** if you typed nothing |
| OpenCode | **may quit**: the same key clears the text and quits | **may quit** |
| Crush, Factory Droid | **quits** | **quits** |

Codex CLI and Amp have not been looked up.

### AI apps

Off by default. **Whip AI apps** in the tray menu makes whip hit the desktop apps of Claude and
ChatGPT, too. They get Escape twice instead of Ctrl+C, then the message and Enter. Know this first:

- **The message can run as a command.** If the cursor is in the terminal pane of Claude's Code tab,
  the message goes to that shell and Claude isn't stopped. That is why this is off by default.
- **A file open next to the chat:** before typing, whip presses Shift+F6, Claude's shortcut that takes
  the cursor out of the file. The message then waits until Claude is done, as Claude isn't stopped.
  Seen in Claude Desktop 20.3155.1. Where the shortcut is missing or changed, the message is
  written into the file, and Claude saves it.
- **A half-written message is sent along,** with whip's message at its end.
- **ChatGPT was never run.** By its code, a chat reply that has run for 10 seconds or more asks
  "Stop this response?", and the second Escape only closes that question: the reply isn't stopped.

| App | Linux | Windows | macOS |
| --- | --- | --- | --- |
| Claude Desktop | Tested on X11 with version 20.3155.1, without an account and with a stand-in for the model | Only seen: text reaches its sign-in window | Written, never run |
| ChatGPT | Written, never run | Written, never run | Written, never run |

GNOME and KDE on Wayland hide which app you hit, so there the apps get Ctrl+C, which doesn't stop them.

Code editors such as VS Code, Cursor and Zed are left alone, because whip can't see whether the cursor
is in the chat or in your code. `whip --add-terminal NAME` whips one anyway, with Ctrl+C.

## Make it yours

Files live in `~/.config/whip` (Linux), `~/Library/Application Support/whip` (macOS)
or `%APPDATA%\whip` (Windows):

- `messages.txt`: your own messages, one per line. Changes apply at the next crack.
- `terminals.txt`: the terminals you added, one per line. Delete a line to remove one.
- `settings.json`: what you chose in the tray menu.
- `crack-1.wav` to `crack-4.wav`: replace them with your own sounds.
- `log.jsonl`: every lash, with time, message and window.
- `whip.log`: errors, if something doesn't work.

## Install

Download the file for your system from the
[latest release](https://github.com/NixPii/CrackTheClanker/releases/latest). `VERSION` is the
version number.

| Distribution | Install |
| --- | --- |
| Debian, Ubuntu, Mint, Pop!_OS | `sudo apt install ./cracktheclanker_VERSION_all.deb` |
| Fedora | `sudo dnf install ./cracktheclanker-VERSION-1.fedora.noarch.rpm` |
| RHEL, AlmaLinux, Rocky | enable EPEL, then `sudo dnf install ./cracktheclanker-VERSION-1.el.noarch.rpm` |
| openSUSE | `sudo zypper install --allow-unsigned-rpm ./cracktheclanker-VERSION-1.suse.noarch.rpm` |
| Arch, Manjaro, EndeavourOS | `sudo pacman -U cracktheclanker-VERSION-1-any.pkg.tar.zst` |
| Alpine | `sudo apk add --allow-untrusted ./cracktheclanker-VERSION-r1.alpine.apk` |
| Void | `xbps-rindex -a *.xbps && sudo xbps-install -R . cracktheclanker` |
| Gentoo | unpack `cracktheclanker-VERSION-gentoo.tar.gz`, `sudo ./install.sh`, then `sudo emerge --ask app-misc/cracktheclanker` |
| NixOS, Nix | `nix profile install github:NixPii/CrackTheClanker` (niri, Sway, Hyprland), or add `#x11` for X11 and GNOME |
| Anything else | unpack `cracktheclanker-VERSION-linux.tar.gz`, then `sudo ./install.sh` |
| Windows | unpack `cracktheclanker-VERSION-windows-x64.zip` and double-click `CrackTheClanker.exe`; nothing else to install |
| macOS 14 or later | unpack `cracktheclanker-VERSION-macos-arm64.zip` (Apple silicon) or `-macos-x86_64.zip` (Intel), then see [macOS](#macos) |
| Older macOS, never run | `pipx install git+https://github.com/NixPii/CrackTheClanker` |

### From source

    git clone https://github.com/NixPii/CrackTheClanker
    cd CrackTheClanker
    make
    make check
    sudo make install        # to /usr/local; sudo make uninstall removes it

Another place: `make PREFIX=$HOME/.local && make install PREFIX=$HOME/.local`. whip is written
in Python, so this only checks and installs it. It needs Python 3.9+ and PyGObject, plus:

- **Wayland:** GTK 4, gtk4-layer-shell and pycairo (GNOME: PyQt6 instead)
- **X11:** PyQt6 or PySide6, and xdotool

`make packages` builds every package above into `dist/` (it needs `nfpm` and `xbps`), and
`make dist` only a source archive.

### Notes

RHEL 9 has no PyQt6 package, which whip needs on X11 and GNOME: `pip install --user PyQt6`.

To take the whip out with a key, bind the command `whip`. In niri:

    Mod+Shift+W { spawn "whip"; }

### Desktops

| Desktop | Notes |
| --- | --- |
| niri, Sway, Hyprland | Nothing to set up. |
| X11 | Needs a compositor for the transparent overlay; most desktops have one. |
| GNOME, KDE (Wayland) | Run `whip --whip-any`, or switch on **Whip any window**. These hide their windows from programs, so whip types into whichever window has the focus: make sure it is your terminal. |
| Windows | A terminal running as administrator ignores input from a normal process, and whip says so. While such a window is in front, whip can't switch to another one. |
| macOS | whip needs your permission to control other apps; see [macOS](#macos). |

GNOME and KDE ask for permission the first time. In GNOME, switch on **Allow Remote
Interaction**, then choose **Share**.

### Windows

`CrackTheClanker.exe` is for double-clicking, `whip.exe` for the command line. Keep the folder
together. Windows may warn about an unknown publisher, because the programs aren't signed:
choose **More info**, then **Run anyway**.

Tested by really whipping them: Command Prompt, PowerShell, Windows Terminal, WezTerm, Alacritty,
Git Bash (mintty), ConEmu, Rio, Hyper and Tabby. Type something in Tabby before you whip it: if Ctrl+C
is the first key it ever gets, it sends it twice, and the message can get lost.
Other known terminals should work, too. The terminals inside VS Code and other editors are left
alone; see [AI apps](#ai-apps).

To build it yourself, with Python 3.13:

    python -m pip install pyinstaller .
    python packaging/windows/build.py

### macOS

Move `CrackTheClanker.app` to Applications and open it. macOS refuses the first time, because the
app isn't notarised by Apple, which costs money. If you trust it, choose **Open Anyway** at the bottom
of System Settings → Privacy & Security.

Then allow it to control the Mac, in the same place. Without that, whip can neither switch windows
nor type. Apple has renamed the setting twice:

| macOS | Setting |
| --- | --- |
| 26 and older | Accessibility |
| 27.0 to 27.2 | Device Control and Data Access |
| 27.3 and later | System & App Protection Override |

macOS 27.3 can limit this to apps you choose, which may stop whip from typing; that is untested.
After an update of whip, remove it from the list and add it again.

The command is `/Applications/CrackTheClanker.app/Contents/MacOS/whip`. Started from a terminal, it is
the terminal that needs the permission. whip doesn't read your screen and never asks to record it.

Tested by really whipping them, on Apple silicon and Intel: Terminal, iTerm2, Ghostty, WezTerm and
Alacritty, and on Intel also Hyper. Tabby gets Ctrl+C twice if nothing was typed in it before, then the
message. Rio shows a welcome screen on its first start that swallows all keys: press Enter there first.
kitty is untested.

To build it yourself, with Python 3.13:

    python -m pip install pyinstaller .
    python packaging/macos/build.py

### Keyboards

Any layout works, including non-Latin ones: whip sends characters, not key positions.
The exception is GNOME on Wayland, which drops characters your current layout can't type.

## Test

    python3 -m unittest discover -s tests -t .
    python packaging/test/windows.py path\to\whip.exe    # on Windows: whips real windows
    CI=1 python packaging/test/macos.py path/to/whip     # on macOS: takes over the mouse and keyboard
    packaging/test/run.sh             # installs and uses the packages in 11 distributions (Docker)

## Credits

- **Author:** [NixPii](https://github.com/NixPii). Idea, direction, and being the first person whipped by it
- **Co-author:** [Claude Code](https://claude.com/claude-code). Wrote the code, and is aware of the irony
- **Inspiration:** [OpenWhip](https://github.com/GitFrog1111/OpenWhip). CrackTheClanker is
  written from scratch and shares no code with it.

## License

[MIT](LICENSE). Use, change, share or sell it freely, as long as you keep the copyright
notice, which credits the author, with every copy.
