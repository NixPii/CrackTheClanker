#!/bin/sh
# Runs in a throwaway container with /dist and /test mounted: install, then whip for real.
quiet() {  # retried, because mirrors hiccup
    for try in 1 2 3 4; do "$@" > /tmp/install.log 2>&1 && return; sleep 5; done
    echo "INSTALL FAILED: $*"; tail -15 /tmp/install.log; exit 1
}
export DEBIAN_FRONTEND=noninteractive
case $1 in
debian) quiet apt-get update; quiet apt-get install -y /dist/*.deb
        quiet apt-get install -y sway foot xwayland xvfb openbox xterm dbus procps ;;
fedora) quiet dnf install -y /dist/*.fedora.noarch.rpm
        quiet dnf install -y sway foot xorg-x11-server-Xvfb openbox xterm dbus-daemon procps-ng ;;
rhel)   quiet dnf install -y epel-release dnf-plugins-core; dnf config-manager --set-enabled crb > /dev/null 2>&1
        quiet dnf install -y /dist/*.el.noarch.rpm
        dnf install -y xorg-x11-server-Xvfb openbox xterm dbus-daemon procps-ng sway foot --skip-broken > /dev/null 2>&1 ;;
suse)   quiet zypper --non-interactive --no-gpg-checks install --allow-unsigned-rpm /dist/*.suse.noarch.rpm
        quiet zypper --non-interactive install sway foot xorg-x11-server-Xvfb openbox xterm dbus-1-daemon procps ;;
arch)   quiet pacman -Syu --noconfirm; quiet pacman -U --noconfirm /dist/*.pkg.tar.zst
        quiet pacman -S --noconfirm sway foot xorg-server-xvfb openbox xterm dbus procps-ng ;;
alpine) quiet apk update
        [ -d /cache ] && quiet apk add --allow-untrusted /cache/*.apk
        quiet apk add --allow-untrusted /dist/*.apk
        quiet apk add sway foot xvfb openbox xterm dbus procps font-dejavu ;;
void)   mkdir /repo; cp /dist/*.xbps /repo; quiet xbps-install -Syu xbps; quiet xbps-install -Syu
        quiet xbps-rindex -a /repo/*.xbps; quiet xbps-install -y -R /repo cracktheclanker
        quiet xbps-install -y sway foot xorg-server-xvfb openbox xterm dbus procps-ng dejavu-fonts-ttf ;;
gentoo) tar xzf /dist/*-gentoo.tar.gz -C /tmp; quiet sh -c 'cd /tmp/cracktheclanker-*-gentoo && ./install.sh'
        [ -d /var/db/repos/gentoo/app-misc ] || quiet emerge-webrsync
        eselect profile set default/linux/amd64/23.0/desktop
        # USE flags that match Gentoo's prebuilt packages, to save compiling.
        printf 'dev-python/pyqt6 quick webchannel\nx11-base/xorg-server xvfb\n' > /etc/portage/package.use/test
        export FEATURES="-sandbox -usersandbox -ipc-sandbox -network-sandbox -pid-sandbox -mount-sandbox" MAKEOPTS=-j8
        getuto > /dev/null 2>&1
        quiet emerge -q --getbinpkg --autounmask-continue --jobs=4 app-misc/cracktheclanker
        # The base image can be older than the prebuilt packages.
        quiet emerge -q --getbinpkg --oneshot --update dev-libs/expat dev-util/glib-utils
        quiet emerge -q --getbinpkg --autounmask-continue --jobs=4 gui-wm/sway gui-terms/foot \
            x11-base/xorg-server x11-wm/openbox x11-terms/xterm sys-process/procps ;;
esac
# Continue as an ordinary user, with a copy of sway that has no file capabilities:
# containers refuse to run it otherwise.
mkdir -p -m 1777 /tmp/.X11-unix; mkdir -p /tmp/bin /tmp/home
command -v sway > /dev/null && cp "$(command -v sway)" /tmp/bin/sway
grep -q ':1000:1000:' /etc/passwd || echo 'tester:x:1000:1000::/tmp/home:/bin/sh' >> /etc/passwd
chown -R 1000:1000 /tmp/home; rm -f /tmp/install.log
exec python3 -c 'import os; os.setgroups([]); os.setgid(1000); os.setuid(1000); os.execv("/bin/sh", ["sh", "/test/session.sh"])'
