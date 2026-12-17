"""Update TV Nook from the Settings Update row, through the root update helper (ADR-0004).

The `tv` user is not root: a sudoers rule lets it run exactly `/usr/lib/tv-nook/tv-nook-update`,
with no arguments. The helper downloads the latest release, installs it if it is newer and
restarts the session, which also ends this Launcher. It answers with one line on stdout:
`up-to-date VERSION` or `installed VERSION`. The "Are you sure?" step belongs to the Settings page.
"""

from typing import NamedTuple

from tvnook import runner
from tvnook.paths import UPDATE_FILE
from tvnook.runner import ActionError, describe_failure

UPDATE_SECONDS = 1800  # download plus install; the helper has its own, shorter limits inside


class UpdateError(ActionError):
    """The update did not happen. The message is for the viewer."""


class Outcome(NamedTuple):
    updated: bool  # False: this is already the latest release, nothing was installed
    version: str


class Update:
    def __init__(self, *, run=runner.run, helper_file=UPDATE_FILE):
        self._run = run
        self._helper_file = helper_file

    def run(self):
        """Update now. Raises UpdateError on a failure; a successful install usually restarts the
        whole session before this returns."""
        # -n: never ask for a password (nobody can type one); fail instead.
        result = self._run(["sudo", "-n", self._helper_file], timeout=UPDATE_SECONDS)
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            # The helper's own message already says what failed; a sudo refusal says little.
            message = detail[-1].removeprefix("tv-nook-update: ") if detail else ""
            raise UpdateError(message or describe_failure("Cannot update", result))
        return _parse(result.stdout)


def _parse(stdout):
    """The Outcome from the helper's last line, e.g. "installed 0.1.4"."""
    words = (stdout.strip().splitlines() or [""])[-1].split()
    if len(words) == 2 and words[0] in ("up-to-date", "installed"):
        return Outcome(updated=words[0] == "installed", version=words[1])
    raise UpdateError("The update helper gave an answer TV Nook cannot read")
