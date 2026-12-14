"""Tests for Tile icons: which icon is picked, what is stored, and what the limits are.

Seam: IconStore's public interface (refresh, path_for, remove). A canned FakeFetch stands
in for the network: it holds the pages and images of an imaginary website, and records
every request so tests can assert on what was (and was not) fetched. Nothing here
touches the network. The real fetch function is tested in test_icons_http.py.
"""

import struct
import zlib
from pathlib import Path

import pytest

from tvnook.icons import Fetched, FetchError, IconStore, image_kind
from tvnook.presets import PRESETS


def png(width=16, height=None):
    """The bytes of a real, valid PNG image of the given size (all one colour)."""
    height = height or width

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = (b"\x00" + b"\x10\x80\xf0" * width) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def ico(size=16):
    """The bytes of a minimal ICO file holding one PNG image."""
    image = png(size)
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), 22)
    return struct.pack("<HHH", 0, 1, 1) + entry + image


class FakeFetch:
    """The website: `site` maps a URL to a Fetched, or to a FetchError to raise."""

    def __init__(self):
        self.site = {}
        self.calls = []

    def page(self, url, html, final_url=None):
        self.site[url] = Fetched(final_url or url, "text/html; charset=utf-8", html.encode())

    def image(self, url, body, content_type="image/png"):
        self.site[url] = Fetched(url, content_type, body)

    def __call__(self, url, *, host, timeout, max_bytes):
        self.calls.append({"url": url, "host": host, "timeout": timeout, "max_bytes": max_bytes})
        result = self.site.get(url, FetchError("404 Not Found"))
        if isinstance(result, Exception):
            raise result
        return result

    @property
    def urls(self):
        return [call["url"] for call in self.calls]


def tile(tile_id="movies", name="Movies", url="https://movies.example.com/"):
    return {"id": tile_id, "name": name, "url": url, "allow": []}


@pytest.fixture
def dirs(tmp_path):
    return tmp_path / "icons", tmp_path / "bundled"


def make(dirs, fetch):
    icons_dir, bundled_dir = dirs
    return IconStore(icons_dir, bundled_dir, fetch=fetch, clock=lambda: 0.0)


# --- picking the icon ------------------------------------------------------------


def test_the_largest_apple_touch_or_icon_image_is_picked(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        """<html><head>
        <link rel="icon" sizes="32x32" href="/small.png">
        <link rel="apple-touch-icon" sizes="180x180" href="/medium.png">
        <link rel="icon" sizes="512x512" href="/large.png">
        </head></html>""",
    )
    fetch.image("https://movies.example.com/small.png", png(32))
    fetch.image("https://movies.example.com/medium.png", png(180))
    fetch.image("https://movies.example.com/large.png", png(512))
    store = make(dirs, fetch)

    stored = store.refresh(tile())

    assert stored.read_bytes() == png(512)
    assert store.path_for(tile()) == stored


def test_an_apple_touch_icon_without_sizes_counts_as_180_and_beats_a_small_icon(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        '<link rel="icon" sizes="64x64" href="a.png">'
        '<link rel="apple-touch-icon-precomposed" href="b.png">',
    )
    fetch.image("https://movies.example.com/a.png", png(64))
    fetch.image("https://movies.example.com/b.png", png(180))

    stored = make(dirs, fetch).refresh(tile())

    assert stored.read_bytes() == png(180)


def test_relative_hrefs_resolve_against_the_page(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/watch/",
        '<link rel="icon" sizes="96x96" href="img/i.png">',
    )
    fetch.image("https://movies.example.com/watch/img/i.png", png(96))

    stored = make(dirs, fetch).refresh(tile(url="https://movies.example.com/watch/"))

    assert stored.read_bytes() == png(96)


def test_the_page_a_redirect_ended_on_is_the_base_for_relative_hrefs(dirs):
    fetch = FakeFetch()
    fetch.page(
        "http://movies.example.com/",
        '<link rel="icon" sizes="96x96" href="/i.png">',
        final_url="https://movies.example.com/home/",
    )
    fetch.image("https://movies.example.com/i.png", png(96))

    stored = make(dirs, fetch).refresh(tile(url="http://movies.example.com/"))

    assert stored.read_bytes() == png(96)


# --- same host only --------------------------------------------------------------


def test_an_icon_on_another_host_is_never_fetched(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        '<link rel="icon" sizes="512x512" href="https://cdn.tracker.example/big.png">'
        '<link rel="icon" sizes="32x32" href="/small.png">',
    )
    fetch.image("https://cdn.tracker.example/big.png", png(512))
    fetch.image("https://movies.example.com/small.png", png(32))

    stored = make(dirs, fetch).refresh(tile())

    assert stored.read_bytes() == png(32)
    assert "https://cdn.tracker.example/big.png" not in fetch.urls


def test_every_request_is_tied_to_the_tiles_own_host(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", png(32))

    make(dirs, fetch).refresh(tile())

    assert {call["host"] for call in fetch.calls} == {"movies.example.com"}


def test_a_local_service_icon_on_another_port_is_not_fetched(dirs):
    fetch = FakeFetch()
    fetch.page("http://192.168.1.20:8096/", '<link rel="icon" href="/i.png">')
    fetch.image("http://192.168.1.20:8096/i.png", png(32))
    fetch.page(
        "http://192.168.1.20:8097/",
        '<link rel="icon" sizes="64x64" href="http://192.168.1.20:9999/other.png">',
    )
    fetch.image("http://192.168.1.20:9999/other.png", png(64))
    store = make(dirs, fetch)

    assert store.refresh(tile(url="http://192.168.1.20:8096/")).read_bytes() == png(32)
    assert store.refresh(tile("other", "Other", "http://192.168.1.20:8097/")) is None
    assert "http://192.168.1.20:9999/other.png" not in fetch.urls


# --- falling back ----------------------------------------------------------------


def test_with_no_icon_in_the_page_favicon_ico_is_used(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/app/", "<html><head></head></html>")
    fetch.image("https://movies.example.com/favicon.ico", ico(16), "image/x-icon")

    stored = make(dirs, fetch).refresh(tile(url="https://movies.example.com/app/"))

    assert stored.suffix == ".ico"
    assert stored.read_bytes() == ico(16)


def test_when_the_page_cannot_be_fetched_favicon_ico_is_still_tried(dirs):
    fetch = FakeFetch()
    fetch.site["https://movies.example.com/"] = FetchError("timed out")
    fetch.image("https://movies.example.com/favicon.ico", ico(32), "image/x-icon")

    assert make(dirs, fetch).refresh(tile()).read_bytes() == ico(32)


def test_when_every_declared_icon_fails_favicon_ico_is_used(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/gone.png">')
    fetch.image("https://movies.example.com/favicon.ico", ico(16), "image/x-icon")

    assert make(dirs, fetch).refresh(tile()).read_bytes() == ico(16)


def test_with_nothing_at_all_no_icon_is_stored_and_the_letter_square_is_the_look(dirs):
    fetch = FakeFetch()  # every URL is a 404
    store = make(dirs, fetch)

    assert store.refresh(tile()) is None
    assert store.path_for(tile()) is None


def test_a_file_that_is_not_an_image_is_not_stored(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", b"<html>login required</html>")
    store = make(dirs, fetch)

    assert store.refresh(tile()) is None
    assert store.path_for(tile()) is None


def test_the_next_best_icon_is_tried_when_the_best_is_not_an_image(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        '<link rel="icon" sizes="512x512" href="/big.png">'
        '<link rel="icon" sizes="64x64" href="/ok.png">',
    )
    fetch.image("https://movies.example.com/big.png", b"not an image")
    fetch.image("https://movies.example.com/ok.png", png(64))

    assert make(dirs, fetch).refresh(tile()).read_bytes() == png(64)


def test_svg_icons_are_skipped_because_the_launcher_may_not_draw_them(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        '<link rel="icon" sizes="any" type="image/svg+xml" href="/i.svg">'
        '<link rel="icon" sizes="48x48" href="/i.png">',
    )
    fetch.image("https://movies.example.com/i.svg", b"<svg/>", "image/svg+xml")
    fetch.image("https://movies.example.com/i.png", png(48))

    assert make(dirs, fetch).refresh(tile()).read_bytes() == png(48)
    assert "https://movies.example.com/i.svg" not in fetch.urls


def test_only_png_and_ico_of_a_sane_size_are_accepted(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="9x9" href="/huge.png">')
    # A tiny file that claims to be 100000 x 100000 pixels (a decompression bomb).
    bomb = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 10**5, 10**5)
    fetch.image("https://movies.example.com/huge.png", bomb + b"\x08\x02\x00\x00\x00" + bytes(8))
    fetch.image("https://movies.example.com/favicon.ico", b"GIF89a....", "image/gif")

    assert make(dirs, fetch).refresh(tile()) is None


def test_a_page_that_is_not_html_is_not_searched_for_icons(dirs):
    fetch = FakeFetch()
    fetch.site["https://movies.example.com/"] = Fetched(
        "https://movies.example.com/", "application/json", b'<link rel="icon" href="/i.png">'
    )
    fetch.image("https://movies.example.com/i.png", png(64))

    assert make(dirs, fetch).refresh(tile()) is None
    assert "https://movies.example.com/i.png" not in fetch.urls


# --- limits ----------------------------------------------------------------------


def test_every_request_has_a_timeout_and_a_size_cap(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", png(64))

    make(dirs, fetch).refresh(tile())

    page_call, image_call = fetch.calls
    assert 0 < page_call["timeout"] <= 5 and 0 < image_call["timeout"] <= 5
    assert 0 < page_call["max_bytes"] <= 1024 * 1024
    assert 0 < image_call["max_bytes"] <= 1024 * 1024


def test_an_image_cut_off_at_the_size_cap_is_refused(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.site["https://movies.example.com/i.png"] = Fetched(
        "https://movies.example.com/i.png", "image/png", png(64), truncated=True
    )

    assert make(dirs, fetch).refresh(tile()) is None


def test_a_page_cut_off_at_the_size_cap_still_gives_the_icons_in_its_first_bytes(dirs):
    fetch = FakeFetch()
    fetch.site["https://movies.example.com/"] = Fetched(
        "https://movies.example.com/",
        "text/html",
        b'<head><link rel="icon" sizes="64x64" href="/i.png"></head><body>' + b"x" * 1000,
        truncated=True,
    )
    fetch.image("https://movies.example.com/i.png", png(64))

    assert make(dirs, fetch).refresh(tile()).read_bytes() == png(64)


def test_the_whole_search_stops_when_its_time_budget_is_used_up(dirs):
    fetch = FakeFetch()
    fetch.page(
        "https://movies.example.com/",
        '<link rel="icon" sizes="64x64" href="/a.png">'
        '<link rel="icon" sizes="32x32" href="/b.png">',
    )
    fetch.image("https://movies.example.com/a.png", b"not an image")
    fetch.image("https://movies.example.com/b.png", png(32))
    now = [0.0]

    def clock():
        now[0] += 4  # every look at the clock costs 4 seconds; the budget is 10
        return now[0]

    icons_dir, bundled_dir = dirs
    store = IconStore(icons_dir, bundled_dir, fetch=fetch, clock=clock)

    assert store.refresh(tile()) is None
    # The page and the first icon fit in the budget; /b.png and favicon.ico never got a turn.
    assert fetch.urls == ["https://movies.example.com/", "https://movies.example.com/a.png"]


def test_at_most_a_few_declared_icons_are_downloaded(dirs):
    fetch = FakeFetch()
    links = "".join(f'<link rel="icon" sizes="{n}x{n}" href="/{n}.png">' for n in range(20, 40))
    fetch.page("https://movies.example.com/", links)

    make(dirs, fetch).refresh(tile())

    assert len(fetch.calls) <= 1 + 5 + 1  # the page, five icons, favicon.ico


# --- one icon per Tile id --------------------------------------------------------


def test_refreshing_replaces_the_icon_instead_of_adding_another(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", "<html></html>")
    fetch.image("https://movies.example.com/favicon.ico", ico(16), "image/x-icon")
    store = make(dirs, fetch)
    first = store.refresh(tile())
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/new.png">')
    fetch.image("https://movies.example.com/new.png", png(64))

    second = store.refresh(tile())

    assert first.suffix == ".ico" and second.suffix == ".png"
    assert sorted(p.name for p in dirs[0].iterdir()) == ["movies.png"]


def test_icons_of_different_tiles_are_kept_apart(dirs):
    fetch = FakeFetch()
    fetch.page("https://a.example.com/", '<link rel="icon" sizes="32x32" href="/i.png">')
    fetch.image("https://a.example.com/i.png", png(32))
    fetch.page("https://b.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://b.example.com/i.png", png(64))
    store = make(dirs, fetch)

    a = store.refresh(tile("a", "A", "https://a.example.com/"))
    b = store.refresh(tile("b", "B", "https://b.example.com/"))

    assert a.read_bytes() == png(32) and b.read_bytes() == png(64)


def test_an_old_icon_is_dropped_when_the_site_no_longer_gives_one(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", png(64))
    store = make(dirs, fetch)
    store.refresh(tile())

    other = tile(url="https://other.example.org/")  # the Tile now points to a site with no icon
    assert store.refresh(other) is None
    assert store.path_for(other) is None


def test_remove_deletes_the_icon(dirs):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", png(64))
    store = make(dirs, fetch)
    store.refresh(tile())

    store.remove("movies")

    assert store.path_for(tile()) is None
    assert list(dirs[0].iterdir()) == []


def test_a_tile_id_can_never_name_a_file_outside_the_icons_folder(dirs):
    store = make(dirs, FakeFetch())
    sneaky = tile("../../etc/passwd")

    assert store.path_for(sneaky) is None
    store.remove("../x")  # does nothing, does not raise


def test_a_full_disk_does_not_raise(dirs, monkeypatch):
    fetch = FakeFetch()
    fetch.page("https://movies.example.com/", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://movies.example.com/i.png", png(64))

    def broken(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("tvnook.icons.write_atomic", broken)

    assert make(dirs, fetch).refresh(tile()) is None


# --- Presets ---------------------------------------------------------------------


NETFLIX = {"id": "netflix", "name": "Netflix", "url": "https://www.netflix.com", "allow": []}


def test_the_shipped_data_folder_has_a_valid_png_for_every_preset():
    shipped = Path(__file__).resolve().parents[2] / "data" / "icons"

    for preset in PRESETS:
        body = (shipped / f"{preset['id']}.png").read_bytes()
        assert image_kind(body) == "png", preset["id"]


def test_a_preset_uses_its_bundled_icon_without_any_fetch(dirs):
    icons_dir, bundled_dir = dirs
    bundled_dir.mkdir()
    (bundled_dir / "netflix.png").write_bytes(png(256))
    fetch = FakeFetch()

    assert make(dirs, fetch).path_for(NETFLIX) == bundled_dir / "netflix.png"
    assert fetch.calls == []


def test_a_preset_that_was_pointed_at_another_site_does_not_keep_the_bundled_icon(dirs):
    _icons_dir, bundled_dir = dirs
    bundled_dir.mkdir()
    (bundled_dir / "netflix.png").write_bytes(png(256))
    elsewhere = {**NETFLIX, "url": "https://my-own-server.example.com/"}

    assert make(dirs, FakeFetch()).path_for(elsewhere) is None


def test_a_stored_icon_wins_over_the_bundled_one(dirs):
    icons_dir, bundled_dir = dirs
    bundled_dir.mkdir()
    (bundled_dir / "netflix.png").write_bytes(png(256))
    fetch = FakeFetch()
    fetch.page("https://www.netflix.com", '<link rel="icon" sizes="64x64" href="/i.png">')
    fetch.image("https://www.netflix.com/i.png", png(64))
    store = make(dirs, fetch)

    stored = store.refresh(NETFLIX)

    assert store.path_for(NETFLIX) == stored
