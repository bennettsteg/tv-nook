"""The Home command: close the running App and show the Launcher (ADR-0001).

Run by a Sway key binding:  bindsym XF86HomePage exec python3 -m tvnook.home

1. Look at the windows. If only the Launcher is there, do nothing (so pressing Home
   twice is harmless).
2. Ask every other window to close, politely, through Sway.
3. Wait a few seconds for them to go.
4. Ask the Browser to finish the job: it checks for a leftover Brave and, if one is
   still there, asks it to quit and then force-kills it. Audio stops with it.
"""

import sys
import time

from tvnook import runner
from tvnook.browser import Browser, BrowserError, default_data_dir
from tvnook.config import DEFAULT_PATH, ConfigError, load_config
from tvnook.sway import LAUNCHER_APP_ID, Sway, SwayError


def home(sway, browser, *, sleep=time.sleep, timeout=3.0, interval=0.5):
    """Go Home. Returns "already home", "closed" or "forced" (Brave had to be killed)."""
    others = [w for w in sway.windows() if w.app_id != LAUNCHER_APP_ID]
    if not others:
        return "already home"
    for window in others:
        sway.close(window)

    left = others
    for _ in range(max(1, int(timeout / interval))):
        sleep(interval)
        left = [w for w in sway.windows() if w.app_id != LAUNCHER_APP_ID]
        if not left:
            break

    # Windows are gone (or refused to go): either way make sure no Brave lingers.
    browser_outcome = browser.close()
    return "forced" if left or browser_outcome == "forced" else "closed"


def main(run=runner.run, sleep=time.sleep, config_path=DEFAULT_PATH):
    """Entry point. Returns the exit code: 0 when done, 1 with a message on stderr."""
    try:
        config = load_config(config_path)
        browser = Browser(config, default_data_dir(config), run=run, sleep=sleep)
        home(Sway(run=run), browser, sleep=sleep)
    except (SwayError, BrowserError, ConfigError) as error:
        print(f"tv-nook home: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
