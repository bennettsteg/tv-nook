from typing import NamedTuple

from tvnook import runner
from tvnook.paths import UPDATE_FILE
from tvnook.runner import ActionError, describe_failure

UPDATE_SECONDS = 1800
VERSION_COMMAND = ["dpkg-query", "-W", "-f=${Version}", "tv-nook"]


class UpdateError(ActionError):
    pass


class Outcome(NamedTuple):
    updated: bool
    version: str


class Update:
    def __init__(self, *, run=runner.run, helper_file=UPDATE_FILE):
        self._run = run
        self._helper_file = helper_file

    def version(self):
        result = self._run(VERSION_COMMAND, timeout=10)
        return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else ""

    def run(self):
        result = self._run(["sudo", "-n", self._helper_file], timeout=UPDATE_SECONDS)
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            message = detail[-1].removeprefix("tv-nook-update: ") if detail else ""
            raise UpdateError(message or describe_failure("Cannot update", result))
        return _parse(result.stdout)


def _parse(stdout):
    words = (stdout.strip().splitlines() or [""])[-1].split()
    if len(words) == 2 and words[0] in ("up-to-date", "installed"):
        return Outcome(updated=words[0] == "installed", version=words[1])
    raise UpdateError("The update helper gave an answer TV Nook cannot read")
