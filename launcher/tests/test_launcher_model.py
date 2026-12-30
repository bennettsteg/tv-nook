import pytest

from tvnook.browser import Browser, default_data_dir
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.launcher_model import (
    HINT,
    LauncherModel,
    columns_for_width,
    load_tiles,
    tile_look,
)
from tvnook.tiles import TilesError, TilesStore

PS = ["ps", "-eo", "pid=,args="]


def tile(tile_id, name=None, url=None):
    return {
        "id": tile_id,
        "name": name or tile_id.title(),
        "url": url or f"https://www.{tile_id}.example.com/",
        "allow": [],
    }


def make(count=7, columns=3):
    fake = FakeRunner()
    config = Config()
    browser = Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
    tiles = [tile(f"t{n}") for n in range(count)]
    return LauncherModel(tiles, browser, columns=columns), fake


def launch_command(tile_id, url):
    return [
        "brave-browser",
        "--ozone-platform=wayland",
        f"--user-data-dir={default_data_dir(Config())}",
        f"--profile-directory={tile_id}",
        "--kiosk",
        f"--app={url}",
    ]


def press(model, *keys):
    for key in keys:
        model.press(key)


def test_the_first_tile_is_selected_at_start():
    model, _ = make()
    assert model.selected == 0


def test_left_and_right_move_one_tile_and_stop_at_the_ends():
    model, _ = make(count=3)
    press(model, "Left")
    assert model.selected == 0
    press(model, "Right", "Right")
    assert model.selected == 2
    press(model, "Right")
    assert model.selected == 2
    press(model, "Left")
    assert model.selected == 1


def test_down_and_up_move_one_row():
    model, _ = make(count=7, columns=3)
    press(model, "Right", "Down")
    assert model.selected == 4
    press(model, "Up")
    assert model.selected == 1
    press(model, "Up")
    assert model.selected == 1


def test_down_into_a_shorter_last_row_lands_on_its_last_tile():
    model, _ = make(count=7, columns=3)
    press(model, "Right", "Right", "Down", "Down")
    assert model.selected == 6
    press(model, "Down")
    assert model.selected == 6


def test_with_no_tiles_nothing_is_selected_and_keys_are_harmless():
    model, fake = make(count=0)
    assert model.selected is None
    press(model, "Right", "Down", "Return")
    assert model.selected is None
    assert fake.calls == []


def test_enter_opens_the_selected_tiles_app_through_the_browser():
    model, fake = make(count=3)
    press(model, "Right", "Return")
    assert fake.calls == [PS, launch_command("t1", "https://www.t1.example.com/")]


def test_keypad_enter_opens_the_app_too():
    model, fake = make(count=3)
    press(model, "KP_Enter")
    assert fake.calls[-1] == launch_command("t0", "https://www.t0.example.com/")


def test_clicking_a_tile_selects_and_opens_it():
    model, fake = make(count=5)
    model.click(3)
    assert model.selected == 3
    assert fake.calls[-1] == launch_command("t3", "https://www.t3.example.com/")


def test_clicking_nowhere_valid_does_nothing():
    model, fake = make(count=3)
    model.click(9)
    assert model.selected == 0
    assert fake.calls == []


def test_a_failed_launch_shows_a_message_that_the_next_key_clears():
    fake = FakeRunner()
    fake.answer(PS, returncode=1)
    config = Config()
    browser = Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
    model = LauncherModel([tile("a")], browser)
    press(model, "Return")
    assert "process list" in model.message
    press(model, "Right")
    assert model.message == ""


def test_hovering_a_tile_selects_it_without_opening_it():
    model, fake = make(count=5)
    model.hover(4)
    assert model.selected == 4
    model.hover(40)
    assert model.selected == 4
    assert fake.calls == []


def test_a_tile_without_an_icon_is_a_coloured_square_with_its_first_letter():
    assert tile_look(tile("netflix", name="Netflix")).letter == "N"
    assert tile_look(tile("x", name="  prime video")).letter == "P"
    assert tile_look(tile("x", name="123 TV")).letter == "1"
    assert tile_look(tile("x", name="!!!")).letter == "?"


def test_a_tiles_colour_is_stable_and_a_hex_colour():
    look = tile_look(tile("netflix"))
    assert look.color == tile_look(tile("netflix", name="Renamed")).color
    assert len(look.color) == 7 and look.color.startswith("#")
    int(look.color[1:], 16)


def test_different_tiles_do_not_all_get_the_same_colour():
    colours = {tile_look(tile(f"tile-{n}")).color for n in range(20)}
    assert len(colours) > 3


def test_columns_fit_the_screen_width_with_sane_limits():
    assert columns_for_width(1920) == 6
    assert columns_for_width(3840) == 8
    assert columns_for_width(500) == 2


def test_the_hint_bar_names_only_the_keys_that_work():
    assert "Enter" in HINT
    assert "arrow" in HINT.lower()
    assert "Esc" not in HINT


def test_first_run_shows_the_presets_and_keeps_them_in_the_users_file(tmp_path):
    path = tmp_path / "tv-nook" / "tiles.json"
    names = [t["name"] for t in load_tiles(TilesStore(path))]
    assert names == ["YouTube", "Netflix", "Twitch", "Prime Video"]
    assert path.exists()


def test_the_users_own_tiles_win_over_the_presets_on_later_runs(tmp_path):
    store = TilesStore(tmp_path / "tiles.json")
    store.first_run()
    for tile_id in [t["id"] for t in store.load()]:
        store.remove(tile_id)
    store.add("My Server", "http://192.168.1.5:8096")
    assert [t["name"] for t in load_tiles(store)] == ["My Server"]


def test_an_unreadable_tiles_file_is_reported_and_left_untouched(tmp_path):
    path = tmp_path / "tiles.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(TilesError):
        load_tiles(TilesStore(path))
    assert path.read_text(encoding="utf-8") == "not json"


@pytest.mark.parametrize("key", ["Escape", "Home", "BackSpace", "F2", "Menu", "a", "Tab"])
def test_other_keys_change_nothing_and_launch_nothing(key):
    model, fake = make(count=5)
    press(model, "Right", "Right")
    model.press(key)
    assert model.selected == 2
    assert fake.calls == []
    assert model.message == ""
