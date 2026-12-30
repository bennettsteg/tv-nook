from tvnook import runner
from tvnook.runner import ActionError, run_checked

REBOOT = ["systemctl", "reboot"]
POWEROFF = ["systemctl", "poweroff"]


class PowerError(ActionError):
    pass


class Power:
    def __init__(self, *, run=runner.run):
        self._run = run

    def reboot(self):
        self._systemctl("Cannot reboot", REBOOT)

    def poweroff(self):
        self._systemctl("Cannot power off", POWEROFF)

    def _systemctl(self, what, command):
        run_checked(self._run, command, PowerError, what, timeout=15)
