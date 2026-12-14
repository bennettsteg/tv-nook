"""The Close command: closes the focused window gracefully. Never the Launcher.

Run by a Sway key binding:  bindsym <key> exec python3 -m tvnook.close
It asks the window to close (a polite request); it never kills a process. Use Home
to leave an App for good, even a frozen one.
"""

import sys

from tvnook import runner
from tvnook.sway import LAUNCHER_APP_ID, Sway, SwayError


def close_focused(sway):
    """Close the focused window unless it is the Launcher (or nothing is focused).

    Returns "closed" or "nothing to close".
    """
    for window in sway.windows():
        if window.focused:
            if window.app_id == LAUNCHER_APP_ID:
                return "nothing to close"
            sway.close(window)
            return "closed"
    return "nothing to close"


def main(run=runner.run):
    """Entry point. Returns the exit code: 0 when done, 1 with a message on stderr."""
    try:
        close_focused(Sway(run=run))
    except SwayError as error:
        print(f"tv-nook close: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
