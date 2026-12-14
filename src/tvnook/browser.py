"""The Browser: opens and closes an App (a fullscreen Brave window for one Tile).

All Apps share one Brave data directory and differ only by the Tile id used as
the Profile directory (ADR-0002). Chromium runs a single browser process per data
directory, so closing an App means closing that one browser. Home closes the App
instead of hiding it (ADR-0001).

Every external command goes through the injected `run` function (runner.run in
production, a FakeRunner in tests), always as a list of arguments.

OPEN QUESTIONS (the only two for this module; both need the real hardware)
-------------------------------------------------------------------------
TODO(graceful close): does SIGTERM make Brave exit fully for the shared data
     directory, or can a helper process linger? close() already force-kills
     after the timeout, so the worst case is a few seconds' delay.
TODO(extra flags): which extra Brave flags give hardware video decoding on the
     target GPU (H.264, HEVC and VP9, not AV1)? The default in
     config/tv-nook.conf is empty until this is tested.
"""

import re
import time

from tvnook import runner
from tvnook.tiles import ID_PATTERN

BRAVE = "brave-browser"
PS = ["ps", "-eo", "pid=,args="]
PS_LINE = re.compile(r"^\s*(\d+)\s+(.*)$")


class BrowserError(RuntimeError):
    """The Browser could not do what was asked. The message is for the owner."""


def default_data_dir(config):
    """The shared Brave data directory, inside the configured user's home."""
    return f"/home/{config.user}/.config/tv-nook/browser"


class Browser:
    def __init__(
        self,
        config,
        data_dir,
        *,
        run=runner.run,
        sleep=time.sleep,
        close_timeout=5.0,
        poll_interval=0.5,
    ):
        self.config = config
        self.data_dir = data_dir
        self._run = run
        self._sleep = sleep
        self._attempts = max(1, int(close_timeout / poll_interval))
        self._interval = poll_interval

    # --- launching ---------------------------------------------------------

    def launch_command(self, tile_id, url):
        """The exact argument list that starts the App for a Tile.

        Never contains a sandbox-related flag: the Brave sandbox always stays on.
        """
        if not ID_PATTERN.fullmatch(tile_id):
            raise BrowserError(f"'{tile_id}' is not a valid Tile id.")
        if not url.startswith(("http://", "https://")):
            raise BrowserError("Only http and https addresses can be opened.")
        extra = list(self.config.brave_extra_flags)
        if any("sandbox" in flag.lower() for flag in extra):
            raise BrowserError("The Brave sandbox must stay on: remove it from the extra flags.")
        return [
            BRAVE,
            "--ozone-platform=wayland",
            f"--user-data-dir={self.data_dir}",
            f"--profile-directory={tile_id}",
            f"--app={url}",
            *extra,
        ]

    def launch(self, tile_id, url):
        """Open the App for a Tile, first making sure no stale browser is left.

        A lingering browser would swallow the new App (it would open as a window
        of the old process), so it is closed first.
        """
        command = self.launch_command(tile_id, url)  # refuse bad input before touching anything
        self.close()
        self._run(command, background=True)

    # --- closing -----------------------------------------------------------

    def close(self):
        """Close the browser for the data directory: ask nicely, then force.

        Returns "not running", "graceful" or "forced".
        """
        found = self._find()
        if not found:
            return "not running"
        main = [pid for pid, args in found if "--type=" not in args]
        if main:  # helper processes follow their main process; only it gets asked
            self._run(["kill", "-TERM", *main])
            for _ in range(self._attempts):
                self._sleep(self._interval)
                found = self._find()
                if not found:
                    return "graceful"
        killed = self._run(["kill", "-KILL", *[pid for pid, _ in found]])
        if killed.returncode != 0 and self._find():
            raise BrowserError("The browser is still running after being force-killed.")
        return "forced"

    # --- looking -----------------------------------------------------------

    def _find(self):
        """(pid, arguments) of every process started with our data directory."""
        listing = self._run(PS, timeout=10)
        if listing.returncode != 0:
            raise BrowserError("Could not read the process list; cannot tell if Brave is running.")
        wanted = f"--user-data-dir={self.data_dir}"
        found = []
        for line in listing.stdout.splitlines():
            match = PS_LINE.match(line)
            if match and wanted in match.group(2).split():
                found.append((match.group(1), match.group(2)))
        return found
