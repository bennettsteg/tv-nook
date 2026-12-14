"""Tests for adding, editing and removing Tiles from the Launcher.

Seam: TileEditor, the dialogs' logic without GTK. Key names and the form's field texts go
in (what the GTK dialog would send); out come the open dialog (title, options, error),
the Change the Launcher must show, and the real Tiles file and generated Policy on disk.
The Policy step is the real root helper against a temporary directory; the only fake is a
Policy step that fails.
"""

import json
from pathlib import Path

import pytest

from tvnook.helper import Paths, PolicyError, rebuild_policy
from tvnook.tile_editor import TileEditor, TileForm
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
def data_dir(tmp_path):
    return tmp_path / "brave-data"


@pytest.fixture
def store(paths, data_dir):
    store = TilesStore(
        paths.tiles, apply_policy=lambda: rebuild_policy(paths), browser_data_dir=data_dir
    )
    store.first_run()
    return store


@pytest.fixture
def editor(store):
    return TileEditor(store)


def failing_editor(paths, data_dir):
    def fail():
        raise PolicyError("sudo: a password is required")

    store = TilesStore(paths.tiles, apply_policy=fail, browser_data_dir=data_dir)
    store.first_run()
    return TileEditor(store)


def names(store):
    return [t["name"] for t in store.load()]


def tile_named(store, name):
    return next(t for t in store.load() if t["name"] == name)


def allowlist(paths):
    return json.loads(paths.policy.read_text(encoding="utf-8"))["URLAllowlist"]


# --- Add Tile ---------------------------------------------------------------------


def test_the_add_dialog_starts_empty_and_names_its_three_fields(editor):
    editor.open_add()
    form = editor.dialog
    assert isinstance(form, TileForm)
    assert form.title == "Add Tile"
    assert (form.name, form.url, form.allow) == ("", "", "")
    assert form.labels == ("Name", "URL", "Extra allowed domains")


def test_saving_the_add_dialog_adds_the_tile_and_applies_the_policy(editor, store, paths):
    editor.open_add()
    change = editor.submit("Jellyfin", "http://192.168.1.20:8096", "")
    assert editor.dialog is None
    assert (change.kind, change.tile_id) == ("added", "jellyfin")
    assert names(store)[-1] == "Jellyfin"
    assert "192.168.1.20:8096" in allowlist(paths)


def test_extra_allowed_domains_are_split_on_commas_and_spaces(editor, store):
    editor.open_add()
    editor.submit(
        "Paper", "https://www.example.com", "login.example.org, cdn.example.net  sso.example.io"
    )
    assert tile_named(store, "Paper")["allow"] == [
        "login.example.org",
        "cdn.example.net",
        "sso.example.io",
    ]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("ftp://example.com", "http:// or https://"),
        ("example.com", "http:// or https://"),
        ("file:///etc/passwd", "file: URLs are not allowed"),
        ("https://user:pw@example.com", "user name or password"),
        ("https://", "no host name"),
        ("https://co.uk", "not a website address"),
        ("https://exa mple.com", "spaces"),
        ("", "empty"),
    ],
)
def test_a_rejected_url_keeps_the_dialog_open_with_a_clear_message(editor, store, url, message):
    before = names(store)
    editor.open_add()
    assert editor.submit("Bad", url, "") is None
    assert editor.dialog is not None
    assert "URL" in editor.dialog.error
    assert message in editor.dialog.error
    assert names(store) == before


def test_an_empty_name_is_rejected_with_a_message(editor, store):
    before = names(store)
    editor.open_add()
    assert editor.submit("   ", "https://example.com", "") is None
    assert "name is empty" in editor.dialog.error
    assert names(store) == before


def test_a_bad_extra_domain_is_rejected_with_a_message(editor):
    editor.open_add()
    assert editor.submit("X", "https://example.com", "file:///x") is None
    assert "Extra allowed domains" in editor.dialog.error


def test_ip_with_port_and_local_names_are_accepted(editor, store):
    for name, url in [
        ("A", "http://192.168.0.5:8080/"),
        ("B", "http://nas.lan"),
        ("C", "http://tv.local:3000"),
    ]:
        editor.open_add()
        assert editor.submit(name, url, "") is not None
    assert names(store)[-3:] == ["A", "B", "C"]


def test_a_second_attempt_after_an_error_can_succeed(editor):
    editor.open_add()
    editor.submit("Fix", "nope", "")
    assert editor.dialog.error
    change = editor.submit("Fix", "https://example.com", "")
    assert change.kind == "added"
    assert editor.dialog is None


def test_two_tiles_with_the_same_name_both_exist_with_their_own_ids(editor, store):
    for _ in range(2):
        editor.open_add()
        editor.submit("Same", "https://example.com", "")
    ids = [t["id"] for t in store.load() if t["name"] == "Same"]
    assert ids == ["same", "same-2"]


def test_escape_closes_the_add_dialog_without_saving(editor, store):
    before = names(store)
    editor.open_add()
    editor.press("Escape")
    assert editor.dialog is None
    assert names(store) == before


# --- failed Policy step -----------------------------------------------------------------


def test_a_failed_policy_step_shows_an_error_and_leaves_the_tiles_unchanged(paths, data_dir):
    editor = failing_editor(paths, data_dir)
    before = paths.tiles.read_bytes()
    editor.open_add()
    assert editor.submit("New", "https://example.com", "") is None
    assert editor.dialog is not None
    assert "Policy could not be applied" in editor.dialog.error
    assert "password is required" in editor.dialog.error
    assert paths.tiles.read_bytes() == before


def test_an_unwritable_tiles_file_shows_an_error_instead_of_crashing(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder")
    editor = TileEditor(TilesStore(blocker / "tiles.json"))  # the parent "folder" is a file
    editor.open_add()
    assert editor.submit("X", "https://example.com", "") is None
    assert "could not be saved" in editor.dialog.error


# --- the Edit / Remove menu ---------------------------------------------------------------


def test_the_menu_offers_edit_and_remove_for_a_tile(editor, store):
    editor.open_menu(tile_named(store, "Netflix"))
    menu = editor.dialog
    assert menu.title == "Netflix"
    assert menu.options == ["Edit", "Remove"]
    assert menu.selected == 0


def test_menu_arrows_move_and_stop_at_the_ends(editor, store):
    editor.open_menu(tile_named(store, "Netflix"))
    editor.press("Up")
    assert editor.dialog.selected == 0
    editor.press("Down")
    editor.press("Down")
    assert editor.dialog.selected == 1
    editor.press("Up")
    assert editor.dialog.selected == 0


def test_escape_closes_the_menu(editor, store):
    editor.open_menu(tile_named(store, "Netflix"))
    editor.press("Escape")
    assert editor.dialog is None


def test_other_keys_in_the_menu_do_nothing(editor, store):
    editor.open_menu(tile_named(store, "Netflix"))
    editor.press("x")
    editor.press("Tab")
    assert editor.dialog.options == ["Edit", "Remove"]


# --- Edit -----------------------------------------------------------------------------------


def test_edit_opens_the_dialog_filled_with_the_tiles_values(editor, store):
    tile = tile_named(store, "Netflix")
    editor.open_menu(tile)
    editor.press("Return")
    form = editor.dialog
    assert isinstance(form, TileForm)
    assert form.title == "Edit Tile"
    assert form.name == "Netflix"
    assert form.url == tile["url"]
    assert form.allow == ", ".join(tile["allow"])


def test_renaming_keeps_the_tile_id_and_the_logins(editor, store, data_dir):
    profile = data_dir / "netflix"
    profile.mkdir(parents=True)
    (profile / "Cookies").write_text("login")
    editor.open_menu(tile_named(store, "Netflix"))
    editor.press("Return")
    form = editor.dialog
    change = editor.submit("Movies", form.url, form.allow)
    assert (change.kind, change.tile_id) == ("edited", "netflix")
    assert tile_named(store, "Movies")["id"] == "netflix"
    assert (profile / "Cookies").read_text() == "login"


def test_edit_with_an_invalid_url_shows_the_message_and_keeps_the_old_tile(editor, store):
    old = tile_named(store, "Netflix")
    editor.open_menu(old)
    editor.press("Return")
    assert editor.submit("Netflix", "file:///x", "") is None
    assert "file:" in editor.dialog.error
    assert tile_named(store, "Netflix") == old


def test_a_failed_policy_step_on_edit_leaves_the_tile_as_it_was(paths, data_dir):
    editor = failing_editor(paths, data_dir)
    before = paths.tiles.read_bytes()
    editor.open_menu(editor.store.load()[0])
    editor.press("Return")
    assert editor.submit("Renamed", editor.dialog.url, editor.dialog.allow) is None
    assert "Policy could not be applied" in editor.dialog.error
    assert paths.tiles.read_bytes() == before


# --- Remove ---------------------------------------------------------------------------------


def open_remove(editor, store, name="Netflix"):
    editor.open_menu(tile_named(store, name))
    editor.press("Down")
    editor.press("Return")


def test_remove_asks_about_the_logins_and_defaults_to_keeping_them(editor, store):
    open_remove(editor, store)
    confirm = editor.dialog
    assert "Netflix" in confirm.title
    assert confirm.options == ["Remove, keep logins", "Remove and delete logins", "Cancel"]
    assert confirm.selected == 0


def test_pressing_enter_straight_away_removes_the_tile_and_keeps_its_logins(
    editor, store, data_dir
):
    profile = data_dir / "netflix"
    profile.mkdir(parents=True)
    open_remove(editor, store)
    change = editor.press("Return")
    assert (change.kind, change.tile_id) == ("removed", "netflix")
    assert "Netflix" not in names(store)
    assert profile.is_dir()
    assert editor.dialog is None


def test_choosing_delete_removes_the_tile_and_its_logins(editor, store, data_dir):
    profile = data_dir / "netflix"
    profile.mkdir(parents=True)
    (profile / "Cookies").write_text("login")
    open_remove(editor, store)
    editor.press("Down")
    editor.press("Return")
    assert "Netflix" not in names(store)
    assert not profile.exists()


def test_cancel_and_escape_leave_everything_as_it_was(editor, store):
    before = names(store)
    open_remove(editor, store)
    editor.press("Escape")
    assert editor.dialog is None
    open_remove(editor, store)
    editor.press("Down")
    editor.press("Down")
    assert editor.press("Return") is None
    assert editor.dialog is None
    assert names(store) == before


def test_a_failed_policy_step_on_remove_shows_an_error_and_keeps_tile_and_logins(paths, data_dir):
    editor = failing_editor(paths, data_dir)
    profile = data_dir / "youtube"
    profile.mkdir(parents=True)
    before = paths.tiles.read_bytes()
    editor.open_menu(editor.store.load()[0])
    editor.press("Down")
    editor.press("Return")
    editor.press("Down")  # delete logins too
    assert editor.press("Return") is None
    assert "Policy could not be applied" in editor.dialog.error
    assert paths.tiles.read_bytes() == before
    assert profile.is_dir()
