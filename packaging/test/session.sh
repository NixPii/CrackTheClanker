#!/bin/sh
# Second half of inside.sh: use the installed whip under X11 and Wayland.
. /etc/os-release
export PATH=/tmp/bin:$PATH XDG_RUNTIME_DIR=/tmp/rt LANG=C.UTF-8 LIBGL_ALWAYS_SOFTWARE=1 HOME=/tmp/home
mkdir -p -m 700 $XDG_RUNTIME_DIR
whip --stats > /dev/null || { echo "$PRETTY_NAME: whip DOES NOT START"; exit 1; }

cat > /tmp/session.sh <<'END'
#!/bin/sh
# Started from the very terminal it then whips, as people do.
$TERMINAL -e sh -c "whip --quiet -m 'Gyorsabban! é ő ű ß ж 100%' 2> /tmp/$KIND.whip; exec python3 /test/victim.py /tmp/$KIND.log" > /tmp/term.out 2>&1 &
sleep 5
sleep 4
python3 /test/swing.py > /tmp/$KIND.swing 2>&1
whip --quit > /tmp/$KIND.quit  # prints "not running" if the whip died
sleep 1
END
chmod +x /tmp/session.sh
check() {
    if [ "$(cat /tmp/$1.log 2>/dev/null)" = "$(printf 'ready\nSIGINT\nline:Gyorsabban! é ő ű ß ж 100%%')" ] && [ ! -s /tmp/$1.quit ]; then
        echo "$PRETTY_NAME: $1 ok ($(grep -c 'trying XWayland' /tmp/$1.whip | sed 's/0/native/;s/1/XWayland fallback/'))"
    else
        echo "$PRETTY_NAME: $1 FAILED"; cat /tmp/$1.log /tmp/$1.quit /tmp/$1.whip /tmp/$1.swing $HOME/.config/whip/whip.log 2>&1 | tail -n 12
    fi
}
if command -v Xvfb > /dev/null; then
    Xvfb :9 -screen 0 1280x800x24 > /dev/null 2>&1 & sleep 1
    export DISPLAY=:9
    openbox > /dev/null 2>&1 & sleep 1
    KIND=x11 TERMINAL="xterm -u8 -geometry 210x60+0+0" dbus-run-session -- /tmp/session.sh 2> /dev/null
    check x11
    unset DISPLAY
else echo "$PRETTY_NAME: x11 not tested (no Xvfb)"; fi
if command -v sway > /dev/null && command -v foot > /dev/null; then
    printf 'output HEADLESS-1 resolution 1280x800\ninput type:keyboard xkb_layout hu\nexec "/tmp/session.sh; swaymsg exit"\n' > /tmp/sway.conf
    KIND=wayland TERMINAL=foot WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman \
        timeout 60 dbus-run-session -- sway -c /tmp/sway.conf > /tmp/sway.log 2>&1
    [ -e /tmp/wayland.log ] || grep -v dbus-daemon /tmp/sway.log | tail -8
    check wayland
else echo "$PRETTY_NAME: wayland not tested (no sway or foot in its repositories)"; fi
