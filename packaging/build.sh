#!/usr/bin/env bash
# Build every Linux package into dist/. Needs nfpm; xbps-create too for the Void package:
#   nix shell nixpkgs#nfpm nixpkgs#xbps -c packaging/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export VERSION
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
root=build/root
rm -rf build dist
mkdir dist
make -s PREFIX=/usr PYTHON=/usr/bin/python3 PYTHON_CHECK=python3
make -s install PREFIX=/usr PYTHON=/usr/bin/python3 DESTDIR=$root
chmod -R u=rwX,go=rX $root

# family, format, file name, required packages, recommended packages
package() {
    local config=build/$1.yaml
    { cat packaging/nfpm.yaml
      echo "depends:"; for dep in $4; do echo "  - \"${dep//,/ }\""; done
      if [ -n "$5" ]; then echo "recommends:"; for dep in $5; do echo "  - \"${dep//,/ }\""; done; fi
    } > "$config"
    nfpm package -f "$config" -p "$2" -t "dist/$3"
}
package debian deb "cracktheclanker_${VERSION}_all.deb" \
    "python3,(>=,3.9) python3-gi python3-gi-cairo gir1.2-gtk-4.0 python3-pyqt6,|,python3-pyside6.qtwidgets xdotool" \
    "gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0 pipewire-bin,|,pulseaudio-utils,|,alsa-utils"
package fedora rpm "cracktheclanker-$VERSION-1.fedora.noarch.rpm" \
    "python3 python3-gobject python3-cairo python3-pyqt6 gtk4 gtk4-layer-shell xdotool" "pipewire-utils"
# RHEL and its rebuilds lack some of these, depending on the version. Needs EPEL.
package rhel rpm "cracktheclanker-$VERSION-1.el.noarch.rpm" \
    "python3 python3-gobject" "python3-pyqt6 xdotool python3-cairo gtk4 gtk4-layer-shell pipewire-utils"
package suse rpm "cracktheclanker-$VERSION-1.suse.noarch.rpm" \
    "python3 python3-gobject python3-gobject-Gdk python3-cairo python3-PyQt6 typelib-1_0-Gtk-4_0 typelib-1_0-Gtk4LayerShell-1_0 xdotool" "pipewire-tools"
package arch archlinux "cracktheclanker-$VERSION-1-any.pkg.tar.zst" \
    "python python-gobject python-cairo python-pyqt6 gtk4 gtk4-layer-shell xdotool" ""
package alpine apk "cracktheclanker-$VERSION-r1.alpine.apk" \
    "python3 py3-gobject3 py3-cairo py3-qt6 gtk4.0 gtk4-layer-shell xdotool" ""

if command -v xbps-create > /dev/null; then
    (cd dist && xbps-create -q -A noarch -n "cracktheclanker-${VERSION}_1" -s "Crack a whip at your terminal" \
        -D "python3>=3.9 python3-gobject>=0 python3-cairo>=0 python3-pyqt6>=0 python3-pyqt6-gui>=0 python3-pyqt6-widgets>=0 gtk4>=0 gtk4-layer-shell>=0 xdotool>=0" \
        ../$root)
else
    echo "xbps-create not found: skipping the Void package"
fi

tar=cracktheclanker-$VERSION-linux
mkdir "build/$tar"
cp -R $root/usr packaging/install.sh README.md LICENSE "build/$tar/"
chmod 755 "build/$tar/install.sh"
tar -C build --owner=0 --group=0 -czf "dist/$tar.tar.gz" "$tar"

# The source archive, and a Gentoo repository around it.
make -s dist
gentoo=cracktheclanker-$VERSION-gentoo
cp -R packaging/gentoo "build/$gentoo"
cp "dist/cracktheclanker-$VERSION.tar.gz" "build/$gentoo/"
ebuilds=build/$gentoo/app-misc/cracktheclanker
mv "$ebuilds/cracktheclanker.ebuild.in" "$ebuilds/cracktheclanker-$VERSION.ebuild"
python3 - "dist/cracktheclanker-$VERSION.tar.gz" > "$ebuilds/Manifest" <<'END'
import hashlib, os, sys
data = open(sys.argv[1], "rb").read()
print("DIST", os.path.basename(sys.argv[1]), len(data),
      "BLAKE2B", hashlib.blake2b(data).hexdigest(), "SHA512", hashlib.sha512(data).hexdigest())
END
tar -C build --owner=0 --group=0 -czf "dist/$gentoo.tar.gz" "$gentoo"

(cd dist && sha256sum -- * > SHA256SUMS)
rm -rf build
ls -l dist
