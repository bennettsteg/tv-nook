"""Reboot and power off for the Settings Power page, through `systemctl`.

The `tv` user is not root: a narrow polkit rule (data/polkit/50-tv-nook.rules) lets it do exactly
these two things. The "Are you sure?" step belongs to the Settings page, not to this class.
"""

from tvnook import runner
from tvnook.runner import ActionError, run_checked

REBOOT = ["systemctl", "reboot"]
POWEROFF = ["systemctl", "poweroff"]


class PowerError(ActionError):
    """The machine could not be rebooted or powered off. The message is for the viewer."""


class Power:
    def __init__(self, *, run=runner.run):
        self._run = run

    def reboot(self):
        self._systemctl("Cannot reboot", REBOOT)

    def poweroff(self):
        self._systemctl("Cannot power off", POWEROFF)

    def _systemctl(self, what, command):
        run_checked(self._run, command, PowerError, what, timeout=15)
