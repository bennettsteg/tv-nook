import sys

from tvnook import runner
from tvnook.sway import LAUNCHER_APP_ID, Sway, SwayError


def close_focused(sway):
    for window in sway.windows():
        if window.focused:
            if window.app_id == LAUNCHER_APP_ID:
                return "nothing to close"
            sway.close(window)
            return "closed"
    return "nothing to close"


def main(run=runner.run):
    try:
        close_focused(Sway(run=run))
    except SwayError as error:
        print(f"tv-nook close: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
