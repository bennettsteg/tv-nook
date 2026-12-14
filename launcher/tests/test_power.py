"""Tests for Power: the `systemctl` calls behind the Settings Power page.

Seam: the Power class's public interface. A FakeRunner stands in for the subprocess
boundary: what comes out is the exact argument lists issued to the runner (a plain
list, so no shell is used) and the error raised when systemctl refuses. No systemd
is involved. (That polkit lets the `tv` user do this is checked in test_install_files.py.)
"""

import pytest

from tvnook.fake_runner import FakeRunner
from tvnook.power import Power, PowerError


def make():
    fake = FakeRunner()
    return Power(run=fake.run), fake


def test_reboot_runs_exactly_systemctl_reboot():
    power, fake = make()

    power.reboot()

    assert fake.calls == [["systemctl", "reboot"]]


def test_poweroff_runs_exactly_systemctl_poweroff():
    power, fake = make()

    power.poweroff()

    assert fake.calls == [["systemctl", "poweroff"]]


@pytest.mark.parametrize("action", ["reboot", "poweroff"])
def test_a_refusal_is_a_power_error_with_the_first_line_of_what_systemctl_said(action):
    fake = FakeRunner()
    fake.answer(
        ["systemctl", action],
        stderr="Call to Reboot failed: Access denied\nsecond line\n",
        returncode=1,
    )

    with pytest.raises(PowerError, match="Access denied") as error:
        getattr(Power(run=fake.run), action)()

    assert "second line" not in str(error.value)


def test_a_missing_systemctl_is_a_power_error():
    fake = FakeRunner()
    fake.answer(["systemctl", "reboot"], stderr="systemctl: command not found", returncode=127)

    with pytest.raises(PowerError, match="command not found"):
        Power(run=fake.run).reboot()
