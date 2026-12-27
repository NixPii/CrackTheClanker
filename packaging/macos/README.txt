CrackTheClanker for macOS

1. Move CrackTheClanker.app to your Applications folder.

2. Open it. macOS will refuse the first time, because the app isn't notarised:
   that takes a paid Apple developer account, which this project doesn't have.
   So Apple hasn't checked it, and you have to decide whether you trust it. If
   you do, go to System Settings > Privacy & Security, scroll down and click
   "Open Anyway". The button is there for about an hour after the refusal.
   The source code is public, and you can build the app yourself; see below.

3. Allow it to control the Mac. The whip switches to the window you hit and
   types there, and macOS only lets a program do that with your permission.
   In System Settings > Privacy & Security, the setting is called

     macOS 26 and older    Accessibility
     macOS 27.0 to 27.2    Device Control and Data Access
     macOS 27.3 and later  System & App Protection Override

   Switch on CrackTheClanker there, or add it with the + button. macOS 27.3 can
   limit this to apps you choose. That may stop the whip from typing; nobody has
   tested it yet. The permission is broad, so take it away again if you stop
   using the whip.

Flick the mouse hard to crack the whip over a terminal. That terminal gets
Ctrl+C, then FASTER and Enter. Click to drop the whip. Open the app again to
take it out again. Its icon in the menu bar has the settings, such as whipping
any window instead of only terminals, and quits it.

After an update, macOS may ignore the permission although it looks switched on.
Remove CrackTheClanker from that list with the - button and add it again.

From a terminal:

  /Applications/CrackTheClanker.app/Contents/MacOS/whip --help

Started like that, the terminal is what needs the permission, not the app.

Your own messages: one per line in
  ~/Library/Application Support/whip/messages.txt
More: https://github.com/NixPii/CrackTheClanker

CrackTheClanker is MIT licensed; see LICENSE.txt. It comes with Python and with
Qt for Python (PySide6), which is used under the LGPL version 3. Its libraries
are separate files in CrackTheClanker.app/Contents/Frameworks, so you can
replace them; sign the app again afterwards with
  codesign --force --deep --sign - CrackTheClanker.app
See the "licenses" folder.
Qt's source code: https://download.qt.io/official_releases/QtForPython/
