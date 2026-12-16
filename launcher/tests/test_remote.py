"""Tests for the remote setup: find the remote among Sway's inputs by the ids in the config.

Seam: the subprocess boundary. A FakeRunner returns a canned `swaymsg -t get_inputs` answer
and the tests assert on the exact argument lists. The config file is a real one in tmp_path.
"""

import json

from tvnook.fake_runner import FakeRunner
from tvnook.remote import main

GET_INPUTS = ["swaymsg", "-t", "get_inputs", "-r"]

# Sway names an input "<vendor>:<product>:<name>" with the ids in DECIMAL. These two are
# 0x1a2c = 6700 and 0x4c52 = 19538.
REMOTE_KEYBOARD = "6700:19538:Rii_Mini_Keyboard"
REMOTE_MOUSE = "6700:19538:Rii_Mini_Mouse"
OTHER = "1133:16405:Logitech_USB_Receiver"


def inputs(*identifiers):
    return json.dumps([{"identifier": i, "type": "keyboard"} for i in identifiers])


def config_file(tmp_path, vendor="1a2c", product="4c52"):
    path = tmp_path / "tv-nook.conf"
    path.write_text(
        f'TV_REMOTE_VENDOR_ID="{vendor}"\nTV_REMOTE_PRODUCT_ID="{product}"\n', encoding="utf-8"
    )
    return path


def enable(identifier):
    return ["swaymsg", "input", identifier, "events", "enabled"]


def test_every_input_of_the_remote_is_enabled_and_other_devices_are_left_alone(tmp_path):
    fake = FakeRunner()
    fake.answer(GET_INPUTS, stdout=inputs(OTHER, REMOTE_KEYBOARD, REMOTE_MOUSE))

    code = main([], run=fake.run, config_path=config_file(tmp_path))

    assert code == 0
    assert fake.calls == [GET_INPUTS, enable(REMOTE_KEYBOARD), enable(REMOTE_MOUSE)]


def test_ids_in_capitals_in_the_config_find_the_same_remote(tmp_path):
    fake = FakeRunner()
    fake.answer(GET_INPUTS, stdout=inputs(REMOTE_KEYBOARD))

    main([], run=fake.run, config_path=config_file(tmp_path, "1A2C", "4C52"))

    assert fake.calls == [GET_INPUTS, enable(REMOTE_KEYBOARD)]


def test_a_remote_that_is_not_plugged_in_is_not_an_error(tmp_path, capsys):
    fake = FakeRunner()
    fake.answer(GET_INPUTS, stdout=inputs(OTHER))

    code = main([], run=fake.run, config_path=config_file(tmp_path))

    assert code == 0
    assert fake.calls == [GET_INPUTS]
    assert "not found" in capsys.readouterr().err


def test_with_no_ids_in_the_config_sway_is_not_even_asked(tmp_path):
    fake = FakeRunner()

    code = main([], run=fake.run, config_path=config_file(tmp_path, "", ""))

    assert code == 0
    assert fake.calls == []


def test_a_failing_swaymsg_is_reported_and_exits_with_an_error(tmp_path, capsys):
    fake = FakeRunner()
    fake.answer(GET_INPUTS, returncode=1, stderr="Unable to connect to sway")

    code = main([], run=fake.run, config_path=config_file(tmp_path))

    assert code == 1
    assert "Sway" in capsys.readouterr().err


def test_a_bad_config_file_is_reported_and_exits_with_an_error(tmp_path, capsys):
    path = tmp_path / "tv-nook.conf"
    path.write_text('TV_REMOTE_VENDOR_ID="not hex"\n', encoding="utf-8")
    fake = FakeRunner()

    code = main([], run=fake.run, config_path=path)

    assert code == 1
    assert fake.calls == []
    assert "TV_REMOTE_VENDOR_ID" in capsys.readouterr().err
