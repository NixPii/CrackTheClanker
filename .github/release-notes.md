Your terminal agent has been "thinking" for four minutes. You have a whip. It is now version 1.0, which is more than can be said for the clanker.

**New since 0.7**

- **Settings in the tray menu:** whip any window, AI apps, practice mode, sound, and how hard it is to crack. Drop the whip, then right-click its icon.
- **AI apps:** Claude Desktop can be whipped, too, if you switch it on in the tray menu. Read [AI apps](https://github.com/NixPii/CrackTheClanker#ai-apps) first: in its Code tab, the message can end up in a terminal. Tested on Linux only.
- **macOS:** the first download for Macs, Apple silicon and Intel. It has whipped Terminal, iTerm2, Ghostty, WezTerm and Alacritty on real Macs with macOS 15 and 26.
- **21 new messages.** Some of them hurt.
- **Safer:** if another window comes to the front, whip doesn't press Enter, so your group chat won't be told to go FASTER.
- **Steadier:** whip no longer cracks by itself when your PC stutters, and never quits with Ctrl still held down.
- **Windows:** switching windows works more often, whip says so when a terminal runs as administrator and ignores it, a PC without sound can whip, and invisible overlays no longer get in the way.

**What it does**

- Flick your mouse to crack it. The terminal you hit gets **Ctrl+C**, then **FASTER** and Enter.
- It types into the window you *hit*, not the one that happens to have the focus.
- Speaks your keyboard: tested with 21 layouts, from Hungarian to Arabic.
- `--add-terminal NAME` teaches it a terminal it doesn't know.
- `--stats` keeps a record for the robot tribunal.
- No crypto miner.

**Which file do I need?** On Windows, unpack `cracktheclanker-1.0.0-windows-x64.zip` and double-click `CrackTheClanker.exe`. For everything else, see [Install](https://github.com/NixPii/CrackTheClanker#install). `SHA256SUMS` has the checksums. The Windows and macOS programs aren't signed by Microsoft or Apple, so both systems warn you the first time; the README says what to click.

**Heads up:** nobody has whipped anything on KDE or Hyprland yet. If you try one, please open an issue and say what happened. On GNOME and KDE with Wayland, whip can't tell which window you hit, so it needs `--whip-any` and types into the focused one.

Fully vibecoded, this release included. Inspired by [OpenWhip](https://github.com/GitFrog1111/OpenWhip), written from scratch. MIT licensed.
