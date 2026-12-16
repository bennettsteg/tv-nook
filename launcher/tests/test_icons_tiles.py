"""Tests that icons follow the Tiles: add and edit fetch the icon, remove deletes it.

Seam: TilesStore (the real add, edit, remove, first_run) with a real IconStore whose network is
the canned FakeFetch from test_icons.py. What is read back is the icon folder and the exact
requests made. The Policy step is a plain function, as in test_transactions.py.
"""

import pytest

from test_icons import FakeFetch, png  # noqa: I001 - the tests folder is on sys.path
from tvnook.icons import IconStore
from tvnook.launcher_model import load_tiles
from tvnook.tiles import TilesError, TilesStore

SITE = "https://movies.example.com/"


@pytest.fixture
def world(tmp_path):
    fetch = FakeFetch()
    fetch.page(SITE, '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image(SITE + "i.png", png(64))
    icons = IconStore(tmp_path / "icons", fetch=fetch, clock=lambda: 0.0)
    store = TilesStore(tmp_path / "tiles.json", icons=icons)
    return store, icons, fetch, tmp_path


def icon_files(tmp_path):
    folder = tmp_path / "icons"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def test_adding_a_tile_stores_its_icon_under_its_tile_id(world):
    store, icons, _fetch, tmp_path = world

    tile = store.add("Movies", SITE)

    assert icon_files(tmp_path) == ["movies.png"]
    assert icons.path_for(tile).read_bytes() == png(64)


def test_a_tile_whose_site_has_no_icon_is_still_saved(world):
    store, icons, _fetch, tmp_path = world

    tile = store.add("Empty", "https://empty.example.org/")

    assert "empty" in [t["id"] for t in store.load()]
    assert icons.path_for(tile) is None
    assert icon_files(tmp_path) == []


def test_two_tiles_with_the_same_name_get_their_own_icons(world):
    store, _icons, fetch, tmp_path = world
    fetch.page("https://other.example.com/", '<link rel="icon" sizes="32x32" href="/o.png">')
    fetch.image("https://other.example.com/o.png", png(32))

    store.add("Movies", SITE)
    store.add("Movies", "https://other.example.com/")

    assert icon_files(tmp_path) == ["movies-2.png", "movies.png"]


def test_a_tile_rejected_by_validation_fetches_nothing(world):
    store, _icons, fetch, _tmp = world

    with pytest.raises(TilesError):
        store.add("Bad", "file:///etc/passwd")

    assert fetch.calls == []


def test_when_the_policy_step_fails_nothing_is_saved_and_nothing_is_fetched(tmp_path):
    fetch = FakeFetch()
    icons = IconStore(tmp_path / "icons", fetch=fetch, clock=lambda: 0.0)

    def broken_policy():
        raise RuntimeError("helper failed")

    store = TilesStore(tmp_path / "tiles.json", apply_policy=broken_policy, icons=icons)

    with pytest.raises(TilesError):
        store.add("Movies", SITE)

    assert fetch.calls == []
    assert not (tmp_path / "icons").exists()


def test_editing_the_url_fetches_the_icon_of_the_new_site(world):
    store, icons, fetch, _tmp = world
    tile = store.add("Movies", SITE)
    fetch.page("https://films.example.net/", '<link rel="icon" sizes="128x128" href="/f.png">')
    fetch.image("https://films.example.net/f.png", png(128))

    store.edit(tile["id"], url="https://films.example.net/")

    assert icons.path_for(tile).read_bytes() == png(128)


def test_editing_to_a_site_without_an_icon_drops_the_old_sites_icon(world):
    store, icons, _fetch, _tmp = world
    tile = store.add("Movies", SITE)

    store.edit(tile["id"], url="https://empty.example.org/")

    assert icons.path_for(tile) is None


def test_a_rename_keeps_the_icon_and_fetches_nothing(world):
    store, icons, fetch, _tmp = world
    tile = store.add("Movies", SITE)
    fetch.calls.clear()

    store.edit(tile["id"], name="Cinema")

    assert fetch.calls == []
    assert icons.path_for(tile).read_bytes() == png(64)


def test_editing_a_tile_that_has_no_icon_yet_tries_again(world):
    store, icons, fetch, _tmp = world
    tile = store.add("Movies", "https://later.example.com/")  # no icon found at first
    assert icons.path_for(tile) is None
    fetch.page("https://later.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://later.example.com/i.png", png(64))

    store.edit(tile["id"], name="Movies 2")

    assert icons.path_for(tile).read_bytes() == png(64)


def test_removing_a_tile_deletes_its_icon_but_not_the_others(world):
    store, icons, fetch, tmp_path = world
    fetch.page("https://other.example.com/", '<link rel="icon" sizes="32x32" href="/o.png">')
    fetch.image("https://other.example.com/o.png", png(32))
    store.add("Movies", SITE)
    store.add("Other", "https://other.example.com/")

    store.remove("movies")

    assert icon_files(tmp_path) == ["other.png"]
    assert icons.path_for({"id": "movies", "url": SITE}) is None


def test_the_presets_copied_on_first_run_get_their_icons_like_any_other_tile(world):
    store, icons, fetch, tmp_path = world
    for host in ("www.youtube.com", "www.netflix.com"):
        fetch.page(f"https://{host}", '<link rel="icon" sizes="64x64" href="/i.png">')
        fetch.image(f"https://{host}/i.png", png(64))
    tiles = load_tiles(store)
    assert fetch.calls == []  # first run itself fetches nothing
    assert icon_files(tmp_path) == []

    found = icons.fill_missing(tiles)

    assert found == 2  # twitch and prime-video have no canned site: they stay letter squares
    assert icon_files(tmp_path) == ["netflix.png", "youtube.png"]


def test_fill_missing_leaves_tiles_that_already_have_an_icon_alone(world):
    store, icons, fetch, _tmp = world
    tile = store.add("Movies", SITE)
    fetch.calls.clear()

    assert icons.fill_missing([tile]) == 0
    assert fetch.calls == []
