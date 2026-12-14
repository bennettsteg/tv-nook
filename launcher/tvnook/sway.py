"""Sway: lists, closes and watches windows through Sway's IPC (`swaymsg`).

Every command goes through the injected `run` function (runner.run in production,
a FakeRunner in tests), always as a list of arguments, never through a shell.

OPEN QUESTION (the only one for this module; it needs the real hardware)
-----------------------------------------------------------------------
TODO(window identifier): what exactly is the Sway `app_id` of a Brave App opened with
     a custom --user-data-dir and --profile-directory? Brave names app-mode windows
     `brave-<host>__<path>-<profile directory>`, but this is unverified. So windows
     are matched on the general prefix BRAVE_PREFIX plus the Tile's hostname, never
     on a fixed suffix. If the real format differs, change is_app_window() below and
     nothing else. (Check with: swaymsg -t get_tree | grep app_id)
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from urllib.parse import urlsplit

from tvnook import runner
from tvnook.paths import TILES_FILE
from tvnook.tiles import TilesError, TilesStore
from tvnook.widevine import WIDEVINE_SETTINGS_URL

# The Launcher's Sway app_id. The Launcher (GTK4) must set the same application id.
LAUNCHER_APP_ID = "tv-nook-launcher"
# The debug terminal's app_id. The Sway config starts it with `foot --app-id <this>`, and
# the one-App rule leaves it alone so the owner can fix the machine from the sofa. Home
# still closes it, like any window that is not the Launcher.
DEBUG_TERMINAL_APP_ID = "tv-nook-debug"
# What every Brave window's app_id starts with (see the TODO above).
BRAVE_PREFIX = "brave-"

KEPT_APP_IDS = (LAUNCHER_APP_ID, DEBUG_TERMINAL_APP_ID)

GET_TREE = ["swaymsg", "-t", "get_tree", "-r"]
SUBSCRIBE = ["swaymsg", "-t", "subscribe", '["window"]']


class SwayError(RuntimeError):
    """Sway did not answer as expected. The message is for the owner."""


@dataclass(frozen=True)
class Window:
    id: int  # Sway's container id; what `[con_id=N]` selects
    app_id: str  # Wayland app_id, or the X11 class for an XWayland window
    name: str
    focused: bool


class Sway:
    def __init__(self, *, run=runner.run):
        self._run = run

    def windows(self):
        """Every window Sway knows about, tiled or floating, in tree order."""
        result = self._run(GET_TREE, timeout=10)
        if result.returncode != 0:
            raise SwayError(f"Could not ask Sway for its windows: {result.stderr.strip()}")
        try:
            root = json.loads(result.stdout)
        except ValueError:
            raise SwayError("Sway's window tree could not be read (not JSON).") from None
        return list(_walk(root))

    def close(self, window):
        """Ask one window to close (Sway's `kill`: a polite close request, not SIGKILL).

        Refuses the Launcher here, in the one place every close goes through, so no
        caller can close it by mistake.
        """
        if window.app_id == LAUNCHER_APP_ID:
            raise SwayError("Refusing to close the Launcher.")
        result = self._run(["swaymsg", f"[con_id={int(window.id)}]", "kill"], timeout=10)
        if result.returncode != 0:
            raise SwayError(f"Could not close window {window.id}: {result.stderr.strip()}")

    def enforce_one_app(self, tiles):
        """Close every window that is neither the Launcher nor the App of a current Tile.

        If several windows qualify as Apps, the oldest (lowest id) stays: at most one
        App exists at a time. Returns the windows that were closed.
        """
        windows = self.windows()
        # The Browser setup window (brave://settings/..., see widevine.py) counts as an App too.
        hosts = {hostname_of(tile["url"]) for tile in tiles} | {hostname_of(WIDEVINE_SETTINGS_URL)}
        hosts -= {""}
        apps = [w for w in windows if is_app_window(w, hosts)]
        keep = min(apps, key=lambda w: w.id) if apps else None
        extras = [w for w in windows if w.app_id not in KEPT_APP_IDS and w != keep]
        for window in extras:
            self.close(window)
        return extras

    def wait_for_window_event(self, timeout):
        """Wait for the next window event (new, closed, focus, title...).

        `swaymsg -t subscribe` without `-m` prints the first event and exits, so the
        runner's timeout is all the control needed. True if an event came, False if
        the timeout passed first.
        """
        result = self._run(SUBSCRIBE, timeout=timeout)
        if result.returncode == 0:
            return True
        if result.returncode == runner.TIMED_OUT:
            return False
        raise SwayError(f"Could not watch Sway for new windows: {result.stderr.strip()}")

    def watch(self, load_tiles, *, timeout=5.0, stop=lambda: False):
        """Enforce the one-App rule now, then again after every window event.

        `load_tiles` is called each time so a Tile added or removed meanwhile counts.
        The timeout is a safety net: even if an event slipped between two
        subscriptions, the windows are checked again within `timeout` seconds.
        Runs until `stop()` is true (never, in production; the service restarts it).
        """
        while True:
            self.enforce_one_app(load_tiles())
            if stop():
                return
            self.wait_for_window_event(timeout)


def is_app_window(window, tile_hosts):
    """True if `window` looks like the App of a Tile whose URL host is in `tile_hosts`.

    This is the one place that knows the window identifier format (see the TODO at
    the top of the file): the BRAVE_PREFIX, then the Tile's hostname, then anything.
    """
    app_id = window.app_id.lower()
    if not app_id.startswith(BRAVE_PREFIX):
        return False
    rest = app_id[len(BRAVE_PREFIX) :]
    # The host must end where the next part starts, so "example.net" does not match
    # a window for "example.net.evil.com" or "ads.example.net".
    return any(re.match(re.escape(host) + r"(?![a-z0-9.-])", rest) for host in tile_hosts)


def _walk(node):
    """Yield a Window for every leaf container that holds an application."""
    children = [*node.get("nodes", []), *node.get("floating_nodes", [])]
    for child in children:
        yield from _walk(child)
    if not children and node.get("type") in ("con", "floating_con"):
        app_id = node.get("app_id") or (node.get("window_properties") or {}).get("class") or ""
        yield Window(
            id=node["id"],
            app_id=app_id,
            name=node.get("name") or "",
            focused=bool(node.get("focused")),
        )


def hostname_of(url):
    """The lowercase hostname in `url` (no port), or "" if there is none."""
    return (urlsplit(url).hostname or "").lower()


def main(argv=None, *, run=runner.run, tiles_file=TILES_FILE, stop=lambda: False):
    """Entry point of the one-App watcher: `python3 -m tvnook.sway`.

    The Sway config starts it through the respawn loop. It runs until Sway goes away.
    Returns an exit code (never, in production, unless something is wrong): 1 with a
    message on stderr if Sway or the Tiles file cannot be read. An unreadable Tiles
    file ends the watcher rather than counting as "no Tiles", which would close every App.
    """
    parser = argparse.ArgumentParser(
        description="Close every window that is not the Launcher or the one App of a Tile."
    )
    parser.add_argument("--tiles", default=str(tiles_file), help="Tiles file to read")
    args = parser.parse_args(argv)
    store = TilesStore(args.tiles)
    try:
        Sway(run=run).watch(store.load, stop=stop)
    except (SwayError, TilesError) as error:
        print(f"tv-nook sway watcher: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
