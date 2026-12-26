# Notes: whipping AI apps (work in progress, paused)

The code is in main: `AI_APPS`, `stop_for`, `stop_keys` in whip/keys.py. This file is to be deleted
before 1.0, once the README has an "AI apps" section. The older notes from "Dedicated chat apps" on
are from before the tests; where they differ, this part is right. "Code" means read in the app's
shipped or public source, "docs" its documentation. Checked 2026-12-26.

## Seen in Claude Desktop 20.3155.1 on Linux

In Docker on X11, not signed in to any account, with a fake model on localhost. The keys were sent
**by hand with xdotool, not by whip**: whip itself was started there twice, but gave no result yet.

- Window name: `com.anthropic.claude com.anthropic.Claude`.
- Claude tab: **one** Escape does not stop a reply; the message is only queued. Two do (seen with
  0.2 s between them, **not** yet with 1 s), and the message is then sent. Same with the transcript clicked first.
- Code tab: two Escapes 1 s apart stop the reply and the message is sent, also with the
  transcript clicked first. When idle, with or without focus, the message is just sent.
- Code tab with **0.15 to 0.2 s** between them: opened the Rewind dialog, and Enter rewound the chat; when
  idle, it rewound and sent the old message again with ours. The app's limit is 0.8 s (code). So `AGAIN` is 1.0.
- **A half-written draft stays and is sent with the message** ("draftFASTER"; seen in the Claude tab
  before Enter, and in the Code tab with text a stopped message had put back, which was sent).
- **Not tested:** a file or terminal pane of the Code tab having the focus. The message could land
  there. If it does, AI apps may have to be off by default.
- Not tested: a waiting permission question, Wayland, the sign-in screen on Linux.

Windows, by the main session: 19.39161.7 is "Chrome_WidgetWin_1 claude.exe", and the text reached the
focused box of the sign-in screen (stopped before Enter).

ChatGPT: never run. `ChatGPT.exe` is from its MSIX manifest, `com.openai.codex` and
`com.anthropic.claudefordesktop` from Homebrew's cask files, `chatgpt` on Linux is a guess. In a chat that has
answered for 10 s or more, the second Escape only closes the "Stop this response?" dialog, so the
reply is **not** stopped (code). The older "ChatGPT Classic" is not supported; its bundle id was not checked.

## Left to do

1. Focus in a file and in a terminal pane of the Code tab; then decide whether AI apps stay on by default.
2. Whip Claude Desktop with whip itself, on X11 and Sway; two Escapes 1 s apart in the Claude tab.
3. Start ChatGPT on Linux for its window name (image `aiapps-test-gpt` is built, never run).
4. README section "AI apps": what was run and what was only written, drafts being sent, editors, GNOME and KDE.
5. Delete this file.

Test files, in /tmp/claude-1000/s/249196054855/scratchpad/aiapps-scripts/e2e (may be gone after a reboot):
`run.sh 3p bridge` starts the container, `t.sh` sends the keys, `whip.sh` runs whip. Images: `aiapps-test`, `aiapps-test-gpt`.

## Dedicated chat apps

| App | Names | What stops a reply | Does typing reach the chat box? |
| --- | --- | --- | --- |
| Claude Desktop | Linux app_id / WM_CLASS `com.anthropic.Claude` (its .desktop file, 20.3155.1). macOS `Claude.app`. Windows: expected `claude.exe`, not confirmed | Code tab: Esc (docs). Chat and Cowork: Esc handler exists (code), but behind a feature flag the first Esc only asks for a second one | A type-to-focus feature exists (code); not tested |
| ChatGPT / Codex | One app now. macOS `ChatGPT.app`. Linux command `chatgpt`; app_id not confirmed (the .desktop file has no StartupWMClass, package.json productName is `Codex`). Windows exe not confirmed | Codex: Esc **twice** within 2 s; the first only arms it. Chat: one Esc before 10 s, after that a "Stop this response?" dialog with "Keep thinking" focused (code, 26.1218.51550) | Yes: a printable key other than Space, pressed with nothing focused, goes to the chat box (code). In Codex, Esc also focuses it |

An open approval request in ChatGPT is approved by Enter and declined by Esc (docs), so never send
Enter there without Esc first.

Not researched beyond the macOS app name (Homebrew): LM Studio, Jan, Cherry Studio, OpenCode,
Goose, Conductor, Factory, Perplexity, GitHub Copilot, Antigravity, T3 Code (Beta).

## Editors: leave off by default

Typing could land in an open source file.

- **VS Code:** cancel chat is Ctrl+Esc on Linux and macOS, Alt+Backspace on Windows, not Esc (code).
  Ctrl+Alt+I opens Copilot chat (code); whether it is safe when already open was not checked.
- **Cursor:** cancel is Ctrl+Shift+Backspace. Esc *unfocuses* the chat box. Ctrl+I and Ctrl+L
  *toggle* the side panel (docs; cursor.com now redirects to docs.grok.com).
- **Zed:** `agent::ToggleFocus` is Ctrl+? (Linux), Ctrl+Shift+/ (Windows), Cmd+? (macOS) (code).
  The stop key was not established.
- **Windsurf** (Homebrew now has `Devin.app`), **Kiro, Trae, JetBrains, Antigravity IDE:** not researched.
- **Warp** is already in TERMINALS.

`--add-terminal` on an editor sends Ctrl+C, which suits an agent in its built-in terminal, if focused.

## Agents in a terminal (all from docs)

| Agent | One Ctrl+C |
| --- | --- |
| Claude Code | interrupts; when idle clears the input, a second press exits |
| Gemini CLI | cancels the request, or **quits when the input is empty** |
| Qwen Code | cancels and clears the input; twice exits |
| Grok Build | cancels the turn, or first clears typed text |
| **OpenCode** | bound to both `app.exit` and `prompt.clear`, so it may **quit**; interrupt is Esc |
| **Crush** | bound to **quit** (code) |
| **Factory Droid** | listed as **exit session** |
| Goose CLI | interrupts, or exits when the line is empty |

Codex CLI, Copilot CLI, Aider and Amp: no usable source read yet. If an agent quits, the message
goes to the shell. Idea: an option that sends Esc instead of Ctrl+C in terminals.

## Design so far

- `send(self, text, stop="ctrl+c")`, stop being "ctrl+c", "escape" or None. ChatGPT needs Esc twice.
  Pressing it twice for every app would be simplest, but check that Claude does not open rewind.
- Check terminals before apps: a console running Claude Code directly may be named
  "ConsoleWindowClass claude.exe", which must get Ctrl+C.
- Match app names at the *end* of the window name, so "ChatGPT Atlas" (a browser) does not match
  and "Chrome_WidgetWin_1 LM Studio.exe" does.
- GNOME and KDE on Wayland hide the window name, so apps would get Ctrl+C there.

## Test idea

Claude Desktop can use an LLM gateway without signing in, set in `/etc/claude-desktop/managed-settings.json`
(root-owned). With a fake local Messages API that streams slowly, headless in Docker, this could show
whether Esc stops a reply and the text arrives. Not run.

To check in a Windows VM, without signing in: the window names of Claude Desktop and ChatGPT.

## Sources

- Claude: https://code.claude.com/docs/en/desktop.md#keyboard-shortcuts, https://code.claude.com/docs/en/desktop-linux.md,
  https://code.claude.com/docs/en/interactive-mode.md, https://claude.com/docs/third-party/claude-desktop/configuration-format.md,
  and the package from https://downloads.claude.ai/claude-desktop/apt/stable
- ChatGPT: https://learn.chatgpt.com/docs/reference/commands.md, https://learn.chatgpt.com/docs/linux/linux-app.md, and its .deb
- VS Code: `chatExecuteActions.ts` and `chatActions.ts` in https://github.com/microsoft/vscode (src/vs/workbench/contrib/chat/browser/actions)
- Cursor: https://docs.grok.com/build/agents-window/reference/keyboard-shortcuts.md
- Zed: https://github.com/zed-industries/zed/tree/main/assets/keymaps
- Grok Build: https://docs.grok.com/build/keyboard-shortcuts.md
- OpenCode: https://opencode.ai/docs/keybinds
- Gemini CLI: https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/keyboard-shortcuts.md
- Qwen Code: https://github.com/QwenLM/qwen-code/blob/main/docs/users/reference/keyboard-shortcuts.md
- Crush: https://github.com/charmbracelet/crush/blob/main/internal/ui/model/keys.go
- Droid: https://docs.factory.ai/cli/getting-started/quickstart
- Goose: https://github.com/block/goose/blob/main/documentation/docs/guides/goose-cli-commands.md
- macOS app names: https://formulae.brew.sh/api/cask/NAME.json
