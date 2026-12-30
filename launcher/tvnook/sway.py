import argparse
import json
import re
import sys
from dataclasses import dataclass
from urllib.parse import urlsplit

from tvnook import runner
from tvnook.paths import TILES_FILE
from tvnook.tiles import TilesError, TilesStore
from tvnook.widevine import SETUP_APP_ID

# TODO(window identifier): is the app_id of a Brave App with a custom --user-data-dir really
#   `brave-<host>__<path>-<profile>`? If not, change is_app_window() only.
LAUNCHER_APP_ID = "tv-nook-launcher"
DEBUG_TERMINAL_APP_ID = "tv-nook-debug"
BRAVE_PREFIX = "brave-"

KEPT_APP_IDS = (LAUNCHER_APP_ID, DEBUG_TERMINAL_APP_ID)

GET_TREE = ["swaymsg", "-t", "get_tree", "-r"]
SUBSCRIBE = ["swaymsg", "-t", "subscribe", '["window"]']


class SwayError(RuntimeError):
    pass


@dataclass(frozen=True)
class Window:
    id: int
    app_id: str
    name: str
    focused: bool


class Sway:
    def __init__(self, *, run=runner.run):
        self._run = run

    def windows(self):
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
        if window.app_id == LAUNCHER_APP_ID:
            raise SwayError("Refusing to close the Launcher.")
        result = self._run(["swaymsg", f"[con_id={int(window.id)}]", "kill"], timeout=10)
        if result.returncode != 0:
            raise SwayError(f"Could not close window {window.id}: {result.stderr.strip()}")

    def enforce_one_app(self, tiles):
        windows = self.windows()
        hosts = {hostname_of(tile["url"]) for tile in tiles} - {""}
        apps = [w for w in windows if is_app_window(w, hosts)]
        keep = min(apps, key=lambda w: w.id) if apps else None
        extras = [w for w in windows if w.app_id not in KEPT_APP_IDS and w != keep]
        for window in extras:
            self.close(window)
        return extras

    def wait_for_window_event(self, timeout):
        result = self._run(SUBSCRIBE, timeout=timeout)
        if result.returncode == 0:
            return True
        if result.returncode == runner.TIMED_OUT:
            return False
        raise SwayError(f"Could not watch Sway for new windows: {result.stderr.strip()}")

    def watch(self, load_tiles, *, timeout=5.0, stop=lambda: False):
        while True:
            self.enforce_one_app(load_tiles())
            if stop():
                return
            self.wait_for_window_event(timeout)


def is_app_window(window, tile_hosts):
    app_id = window.app_id.lower()
    if app_id == SETUP_APP_ID:
        return True
    if not app_id.startswith(BRAVE_PREFIX):
        return False
    rest = app_id[len(BRAVE_PREFIX) :]
    return any(re.match(re.escape(host) + r"(?![a-z0-9.-])", rest) for host in tile_hosts)


def _walk(node):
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
    return (urlsplit(url).hostname or "").lower()


def main(argv=None, *, run=runner.run, tiles_file=TILES_FILE, stop=lambda: False):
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
