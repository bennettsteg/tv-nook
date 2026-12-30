import sys
import time

from tvnook import runner
from tvnook.browser import Browser, BrowserError, default_data_dir
from tvnook.config import DEFAULT_PATH, ConfigError, load_config
from tvnook.sway import LAUNCHER_APP_ID, Sway, SwayError


def _other_windows(sway):
    return [w for w in sway.windows() if w.app_id != LAUNCHER_APP_ID]


def home(sway, browser, *, sleep=time.sleep, timeout=3.0, interval=0.5):
    others = _other_windows(sway)
    if not others:
        return "already home"
    for window in others:
        sway.close(window)

    left = others
    for _ in range(max(1, int(timeout / interval))):
        sleep(interval)
        left = _other_windows(sway)
        if not left:
            break

    browser_outcome = browser.close()
    return "forced" if left or browser_outcome == "forced" else "closed"


def main(run=runner.run, sleep=time.sleep, config_path=DEFAULT_PATH):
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
