#!/bin/bash
# check.sh: runs INSIDE the dev container (see dev/Dockerfile) and is started by dev/sway-test.sh.
#
# It starts Sway the way the service does (`sway --config /etc/tv-nook/sway.conf`, headless), waits
# for the Launcher, opens a Tile's App through the real Browser code, and after each step saves a
# screenshot and checks every window: no border or title bar, and fullscreen. Screenshots, the
# window tree and the logs go to /out. Exits 0 when every check passed, 1 otherwise.
#
# The Sway config is the one in the repo (/src/config/sway.conf), or the file mounted at
# /conf/sway.conf when dev/sway-test.sh was given --conf.

# The small have_/_up/_gone functions are only ever called through wait_for "$@".
# shellcheck disable=SC2317,SC2329
set -u

out=/out
mkdir -p "${out}"
rm -f "${out}"/*.png "${out}"/*.log "${out}"/*.json

# --- Put the repo's files where the installed system keeps them --------------------------

sway_conf=/src/config/sway.conf
[ -f /conf/sway.conf ] && sway_conf=/conf/sway.conf
install -m 0644 "${sway_conf}" /etc/tv-nook/sway.conf
install -m 0644 /src/dev/tv-nook.conf /etc/tv-nook/tv-nook.conf
install -m 0755 /src/launcher/scripts/tv-nook-respawn /usr/lib/tv-nook/tv-nook-respawn
install -m 0644 /src/data/wallpaper/wallpaper.png /usr/share/tv-nook/wallpaper.png

# One Tile that points at a page served from this container, so no internet is needed. The
# one-App watcher only keeps a window whose address belongs to a Tile.
cat >/var/lib/tv-nook/tiles.json <<'EOF'
{"tiles": [{"id": "local-test", "name": "Local test", "url": "http://localhost:8080/", "allow": []}]}
EOF
mkdir -p /tmp/site
echo '<!doctype html><title>TV Nook test page</title><body style="background:#2a6;color:#fff;font:64px sans-serif"><h1>TV Nook test page</h1><p>If you can see a frame or a title bar around this, the window is not fullscreen.</p>' >/tmp/site/index.html
python3 -m http.server 8080 --bind 127.0.0.1 --directory /tmp/site >"${out}/http.log" 2>&1 &

# --- Start Sway --------------------------------------------------------------------------

export XDG_RUNTIME_DIR=/tmp/tv-runtime
export XDG_SESSION_TYPE=wayland
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
mkdir -p "${XDG_RUNTIME_DIR}"
chmod 0700 "${XDG_RUNTIME_DIR}"

sway --config /etc/tv-nook/sway.conf >"${out}/sway.log" 2>&1 &
sway_pid=$!
trap 'kill "${sway_pid}" 2>/dev/null' EXIT

wait_for() { # wait_for SECONDS COMMAND...: poll once a second until the command succeeds
    local seconds="${1}" i
    shift
    for ((i = 0; i < seconds; i++)); do
        "$@" 2>/dev/null && return 0
        sleep 1
    done
    return 1
}

have_socket() { compgen -G "${XDG_RUNTIME_DIR}/sway-ipc.*.sock" >/dev/null; }
wait_for 20 have_socket || {
    echo "Sway did not start; see sway.log:"
    cat "${out}/sway.log"
    exit 1
}
SWAYSOCK="$(compgen -G "${XDG_RUNTIME_DIR}/sway-ipc.*.sock" | head -n 1)"
export SWAYSOCK
WAYLAND_DISPLAY="$(basename "$(compgen -G "${XDG_RUNTIME_DIR}/wayland-[0-9]" | head -n 1)")"
export WAYLAND_DISPLAY
swaymsg output HEADLESS-1 mode 1920x1080 >/dev/null 2>&1 || true

# --- Checks ------------------------------------------------------------------------------

failures=0

# report NAME: save a screenshot and the window tree, then check every window in the tree.
report() {
    local name="${1}"
    grim "${out}/${name}.png" || echo "(grim could not take ${name}.png)"
    swaymsg -t get_tree -r >"${out}/${name}-tree.json"
    python3 /src/dev/check_tree.py "${out}/${name}-tree.json" || failures=$((failures + 1))
}

launcher_up() { swaymsg -t get_tree -r | grep -q '"app_id": "tv-nook-launcher"'; }
brave_up() { swaymsg -t get_tree -r | grep -q '"app_id": "brave-'; }

echo "== 1. the Launcher =="
if wait_for 40 launcher_up; then
    sleep 3
else
    echo "  FAIL  the Launcher never appeared (see sway.log and launcher.log)"
    failures=$((failures + 1))
fi
report 1-launcher

echo "== 2. an App (Brave, opened by the real Browser code) =="
python3 - <<'PY' || failures=$((failures + 1))
from tvnook.browser import Browser, default_data_dir
from tvnook.config import load_config

config = load_config()
Browser(config, default_data_dir(config)).launch("local-test", "http://localhost:8080/")
PY
if wait_for 60 brave_up; then
    sleep 5 # let Brave finish its first paint and any fullscreen change
else
    echo "  FAIL  Brave never opened a window"
    failures=$((failures + 1))
fi
report 2-app
echo "  window identifiers Sway sees (answers TODO(window identifier) in launcher/tvnook/sway.py):"
swaymsg -t get_tree -r | grep -o '"app_id": "[^"]*"' | sed 's/^/    /'

echo "== 3. the one-App watcher leaves the App alone (waits 12 seconds) =="
sleep 12
report 3-app-later

echo "== 4. Home: the App closes and the Launcher is back =="
# The command the Home key runs (`bindsym XF86HomePage` in sway.conf). Sway takes the Launcher out of
# fullscreen when an App opens, so this is where a leftover frame or title bar would show.
python3 -m tvnook.home >"${out}/home.log" 2>&1 || echo "  (tvnook.home exited with an error; see home.log)"
brave_gone() { ! brave_up; }
wait_for 20 brave_gone || {
    echo "  FAIL  the App is still open after Home"
    failures=$((failures + 1))
}
sleep 3
report 4-after-home

echo
if [ "${failures}" -eq 0 ]; then
    echo "ALL CHECKS PASSED"
    exit 0
fi
echo "${failures} STEP(S) FAILED. Screenshots and logs are in dev/out/"
exit 1
