Your terminal agent has been "thinking" for four minutes. You have a whip.

**New in 0.7.1: Windows.** Download `cracktheclanker-0.7.1-windows-x64.zip`, unpack it and double-click `CrackTheClanker.exe`. There is nothing else to install. It has whipped real windows of Command Prompt, PowerShell, Windows Terminal, WezTerm, Alacritty, Git Bash (mintty), ConEmu, Rio and Hyper. Tabby works too, but sometimes loses the message. Windows may warn about an unknown publisher, because the program isn't signed: choose **More info**, then **Run anyway**.

- Flick your mouse to crack it. The terminal you hit gets **Ctrl+C**, then **FASTER** and Enter.
- It types into the window you *hit*, not the one that happens to have the focus.
- Speaks your keyboard: tested with 21 layouts, from Hungarian to Arabic.
- `--add-terminal NAME` teaches it a terminal it doesn't know.
- `--whip-any` whips every program. You will regret this in a group chat.
- `--stats` keeps a record for the robot tribunal.
- No crypto miner.

**Which file do I need?** See [Install](https://github.com/NixPii/CrackTheClanker#install). `SHA256SUMS` has the checksums.

**Heads up:** macOS, KDE and Hyprland support is written, but nobody has whipped anything there yet. If you try one, please open an issue and say what happened. On GNOME and KDE with Wayland, whip can't tell which window you hit, so it needs `--whip-any` and types into the focused one.

Fully vibecoded, this release included. Inspired by [OpenWhip](https://github.com/GitFrog1111/OpenWhip), written from scratch. MIT licensed.
