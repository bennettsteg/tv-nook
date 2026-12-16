"""Tests for how the Launcher reaches Settings: the Settings button in the top bar.

Seam: the LauncherModel's public interface, with a SettingsModel on a FakeRunner (a
real Browser and a real Sound on the same fake). Key names go in; what comes out is
whether the Settings button is highlighted, whether Settings is open, which Tile is
selected, and the argument lists issued. No GTK is involved.
"""

import pytest

from pipewire_dump import HDMI, PW_DUMP, dump, sink
from tvnook.browser import Browser, default_data_dir
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.launcher_model import LauncherModel
from tvnook.settings_model import SettingsModel
from tvnook.sound import Sound
from tvnook.tile_editor import TileEditor
from tvnook.tiles import TilesStore
from tvnook.wifi import Wifi

WIFI_LIST = [
    "nmcli",
    "--terse",
    "--fields",
    "IN-USE,SSID,SECURITY,SIGNAL",
    "device",
    "wifi",
    "list",
]


def tile(tile_id):
    return {
        "id": tile_id,
        "name": tile_id.title(),
        "url": f"https://www.{tile_id}.example.com/",
        "allow": [],
    }


def make(count=7, columns=3, *, with_settings=True):
    fake = FakeRunner()
    fake.answer(PW_DUMP, stdout=dump(sink(50, HDMI, "HDMI"), default=HDMI))
    fake.answer(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], stdout="Volume: 0.50\n")
    config = Config()
    browser = Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
    settings = SettingsModel(Sound(run=fake.run)) if with_settings else None
    tiles = [tile(f"t{n}") for n in range(count)]
    model = LauncherModel(tiles, browser, columns=columns, settings=settings)
    return model, fake


def press(model, *keys):
    for key in keys:
        model.press(key)


def test_up_from_the_first_row_highlights_the_settings_button():
    model, _ = make()

    press(model, "Up")

    assert model.settings_focused


@pytest.mark.parametrize("column", [0, 1, 2])
def test_any_tile_of_the_first_row_reaches_the_button_with_up(column):
    model, _ = make()
    press(model, *["Right"] * column)

    press(model, "Up")

    assert model.settings_focused


def test_up_from_a_lower_row_still_moves_up_a_row_first():
    model, _ = make()
    press(model, "Down", "Down")  # row 2

    press(model, "Up")
    assert (model.selected, model.settings_focused) == (3, False)
    press(model, "Up")
    assert (model.selected, model.settings_focused) == (0, False)
    press(model, "Up")
    assert model.settings_focused


def test_down_from_the_button_returns_to_the_tile_you_came_from():
    model, _ = make()
    press(model, "Right", "Up")
    assert model.settings_focused

    press(model, "Down")

    assert (model.settings_focused, model.selected) == (False, 1)


def test_left_right_and_up_on_the_button_change_nothing():
    model, _ = make()
    press(model, "Up")

    press(model, "Left", "Right", "Up")

    assert model.settings_focused
    assert not model.settings.is_open


def test_enter_on_the_button_opens_settings_and_launches_nothing():
    model, fake = make()
    press(model, "Up", "Return")

    assert model.settings.is_open
    assert fake.calls == []


def test_keys_go_to_settings_while_it_is_open_not_to_the_grid():
    model, fake = make()
    press(model, "Up", "Return")

    press(model, "Return")  # the menu's Sound entry, not a Tile launch
    press(model, "Down", "Return")  # Mute

    assert model.settings.title == "Sound"
    assert ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"] in fake.calls
    assert not any("--app=" in " ".join(call) for call in fake.calls)
    assert model.selected == 0  # the grid did not move


def test_escape_closes_settings_and_leaves_the_button_highlighted():
    model, _ = make()
    press(model, "Up", "Return")

    press(model, "Escape")

    assert not model.settings.is_open
    assert model.settings_focused


def test_after_closing_settings_down_goes_back_to_the_grid():
    model, _ = make()
    press(model, "Right", "Up", "Return", "Escape")

    press(model, "Down")

    assert (model.settings_focused, model.selected) == (False, 1)


def test_clicking_the_button_opens_settings():
    model, _ = make()

    model.click_settings()

    assert model.settings.is_open


def test_hovering_a_tile_moves_the_highlight_off_the_button():
    model, _ = make()
    press(model, "Up")

    model.hover(4)

    assert (model.settings_focused, model.selected) == (False, 4)


def test_hovering_the_button_highlights_it_without_opening_it():
    model, _ = make()

    model.hover_settings()

    assert model.settings_focused
    assert not model.settings.is_open


def test_clicking_a_tile_while_settings_is_open_does_nothing():
    model, fake = make()
    press(model, "Up", "Return")

    model.click(2)
    model.hover(2)

    assert model.settings.is_open
    assert model.selected == 0
    assert fake.calls == []


def test_with_no_tiles_up_still_reaches_the_button_and_enter_opens_settings():
    model, _ = make(count=0)

    press(model, "Up", "Return")

    assert model.settings.is_open


def test_with_no_tiles_down_from_the_button_does_nothing():
    model, _ = make(count=0)
    press(model, "Up")

    press(model, "Down")

    assert model.settings_focused


def test_a_launcher_built_without_settings_has_no_button():
    model, _ = make(with_settings=False)

    press(model, "Up", "Return")

    assert not model.settings_focused
    assert model.settings is None


def test_typing_is_left_to_the_wifi_password_field_only_while_it_is_open():
    fake = FakeRunner()
    fake.answer(WIFI_LIST, stdout=" :Neighbour:WPA2:55\n")
    config = Config()
    browser = Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
    settings = SettingsModel(wifi=Wifi(run=fake.run))
    model = LauncherModel([tile("t0")], browser, settings=settings)
    assert model.typing is False

    press(model, "Up", "Return", "Down", "Return", "Return")  # Settings > Wi-Fi > Neighbour
    assert settings.typing is True
    assert model.typing is True

    press(model, "Escape")
    assert model.typing is False


def test_with_tile_editing_on_up_from_the_first_row_still_reaches_the_button(tmp_path):
    model, _ = make(count=0)  # no Tiles: only the "+ Add Tile" cell
    model.editor = TileEditor(TilesStore(tmp_path / "tiles.json"))
    model.selected = 0

    press(model, "Up")
    assert model.settings_focused

    press(model, "Return")  # opens Settings, not the Add Tile form
    assert model.settings.is_open
    assert model.dialog is None

    press(model, "Escape", "Down")
    assert (model.settings_focused, model.selected) == (False, 0)
