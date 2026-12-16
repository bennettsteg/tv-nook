"""Lists, closes and watches windows through Sway's IPC (`swaymsg`), and enforces the one-App rule.

`python3 -m tvnook.sway` is the watcher the Sway config starts: it closes any window that is not
the Launcher, the debug terminal or the single App of a Tile.

The Launcher (app id `tv-nook-launcher`) can never be closed through this module. An App is a
window whose id is `brave-` plus a current Tile's hostname; if several look like Apps the oldest
stays. An unreadable Tiles file ends the watcher with exit 1 rather than closing every App, and
the respawn loop restarts it.

Open question (needs the real hardware; lives here only):
TODO(window identifier): what is the Sway `app_id` of a Brave App with a custom --user-data-dir and
     --profile-directory? Assumed `brave-<host>__<path>-<profile>`, so windows are matched on
     BRAVE_PREFIX plus the Tile's hostname only. If it differs, change is_app_window() and nothing
     else (check with `swaymsg -t get_tree | grep app_id`).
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

LAUNCHER_APP_ID = "tv-nook-launcher"  # the Launcher window must use this same id
DEBUG_TERMINAL_APP_ID = "tv-nook-debug"  # the debug terminal: the one-App rule leaves it alone
BRAVE_PREFIX = "brave-"  # what every Brave window's app_id starts with (see the TODO above)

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
        """Ask one window to close (Sway's `kill` is a polite request, not SIGKILL)."""
        if window.app_id == LAUNCHER_APP_ID:  # the one place every close goes through
            raise SwayError("Refusing to close the Launcher.")
        result = self._run(["swaymsg", f"[con_id={int(window.id)}]", "kill"], timeout=10)
        if result.returncode != 0:
            raise SwayError(f"Could not close window {window.id}: {result.stderr.strip()}")

    def enforce_one_app(self, tiles):
        """Close every window that is neither the Launcher nor the App of a current Tile.

        If several qualify as Apps the oldest stays. Returns the windows that were closed.
        """
        windows = self.windows()
        # The Browser setup window (brave://settings/..., see widevine.py) counts as an App too.
        hosts = {hostname_of(tile["url"]) for tile in tiles} | {hostname_of(WIDEVINE_SETTINGS_URL)}
        hosts -= {""}
        apps = [w for w in windows if is_app_window(w, hosts)]
        keep = min(apps, key=lambda w: w.id) if apps else None  # oldest App wins
        extras = [w for w in windows if w.app_id not in KEPT_APP_IDS and w != keep]
        for window in extras:
            self.close(window)
        return extras

    def wait_for_window_event(self, timeout):
        """Wait for the next window event. True if one came, False if the timeout passed first."""
        result = self._run(SUBSCRIBE, timeout=timeout)
        if result.returncode == 0:
            return True
        if result.returncode == runner.TIMED_OUT:
            return False
        raise SwayError(f"Could not watch Sway for new windows: {result.stderr.strip()}")

    def watch(self, load_tiles, *, timeout=5.0, stop=lambda: False):
        """Enforce the one-App rule now, then after every window event, until `stop()` is true.

        `load_tiles` is called each time so Tiles added or removed meanwhile count; the timeout
        re-checks even if an event slipped between two subscriptions.
        """
        while True:
            self.enforce_one_app(load_tiles())
            if stop():
                return
            self.wait_for_window_event(timeout)


def is_app_window(window, tile_hosts):
    """True if `window` looks like the App of a Tile whose URL host is in `tile_hosts`.

    The one place that knows the window identifier format (see the TODO at the top).
    """
    app_id = window.app_id.lower()
    if not app_id.startswith(BRAVE_PREFIX):
        return False
    rest = app_id[len(BRAVE_PREFIX) :]
    # The host must end exactly: "example.net" must not match "example.net.evil.com".
    return any(re.match(re.escape(host) + r"(?![a-z0-9.-])", rest) for host in tile_hosts)


def _walk(node):
    """Yield a Window for every leaf container that holds an application."""
    children = [*node.get("nodes", []), *node.get("floating_nodes", [])]
    for child in children:
        yield from _walk(child)
    if not children and node.get("type") in ("con", "floating_con"):
        # Wayland windows have an app_id; XWayland windows only have an X11 class.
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
    """Entry point of the one-App watcher. Returns 1 with a message if Sway or the Tiles file can't
    be read; an unreadable Tiles file ends the watcher instead of counting as "no Tiles"."""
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
