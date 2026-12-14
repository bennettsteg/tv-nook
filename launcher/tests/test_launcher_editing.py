"""Tests for managing Tiles on the Launcher grid.

Seam: LauncherModel with a TileEditor, through the same key names and clicks GTK reports.
Out come the selection, the cells (Tiles plus the "+ Add Tile" cell), the open dialog, the
Tiles file on disk, and the launch commands the Browser issues on a FakeRunner. The Policy
step is the real root helper against a temporary directory. No GTK is involved.
"""

from pathlib import Path

import pytest

from tvnook.browser import Browser, default_data_dir
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.helper import Paths, rebuild_policy
from tvnook.launcher_model import LauncherModel, load_tiles
from tvnook.tile_editor import ChoiceDialog, TileEditor, TileForm
from tvnook.tiles import TilesStore

REAL_BASE = Path(__file__).parent.parent.parent / "data" / "policy" / "policy-base.json"


@pytest.fixture
def paths(tmp_path):
    return Paths(
        tiles=tmp_path / "var" / "tiles.json",
        base_policy=REAL_BASE,
        policy=tmp_path / "managed" / "tv-nook.json",
    )


@pytest.fixture
def fake():
    return FakeRunner()


@pytest.fixture
def make(paths, fake):
    """make(columns=3) -> a model over the four Presets with editing switched on."""

    def build(columns=3):
        store = TilesStore(paths.tiles, apply_policy=lambda: rebuild_policy(paths))
        tiles = load_tiles(store)
        config = Config()
        browser = Browser(config, default_data_dir(config), run=fake.run, sleep=lambda _: None)
        return LauncherModel(tiles, browser, columns=columns, editor=TileEditor(store))

    return build


def press(model, *keys):
    for key in keys:
        model.press(key)


def names(model):
    return [t["name"] for t in model.tiles]


def select_add_cell(model):
    press(model, *["Right"] * len(model.tiles))
    assert model.selected == model.add_index


# --- the "+ Add Tile" cell ---------------------------------------------------------------


def test_the_add_tile_cell_comes_after_the_last_tile(make):
    model = make()
    assert model.add_index == 4
    assert model.cell_count == 5


def test_without_an_editor_there_is_no_add_tile_cell(make):
    model = make()
    model.editor = None
    assert model.add_index is None
    assert model.cell_count == 4


def test_the_selection_can_reach_the_add_cell_and_stops_there(make):
    model = make(columns=3)  # rows: 0 1 2 / 3 add
    select_add_cell(model)
    press(model, "Right")
    assert model.selected == 4
    press(model, "Up")
    assert model.selected == 1
    press(model, "Down", "Down")
    assert model.selected == 4


def test_with_no_tiles_the_add_cell_is_selected(make):
    model = make()
    empty = LauncherModel([], model.browser, editor=model.editor)
    assert empty.selected == 0
    assert empty.add_index == 0


def test_enter_on_the_add_cell_opens_the_add_dialog_and_launches_nothing(make, fake):
    model = make()
    select_add_cell(model)
    press(model, "Return")
    assert isinstance(model.dialog, TileForm)
    assert model.dialog.title == "Add Tile"
    assert fake.calls == []


def test_clicking_the_add_cell_opens_the_add_dialog(make, fake):
    model = make()
    model.click(model.add_index)
    assert isinstance(model.dialog, TileForm)
    assert model.selected == model.add_index
    assert fake.calls == []


def test_saving_adds_the_tile_selects_it_and_bumps_the_revision(make):
    model = make()
    select_add_cell(model)
    press(model, "Return")
    revision = model.revision
    assert model.submit_form("Jellyfin", "http://192.168.1.20:8096", "") is True
    assert model.dialog is None
    assert names(model)[-1] == "Jellyfin"
    assert model.tiles[model.selected]["name"] == "Jellyfin"
    assert model.add_index == 5
    assert model.revision > revision


def test_a_rejected_save_keeps_the_dialog_and_the_grid(make):
    model = make()
    select_add_cell(model)
    press(model, "Return")
    revision = model.revision
    assert model.submit_form("Bad", "file:///x", "") is False
    assert "file:" in model.dialog.error
    assert len(model.tiles) == 4
    assert model.revision == revision


# --- Menu key, F2 and right-click -------------------------------------------------------


@pytest.mark.parametrize("key", ["Menu", "F2"])
def test_menu_and_f2_open_the_edit_remove_menu_for_the_selected_tile(make, key):
    model = make()
    press(model, "Right", key)
    assert isinstance(model.dialog, ChoiceDialog)
    assert model.dialog.title == "Netflix"
    assert model.dialog.options == ["Edit", "Remove"]


def test_menu_on_the_add_cell_does_nothing(make):
    model = make()
    select_add_cell(model)
    press(model, "Menu")
    assert model.dialog is None


def test_right_click_selects_the_tile_and_opens_its_menu_without_launching(make, fake):
    model = make()
    model.context(2)
    assert model.selected == 2
    assert model.dialog.title == "Twitch"
    assert fake.calls == []


def test_right_click_on_the_add_cell_or_nowhere_does_nothing(make):
    model = make()
    model.context(model.add_index)
    model.context(99)
    assert model.dialog is None


def test_menu_without_an_editor_does_nothing(make):
    model = make()
    model.editor = None
    press(model, "Menu", "F2")
    model.context(0)
    assert model.dialog is None


# --- editing ------------------------------------------------------------------------------


def test_editing_through_the_menu_renames_and_keeps_the_tile_selected(make):
    model = make()
    press(model, "Right", "F2", "Return")  # Netflix -> Edit
    form = model.dialog
    assert (form.title, form.name) == ("Edit Tile", "Netflix")
    assert model.submit_form("Movies", form.url, form.allow) is True
    assert model.tiles[1]["name"] == "Movies"
    assert model.tiles[1]["id"] == "netflix"
    assert model.selected == 1


# --- removing -----------------------------------------------------------------------------


def test_removing_the_last_tile_moves_the_selection_to_what_is_left(make):
    model = make()
    press(model, "Right", "Right", "Right", "F2", "Down", "Return", "Return")
    assert names(model) == ["YouTube", "Netflix", "Twitch"]
    assert model.dialog is None
    assert model.selected == 2


def test_removing_a_middle_tile_keeps_the_selection_index(make):
    model = make()
    press(model, "Right", "F2", "Down", "Return", "Return")
    assert names(model) == ["YouTube", "Twitch", "Prime Video"]
    assert model.selected == 1


def test_cancelling_the_removal_changes_nothing(make):
    model = make()
    press(model, "F2", "Down", "Return", "Escape")
    assert model.dialog is None
    assert len(model.tiles) == 4


# --- Escape and focus while a dialog is open -------------------------------------------------


def test_escape_closes_the_menu_and_then_does_nothing_on_the_grid(make, fake):
    model = make()
    press(model, "F2", "Escape")
    assert model.dialog is None
    press(model, "Escape")
    assert fake.calls == []


def test_escape_closes_the_form(make):
    model = make()
    model.click(model.add_index)
    press(model, "Escape")
    assert model.dialog is None


def test_the_grid_is_inert_while_a_dialog_is_open(make, fake):
    model = make()
    press(model, "F2")
    press(model, "Right")  # moves inside the menu, not on the grid
    model.click(2)
    model.hover(3)
    model.context(3)
    assert model.selected == 0
    assert model.dialog.title == "YouTube"
    assert fake.calls == []


def test_typing_is_left_to_the_form_only_while_the_form_is_open(make):
    model = make()
    assert model.typing is False
    press(model, "F2")
    assert model.typing is False
    press(model, "Return")  # Edit
    assert model.typing is True
    press(model, "Escape")
    assert model.typing is False


def test_the_hint_mentions_the_menu_keys_only_when_editing_is_possible(make):
    model = make()
    assert "F2" in model.hint
    model.editor = None
    assert "F2" not in model.hint
