#!/bin/sh
# Add whip's repository to Portage: sudo ./install.sh, then: emerge app-misc/cracktheclanker
set -eu
cd "$(dirname "$0")"
repo=/var/db/repos/cracktheclanker
distdir=$(portageq envvar DISTDIR)
rm -rf "$repo"
mkdir -p "$repo" "$distdir" /etc/portage/repos.conf
cp -R app-misc metadata profiles "$repo/"
cp cracktheclanker-*.tar.gz "$distdir/"
printf '[cracktheclanker]\nlocation = %s\nauto-sync = no\n' "$repo" > /etc/portage/repos.conf/cracktheclanker.conf

# These settings may be a folder of files or one single file.
setting() {
    path=/etc/portage/$1
    [ -e "$path" ] || mkdir "$path"
    if [ -d "$path" ]; then
        echo "$2" > "$path/cracktheclanker"
    else
        grep -qxF "$2" "$path" || echo "$2" >> "$path"
    fi
}
setting package.accept_keywords "app-misc/cracktheclanker"
setting package.use "gui-libs/gtk4-layer-shell introspection"

echo "Now run: emerge --ask app-misc/cracktheclanker"
echo "If Portage asks for USE or keyword changes, add --autounmask-write and run dispatch-conf."
