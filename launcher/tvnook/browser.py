"""The Browser: opens and closes an App (a fullscreen Brave window for one Tile).

All Apps share one Brave data directory and differ only by the Profile folder named after the Tile
id (ADR-0002). Chromium runs one process per data directory, so closing an App closes that browser.

`launch()` first closes any lingering browser, then starts `brave-browser --kiosk --app=<url>` with
the Tile's Profile; an extra flag mentioning `sandbox` is refused. `close()` sends `kill -TERM` to
the main process of the shared data directory, waits, then force-kills what is left.

Open questions (need the real hardware; each lives here only):
TODO(graceful close): does SIGTERM make Brave exit fully, or can a helper linger? close()
     force-kills after the timeout, so the worst case is a few seconds' delay.
TODO(extra flags): which extra flags give hardware video decoding on the target GPU? The default in
     config/tv-nook.conf is empty until this is tested.
"""

import re
import time
from typing import NamedTuple

from tvnook import runner
from tvnook.runner import ActionError
from tvnook.tiles import ID_PATTERN
from tvnook.widevine import SETUP_APP_ID

BRAVE = "brave-browser"
PS = ["ps", "-eo", "pid=,args="]  # every process: pid and its arguments
PS_LINE = re.compile(r"^\s*(\d+)\s+(.*)$")
# The Browser setup window's Profile; Tile ids never contain "_", so no Tile can have it.
SETUP_PROFILE = "_setup"
SETUP_URL = re.compile(r"brave://[a-z]+(/[a-z0-9_-]+)*")  # only the browser's own pages


class BrowserError(ActionError):
    """The Browser could not do what was asked. The message is for the owner."""


class Process(NamedTuple):
    pid: str
    args: str


def system_home_of(user):
    """The home folder of `user` from the system's user database, or None if unknown."""
    try:
        import pwd  # Unix only; missing on Windows, where the tests run

        return pwd.getpwnam(user).pw_dir
    except (ImportError, KeyError):
        return None


def default_data_dir(config, *, home_of=system_home_of):
    """The shared Brave data directory, inside the configured user's home."""
    home = home_of(config.user)  # the system's home for the user, which may not be /home/<user>
    if not home or not home.startswith("/"):
        home = f"/home/{config.user}"  # the user is unknown to the system
    return f"{home.rstrip('/')}/.config/tv-nook/browser"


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
        self._attempts = max(1, int(close_timeout / poll_interval))  # polls before force-killing
        self._interval = poll_interval

    # --- launching ---------------------------------------------------------

    def launch_command(self, tile_id, url):
        """The exact argument list that starts the App for a Tile."""
        if not ID_PATTERN.fullmatch(tile_id):  # the id becomes a folder name
            raise BrowserError(f"'{tile_id}' is not a valid Tile id.")
        if not url.startswith(("http://", "https://")):
            raise BrowserError("Only http and https addresses can be opened.")
        return self._command(tile_id, url)

    def launch(self, tile_id, url):
        """Open the App for a Tile, closing any browser still running first."""
        self._start(self.launch_command(tile_id, url))

    def setup_command(self, url):
        """The argument list that opens one of the browser's own pages (`brave://...`).

        It uses SETUP_PROFILE, so it never touches a Tile's logins.
        """
        if not SETUP_URL.fullmatch(url):
            raise BrowserError("Only the browser's own settings pages can be opened here.")
        return self._command(SETUP_PROFILE, url, app_id=SETUP_APP_ID)

    def launch_setup(self, url):
        """Open one of the browser's own pages as the App (the same way as `launch`)."""
        self._start(self.setup_command(url))

    def _command(self, profile, url, *, app_id=None):
        extra = list(self.config.brave_extra_flags)
        if any("sandbox" in flag.lower() for flag in extra):  # the sandbox always stays on
            raise BrowserError("The Brave sandbox must stay on: remove it from the extra flags.")
        return [
            BRAVE,
            "--ozone-platform=wayland",  # run natively on Sway, not through XWayland
            f"--user-data-dir={self.data_dir}",  # shared by all Apps
            f"--profile-directory={profile}",  # one Profile (logins) per Tile
            # Kiosk: no "exit fullscreen" button when the pointer reaches the top, and F11 and
            # Esc cannot leave fullscreen. Without it, either one turns the window into a normal
            # one, which Sway then tiles next to the Launcher.
            "--kiosk",
            f"--app={url}",  # a window with no tabs or address bar
            *(
                [f"--class={app_id}"] if app_id else []
            ),  # the window's Sway app id (see widevine.py)
            *extra,
        ]

    def _start(self, command):
        self.close()  # bad input was refused above, before anything is touched
        self._run(command, background=True)

    # --- closing -----------------------------------------------------------

    def close(self):
        """Close the browser for the data directory, politely first. Returns "not running",
        "graceful" or "forced"."""
        found = self._find()
        if not found:
            return "not running"
        main = [process.pid for process in found if "--type=" not in process.args]
        if main:  # helper processes follow their main process; only it gets asked
            self._run(["kill", "-TERM", *main])
            for _ in range(self._attempts):
                self._sleep(self._interval)
                found = self._find()
                if not found:
                    return "graceful"
        # Still running after the wait: force it.
        killed = self._run(["kill", "-KILL", *[process.pid for process in found]])
        if killed.returncode != 0 and self._find():
            raise BrowserError("The browser is still running after being force-killed.")
        return "forced"

    # --- looking -----------------------------------------------------------

    def _find(self):
        """A Process (pid, arguments) for every process started with our data directory."""
        listing = self._run(PS, timeout=10)
        if listing.returncode != 0:
            raise BrowserError("Could not read the process list; cannot tell if Brave is running.")
        wanted = f"--user-data-dir={self.data_dir}"  # only our browser, not other Brave windows
        found = []
        for line in listing.stdout.splitlines():
            match = PS_LINE.match(line)
            if match and wanted in match.group(2).split():
                found.append(Process(match.group(1), match.group(2)))
        return found
