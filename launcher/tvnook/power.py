"""Power: reboot and poweroff behind the Settings Power page, through `systemctl`.

The `tv` user is not root. `systemctl reboot` and `systemctl poweroff` ask systemd-logind
over D-Bus, and a narrow polkit rule (data/polkit/50-tv-nook.rules) answers "yes" to
exactly those two requests and nothing else, so the Launcher needs no other rights and no
sudo. Every command goes through the injected `run` function (runner.run in production,
a FakeRunner in tests), always as a list of arguments, never through a shell.

The "Are you sure?" step is the Settings page's job (settings_model.py), not this class's.
"""

from tvnook import runner

REBOOT = ["systemctl", "reboot"]
POWEROFF = ["systemctl", "poweroff"]


class PowerError(RuntimeError):
    """The machine could not be rebooted or powered off. The message is for the viewer."""


class Power:
    def __init__(self, *, run=runner.run):
        self._run = run

    def reboot(self):
        self._systemctl("Cannot reboot", REBOOT)

    def poweroff(self):
        self._systemctl("Cannot power off", POWEROFF)

    def _systemctl(self, what, command):
        result = self._run(command, timeout=15)
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            raise PowerError(f"{what}: {detail[0]}" if detail else what)
