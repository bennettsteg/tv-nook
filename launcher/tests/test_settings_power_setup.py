"""Tests for the Settings Power page, the Browser setup button and which pages show.

Seam: the SettingsModel's public interface through key names, with Power and Browser on
a FakeRunner (as in test_settings_model.py), plus `make_settings()` for the container
rule. What comes out is the rows, the message, and the exact `systemctl`, Brave and
`systemd-detect-virt` argument lists. No GTK, systemd or Brave is involved.
"""

import pytest

from tvnook.browser import Browser, default_data_dir
from tvnook.config import Config
from tvnook.container import DETECT
from tvnook.fake_runner import FakeRunner
from tvnook.power import Power
from tvnook.settings_model import SettingsModel, make_settings

REBOOT = ["systemctl", "reboot"]
POWEROFF = ["systemctl", "poweroff"]
PS = ["ps", "-eo", "pid=,args="]


def make(*, power=True, browser=False):
    fake = FakeRunner()
    config = Config()
    model = SettingsModel(
        power=Power(run=fake.run) if power else None,
        browser=Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
        if browser
        else None,
    )
    model.open()
    return model, fake


def labels(model):
    return [row.label for row in model.rows]


def press(model, *keys):
    for key in keys:
        model.press(key)


def to_power(model):
    press(model, "Down", "Return")  # the menu is Sound, Power, Back


def test_the_power_page_lists_reboot_power_off_and_back():
    model, fake = make()

    to_power(model)

    assert model.title == "Power"
    assert labels(model) == ["Reboot", "Power off", "Back"]
    assert fake.calls == []


@pytest.mark.parametrize(
    ("downs", "command", "yes"),
    [(0, REBOOT, "Yes, reboot"), (1, POWEROFF, "Yes, power off")],
)
def test_reboot_and_power_off_each_ask_are_you_sure_before_running_anything(downs, command, yes):
    model, fake = make()
    to_power(model)
    press(model, *["Down"] * downs, "Return")

    assert model.title == "Are you sure?"
    assert labels(model) == ["No, go back", yes]
    assert model.selected == 0  # the safe answer is highlighted
    assert fake.calls == []

    press(model, "Down", "Return")  # Yes

    assert fake.calls == [command]


def test_a_stray_enter_on_the_confirmation_does_not_run_anything():
    model, fake = make()
    to_power(model)

    press(model, "Return", "Return")  # Reboot, then Enter on the highlighted "No"

    assert fake.calls == []
    assert model.title == "Power"
    assert model.selected == 0


def test_escape_on_the_confirmation_goes_back_to_the_power_page_on_the_same_row():
    model, fake = make()
    to_power(model)
    press(model, "Down", "Return")  # Power off

    press(model, "Escape")

    assert model.title == "Power"
    assert model.selected == 1
    assert fake.calls == []


def test_a_confirmed_action_says_what_is_happening():
    model, _ = make()
    to_power(model)

    press(model, "Return", "Down", "Return")

    assert model.message == "Rebooting now."
    assert model.title == "Power"


def test_a_refusal_shows_the_message_and_stays_on_the_power_page():
    model, fake = make()
    fake.answer(POWEROFF, stderr="Call to PowerOff failed: Access denied\n", returncode=1)
    to_power(model)

    press(model, "Down", "Return", "Down", "Return")

    assert "Access denied" in model.message
    assert model.title == "Power"
    assert model.is_open


def test_a_click_needs_the_same_two_steps():
    model, fake = make()
    to_power(model)

    model.click(0)
    assert fake.calls == []
    model.click(1)

    assert fake.calls == [REBOOT]


def test_escape_from_power_goes_back_to_the_menu_with_power_highlighted():
    model, _ = make()
    to_power(model)

    press(model, "Escape")

    assert model.title == "Settings"
    assert model.selected == 1


def test_the_power_page_is_not_in_the_menu_without_a_power():
    model, _ = make(power=False)

    assert labels(model) == ["Sound", "Back"]


# --- Browser setup ----------------------------------------------------------------


def test_the_browser_setup_button_opens_the_widevine_settings_page():
    model, fake = make(power=False, browser=True)
    assert labels(model) == ["Sound", "Browser setup", "Back"]

    press(model, "Down", "Return")

    assert fake.calls == [
        PS,
        [
            "brave-browser",
            "--ozone-platform=wayland",
            f"--user-data-dir={default_data_dir(Config())}",
            "--profile-directory=_setup",
            "--kiosk",
            "--app=brave://settings/extensions",
            "--class=tv-nook-setup",
        ],
    ]
    assert model.is_open  # Settings is still there underneath, as with any App


def test_a_browser_that_cannot_be_started_shows_a_message_not_a_crash():
    model, fake = make(power=False, browser=True)
    fake.answer(PS, stderr="ps: broken\n", returncode=1)

    press(model, "Down", "Return")

    assert "process list" in model.message
    assert model.is_open


def test_the_menu_order_is_sound_wifi_power_browser_setup_back():
    fake = FakeRunner()
    config = Config()
    model = SettingsModel(
        wifi=object(),
        power=Power(run=fake.run),
        browser=Browser(config, "/x", run=fake.run),
    )

    model.open()

    assert labels(model) == ["Sound", "Wi-Fi", "Power", "Browser setup", "Back"]


# --- which pages show -------------------------------------------------------------


def menu_of(*, detect_stdout, detect_code):
    fake = FakeRunner()
    fake.answer(DETECT, stdout=detect_stdout, returncode=detect_code)
    config = Config()
    browser = Browser(config, default_data_dir(config), run=fake.run)
    model = make_settings(browser, run=fake.run)
    model.open()
    return labels(model), fake


def test_on_bare_metal_every_page_shows():
    menu, fake = menu_of(detect_stdout="none\n", detect_code=1)

    assert menu == ["Sound", "Wi-Fi", "Power", "Browser setup", "Update", "Back"]
    assert fake.calls == [DETECT]


def test_in_a_container_the_wifi_page_is_hidden_but_the_rest_stays():
    menu, _ = menu_of(detect_stdout="lxc\n", detect_code=0)

    assert menu == ["Sound", "Power", "Browser setup", "Update", "Back"]


def test_when_the_container_check_fails_the_wifi_page_is_hidden_too():
    menu, _ = menu_of(detect_stdout="", detect_code=127)

    assert "Wi-Fi" not in menu
