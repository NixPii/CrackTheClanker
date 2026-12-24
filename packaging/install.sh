#!/bin/sh
# Install whip on any Linux distribution: sudo ./install.sh   (remove: sudo ./install.sh --uninstall)
set -eu
cd "$(dirname "$0")"
root=${DESTDIR:-}
files="usr/bin/whip usr/bin/cracktheclanker usr/share/applications/whip.desktop usr/share/icons/hicolor/scalable/apps/whip.svg usr/share/licenses/cracktheclanker/LICENSE"
rm -rf "$root/usr/lib/whip"
for file in $files; do rm -f "$root/$file"; done
rmdir "$root/usr/share/licenses/cracktheclanker" 2> /dev/null || true
[ "${1:-}" = "--uninstall" ] && { echo "whip removed"; exit 0; }
mkdir -p "$root/usr/lib"
cp -R usr/lib/whip "$root/usr/lib/whip"
for file in $files; do
    mkdir -p "$root/$(dirname "$file")"
    cp -P "$file" "$root/$file"
done
echo "whip installed. It needs these from your distribution:"
echo "  everywhere:  Python 3.9+, PyGObject"
echo "  Wayland:     GTK 4, gtk4-layer-shell, pycairo   (GNOME: PyQt6 instead)"
echo "  X11:         PyQt6 or PySide6, xdotool"
