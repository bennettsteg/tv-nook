"""Tests for the Tiles store, driven through its public operations.

The single seam: Tiles file on disk (a temporary directory) -> Allowlist.
Nothing here pokes at internals; every test uses add/edit/remove/first_run
and reads back the Tiles and the Allowlist they produce.
"""

import pytest
from tldextract.tldextract import ExtractResult

from tvnook.tiles import TilesError, TilesStore


@pytest.fixture
def store(tmp_path):
    return TilesStore(tmp_path / "tv-nook" / "tiles.json")


@pytest.fixture
def blank(store):
    """A store whose user has deleted every Tile (including the Presets)."""
    store.first_run()
    for tile in store.load():
        store.remove(tile["id"])
    return store


def test_first_run_copies_the_four_presets(store):
    store.first_run()

    names = [tile["name"] for tile in store.load()]
    assert names == ["YouTube", "Netflix", "Twitch", "Prime Video"]
    assert store.path.exists()


def test_presets_allow_their_own_site_and_known_sign_in_domains(store):
    store.first_run()

    assert store.allowlist() == [
        "youtube.com",
        "google.com",
        "netflix.com",
        "twitch.tv",
        "primevideo.com",
        "amazon.com",
    ]


def test_public_host_contributes_its_registrable_domain(blank):
    blank.add("BBC", "https://www.bbc.co.uk/iplayer")

    assert "bbc.co.uk" in blank.allowlist()


def test_registrable_domain_works_on_tldextract_releases_before_5_3(blank, monkeypatch):
    # top_domain_under_public_suffix only exists from tldextract 5.3; Ubuntu may ship an older
    # 5.x, where the same answer is called registered_domain.
    monkeypatch.delattr(ExtractResult, "top_domain_under_public_suffix")
    monkeypatch.setattr(
        ExtractResult,
        "registered_domain",
        property(
            lambda self: f"{self.domain}.{self.suffix}" if self.domain and self.suffix else ""
        ),
    )

    blank.add("BBC", "https://www.bbc.co.uk/iplayer")
    blank.add("Foo", "https://foo.github.io")

    assert blank.allowlist() == ["bbc.co.uk", "foo.github.io"]


def test_private_suffix_section_keeps_hosted_sites_apart(blank):
    # github.io is in the PSL private section: foo.github.io is its own site,
    # and must not allow every other GitHub Pages site.
    blank.add("Foo", "https://foo.github.io")

    allowlist = blank.allowlist()
    assert "foo.github.io" in allowlist
    assert "github.io" not in allowlist


def test_extra_allowed_domains_are_added_as_registrable_domains(blank):
    blank.add(
        "Site", "https://www.example.com", allow=["login.example.org", "https://sso.example.net/x"]
    )

    assert blank.allowlist() == ["example.com", "example.org", "example.net"]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://192.168.1.20:8096", "192.168.1.20:8096"),
        ("http://192.168.1.20", "192.168.1.20:80"),
        ("https://10.0.0.5/web", "10.0.0.5:443"),
        ("http://nas:8080", "nas:8080"),
        ("http://jellyfin.lan:8096/web", "jellyfin.lan:8096"),
        ("https://Media.Local", "media.local:443"),
    ],
)
def test_local_hosts_contribute_the_exact_host_and_port(blank, url, expected):
    blank.add("Local", url)

    assert blank.allowlist() == [expected]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://[::1]:8080/", "IPv6"),
        ("https://[2001:db8::1]/", "IPv6"),
        ("file:///etc/passwd", "file:"),
        ("https://user:secret@example.com", "user name or password"),
        ("https://user@example.com", "user name or password"),
        ("https:///path", "no host"),
        ("http://", "no host"),
        ("ftp://example.com", "http:// or https://"),
        ("javascript:alert(1)", "http:// or https://"),
        ("example.com", "http:// or https://"),
        ("", "empty"),
        ("   ", "empty"),
        ("https://exa mple.com", "spaces"),
        ("https://example.com:99999", "not a valid URL"),
        ("https://co.uk", "public suffix"),
        ("https://github.io", "public suffix"),
        ("https://example.notatld", "top-level domain"),
        ("https://-bad-.com", "valid host name"),
    ],
)
def test_unsafe_or_broken_urls_are_rejected_with_a_clear_message(blank, url, message):
    with pytest.raises(TilesError, match=message):
        blank.add("Bad", url)

    assert blank.load() == []  # nothing was saved


def test_a_bad_extra_allowed_domain_is_rejected(blank):
    with pytest.raises(TilesError, match="Extra allowed domains"):
        blank.add("Site", "https://example.com", allow=["https://user:pw@login.example.org"])

    assert blank.load() == []


def test_only_the_name_and_url_are_required(blank):
    with pytest.raises(TilesError, match="name is empty"):
        blank.add("  ", "https://example.com")


def test_tile_ids_are_lowercase_slugs(blank):
    assert blank.add("Prime Video!", "https://example.com")["id"] == "prime-video"
    assert blank.add("  Ünïcode  Café ", "https://example.com")["id"] == "unicode-cafe"
    assert blank.add("日本語", "https://example.com")["id"] == "tile"


def test_two_tiles_with_the_same_name_both_work(blank):
    first = blank.add("Netflix", "https://www.netflix.com")
    second = blank.add("Netflix", "https://www.netflix.com", allow=["example.org"])

    assert (first["id"], second["id"]) == ("netflix", "netflix-2")
    assert blank.allowlist() == ["netflix.com", "example.org"]


def test_renaming_a_tile_never_changes_its_id(blank):
    tile = blank.add("Old name", "https://example.com")

    blank.edit(tile["id"], name="New name")

    [renamed] = blank.load()
    assert renamed["id"] == "old-name"
    assert renamed["name"] == "New name"
    # A brand-new Tile called "Old name" must not steal the old id either way.
    assert blank.add("Old name", "https://example.com")["id"] == "old-name-2"


def test_editing_the_url_changes_the_allowlist(blank):
    tile = blank.add("Site", "https://example.com")

    blank.edit(tile["id"], url="https://www.example.org", allow=["example.net"])

    assert blank.allowlist() == ["example.org", "example.net"]


def test_a_rejected_edit_leaves_the_tile_unchanged(blank):
    tile = blank.add("Site", "https://example.com")

    with pytest.raises(TilesError):
        blank.edit(tile["id"], url="file:///etc/passwd")

    assert blank.load() == [tile]


def test_editing_or_removing_an_unknown_tile_is_an_error(blank):
    with pytest.raises(TilesError, match="no Tile"):
        blank.edit("nope", name="x")
    with pytest.raises(TilesError, match="no Tile"):
        blank.remove("nope")


def test_removing_a_tile_removes_its_domains(blank):
    keep = blank.add("Keep", "https://keep.example.com")
    gone = blank.add("Gone", "https://gone.example.org")

    blank.remove(gone["id"])

    assert [t["id"] for t in blank.load()] == [keep["id"]]
    assert blank.allowlist() == ["example.com"]


def test_tiles_survive_a_new_store_instance(store):
    store.add("Mine", "https://example.com")

    again = TilesStore(store.path)  # e.g. after a restart or an upgrade

    assert "mine" in [t["id"] for t in again.load()]


def test_first_run_never_overwrites_the_users_tiles(store):
    store.first_run()
    store.remove("netflix")
    store.add("Mine", "https://example.com")
    before = store.path.read_text(encoding="utf-8")

    store.first_run()  # the next boot, or a package upgrade

    assert store.path.read_text(encoding="utf-8") == before
    assert "netflix" not in [t["id"] for t in store.load()]


def test_the_user_owns_the_presets_after_the_copy(store):
    store.first_run()

    store.edit("youtube", name="My YouTube", allow=[])

    [youtube] = [t for t in store.load() if t["id"] == "youtube"]
    assert youtube["name"] == "My YouTube"
    assert "google.com" not in store.allowlist()
    # The shipped Presets are untouched: a fresh store still copies the originals.
    other = TilesStore(store.path.parent / "other.json")
    other.first_run()
    assert other.load()[0]["name"] == "YouTube"


def test_without_a_tiles_file_nothing_is_written_by_reading(store):
    assert [t["id"] for t in store.load()][0] == "youtube"
    assert not store.path.exists()


def test_an_unreadable_tiles_file_is_reported_and_left_alone(store):
    store.path.parent.mkdir(parents=True)
    store.path.write_text("{ this is not json", encoding="utf-8")

    with pytest.raises(TilesError, match="cannot be read"):
        store.first_run()
        store.add("Mine", "https://example.com")

    assert store.path.read_text(encoding="utf-8") == "{ this is not json"


def test_saving_leaves_no_temporary_files_behind(store):
    store.add("Mine", "https://example.com")

    assert [p.name for p in store.path.parent.iterdir()] == ["tiles.json"]


def test_allowlist_has_no_duplicates(blank):
    blank.add("A", "https://a.example.com")
    blank.add("B", "https://b.example.com", allow=["example.com"])

    assert blank.allowlist() == ["example.com"]
