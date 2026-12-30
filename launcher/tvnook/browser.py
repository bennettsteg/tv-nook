import re
import time
from typing import NamedTuple

from tvnook import runner
from tvnook.runner import ActionError
from tvnook.tiles import ID_PATTERN
from tvnook.widevine import SETUP_APP_ID

# TODO(graceful close): does SIGTERM make Brave exit fully, or can a helper linger?
# TODO(extra flags): which flags give hardware video decoding on the target GPU?
BRAVE = "brave-browser"
PS = ["ps", "-eo", "pid=,args="]
PS_LINE = re.compile(r"^\s*(\d+)\s+(.*)$")
SETUP_PROFILE = "_setup"
SETUP_URL = re.compile(r"brave://[a-z]+(/[a-z0-9_-]+)*")


class BrowserError(ActionError):
    pass


class Process(NamedTuple):
    pid: str
    args: str


def system_home_of(user):
    try:
        import pwd

        return pwd.getpwnam(user).pw_dir
    except (ImportError, KeyError):
        return None


def default_data_dir(config, *, home_of=system_home_of):
    home = home_of(config.user)
    if not home or not home.startswith("/"):
        home = f"/home/{config.user}"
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
        self._attempts = max(1, int(close_timeout / poll_interval))
        self._interval = poll_interval

    def launch_command(self, tile_id, url):
        if not ID_PATTERN.fullmatch(tile_id):
            raise BrowserError(f"'{tile_id}' is not a valid Tile id.")
        if not url.startswith(("http://", "https://")):
            raise BrowserError("Only http and https addresses can be opened.")
        return self._command(tile_id, url)

    def launch(self, tile_id, url):
        self._start(self.launch_command(tile_id, url))

    def setup_command(self, url):
        if not SETUP_URL.fullmatch(url):
            raise BrowserError("Only the browser's own settings pages can be opened here.")
        return self._command(SETUP_PROFILE, url, app_id=SETUP_APP_ID)

    def launch_setup(self, url):
        self._start(self.setup_command(url))

    def _command(self, profile, url, *, app_id=None):
        extra = list(self.config.brave_extra_flags)
        if any("sandbox" in flag.lower() for flag in extra):
            raise BrowserError("The Brave sandbox must stay on: remove it from the extra flags.")
        return [
            BRAVE,
            "--ozone-platform=wayland",
            f"--user-data-dir={self.data_dir}",
            f"--profile-directory={profile}",
            # Kiosk: no "exit fullscreen" button when the pointer reaches the top, and F11 and
            # Esc cannot leave fullscreen. Without it, either one turns the window into a normal
            # one, which Sway then tiles next to the Launcher.
            "--kiosk",
            f"--app={url}",
            *([f"--class={app_id}"] if app_id else []),
            *extra,
        ]

    def _start(self, command):
        self.close()
        self._run(command, background=True)

    def close(self):
        found = self._find()
        if not found:
            return "not running"
        main = [process.pid for process in found if "--type=" not in process.args]
        if main:
            self._run(["kill", "-TERM", *main])
            for _ in range(self._attempts):
                self._sleep(self._interval)
                found = self._find()
                if not found:
                    return "graceful"
        killed = self._run(["kill", "-KILL", *[process.pid for process in found]])
        if killed.returncode != 0 and self._find():
            raise BrowserError("The browser is still running after being force-killed.")
        return "forced"

    def _find(self):
        listing = self._run(PS, timeout=10)
        if listing.returncode != 0:
            raise BrowserError("Could not read the process list; cannot tell if Brave is running.")
        wanted = f"--user-data-dir={self.data_dir}"
        found = []
        for line in listing.stdout.splitlines():
            match = PS_LINE.match(line)
            if match and wanted in match.group(2).split():
                found.append(Process(match.group(1), match.group(2)))
        return found
