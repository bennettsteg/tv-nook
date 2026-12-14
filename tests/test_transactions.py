"""Tests for Tile transactions: add, edit and remove save only if the Policy was applied.

The seam: TilesStore.add/edit/remove with the real root helper as the Policy step,
against a temporary directory. The one fake is a Policy step that fails, to prove the
previous Tiles file is restored and the Tile is not saved.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tvnook.apply import sudo_policy_step
from tvnook.helper import Paths, PolicyError, rebuild_policy
from tvnook.paths import HELPER_FILE
from tvnook.tiles import TilesError, TilesStore

REAL_BASE = Path(__file__).parent.parent / "share" / "policy" / "policy-base.json"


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
    """A store whose Policy step is the real helper, and whose Tiles start as the Presets."""
    store = TilesStore(
        paths.tiles,
        apply_policy=lambda: rebuild_policy(paths),
        browser_data_dir=data_dir,
    )
    store.first_run()
    return store


@pytest.fixture
def failing(paths, data_dir):
    """The same Tiles file, but the Policy step always fails (the only fake)."""

    def fail():
        raise PolicyError("sudo: a password is required")

    return TilesStore(paths.tiles, apply_policy=fail, browser_data_dir=data_dir)


def policy_allowlist(paths):
    return json.loads(paths.policy.read_text(encoding="utf-8"))["URLAllowlist"]


def make_profile(data_dir, tile_id):
    profile = data_dir / tile_id
    profile.mkdir(parents=True)
    (profile / "Cookies").write_text("logins", encoding="utf-8")
    return profile


# --- add / edit / remove apply the Policy ------------------------------------


def test_add_saves_the_tile_and_applies_its_policy(store, paths):
    store.add("BBC", "https://www.bbc.co.uk")

    assert "bbc" in [t["id"] for t in store.load()]
    assert "bbc.co.uk" in policy_allowlist(paths)


def test_edit_applies_the_new_url_to_the_policy(store, paths):
    store.edit("netflix", url="https://www.netflix.co.uk")

    allowlist = policy_allowlist(paths)
    assert "netflix.co.uk" in allowlist
    assert "netflix.com" not in allowlist


def test_remove_drops_the_tile_from_the_policy(store, paths):
    store.remove("twitch")

    assert "twitch.tv" not in policy_allowlist(paths)
    assert "twitch" not in [t["id"] for t in store.load()]


# --- a failing Policy step saves nothing -------------------------------------


def test_failed_add_leaves_the_previous_tiles_file_unchanged(store, failing, paths):
    before = paths.tiles.read_bytes()

    with pytest.raises(TilesError, match="not saved"):
        failing.add("BBC", "https://www.bbc.co.uk")

    assert paths.tiles.read_bytes() == before


def test_failed_add_with_no_tiles_file_yet_leaves_no_tiles_file(paths, failing):
    assert not paths.tiles.exists()

    with pytest.raises(TilesError):
        failing.add("BBC", "https://www.bbc.co.uk")

    assert not paths.tiles.exists()
    assert [t["id"] for t in failing.load()][0] == "youtube"  # still the Presets


def test_failed_edit_leaves_the_previous_tiles_file_unchanged(store, failing, paths):
    before = paths.tiles.read_bytes()

    with pytest.raises(TilesError):
        failing.edit("netflix", name="Netflix UK", url="https://www.netflix.co.uk")

    assert paths.tiles.read_bytes() == before


def test_failed_remove_leaves_the_tile_and_its_profile(store, failing, paths, data_dir):
    profile = make_profile(data_dir, "twitch")
    before = paths.tiles.read_bytes()

    with pytest.raises(TilesError):
        failing.remove("twitch", delete_profile=True)

    assert paths.tiles.read_bytes() == before
    assert (profile / "Cookies").exists()


def test_a_tile_the_policy_rejects_is_not_saved(store, paths):
    # A Tiles file that the helper itself finds invalid makes the Policy step fail.
    paths.tiles.write_text("{ not json", encoding="utf-8")

    with pytest.raises(TilesError):
        store.add("BBC", "https://www.bbc.co.uk")

    assert paths.tiles.read_text(encoding="utf-8") == "{ not json"


# --- ids and Profiles ----------------------------------------------------------


def test_rename_keeps_the_tile_id_and_its_profile(store, data_dir):
    profile = make_profile(data_dir, "netflix")

    store.edit("netflix", name="Movies")

    tiles = {t["id"]: t["name"] for t in store.load()}
    assert tiles["netflix"] == "Movies"
    assert (profile / "Cookies").exists()


def test_remove_keeps_the_profile_by_default(store, data_dir):
    profile = make_profile(data_dir, "twitch")

    store.remove("twitch")

    assert (profile / "Cookies").exists()


def test_remove_can_delete_the_profile(store, data_dir):
    profile = make_profile(data_dir, "twitch")
    other = make_profile(data_dir, "netflix")

    store.remove("twitch", delete_profile=True)

    assert not profile.exists()
    assert (other / "Cookies").exists()


def test_deleting_a_profile_that_was_never_created_is_fine(store):
    store.remove("twitch", delete_profile=True)

    assert "twitch" not in [t["id"] for t in store.load()]


def test_delete_profile_without_a_data_directory_is_refused_before_anything_changes(paths):
    store = TilesStore(paths.tiles, apply_policy=lambda: None)
    store.first_run()
    before = paths.tiles.read_bytes()

    with pytest.raises(TilesError, match="Profile"):
        store.remove("twitch", delete_profile=True)

    assert paths.tiles.read_bytes() == before


# --- how the Launcher runs the helper ------------------------------------------


def test_the_policy_step_runs_exactly_the_helper_through_sudo_with_no_shell():
    calls = []

    def run(args):
        calls.append(args)
        return SimpleNamespace(returncode=0, stderr="")

    sudo_policy_step(run)()

    assert calls == [["sudo", "-n", HELPER_FILE]]


def test_the_policy_step_fails_when_the_helper_fails():
    def run(args):
        return SimpleNamespace(returncode=1, stderr="tv-nook-policy-helper: bad Tiles file")

    with pytest.raises(PolicyError, match="bad Tiles file"):
        sudo_policy_step(run)()
