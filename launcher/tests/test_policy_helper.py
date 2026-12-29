"""Tests for the root Policy helper, driven through its entry point.

The seam: a Tiles file and a static base Policy in a temporary directory ->
`main()` -> the generated Policy file. Every test runs the real helper and
reads the generated Policy back as JSON. Nothing here looks inside the modules.
"""

import json
import os
from pathlib import Path

import pytest

from tvnook.helper import Paths, main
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
def store(paths):
    return TilesStore(paths.tiles)


def generated(paths):
    return json.loads(paths.policy.read_text(encoding="utf-8"))


def test_blocks_everything_and_allows_the_domains_of_all_tiles(paths, store):
    store.first_run()
    store.add("BBC", "https://www.bbc.co.uk/iplayer")
    store.add("Foo", "https://foo.github.io")
    store.add("Server", "http://192.168.1.20:8096")

    assert main([], paths=paths) == 0

    policy = generated(paths)
    assert policy["URLBlocklist"] == ["*"]
    for entry in ["youtube.com", "google.com", "bbc.co.uk", "foo.github.io", "192.168.1.20:8096"]:
        assert entry in policy["URLAllowlist"]
    # bbc.co.uk allows the BBC only, never all of .co.uk; foo.github.io never all of github.io
    assert "co.uk" not in policy["URLAllowlist"]
    assert "github.io" not in policy["URLAllowlist"]


def test_without_a_tiles_file_the_presets_are_used(paths):
    assert not paths.tiles.exists()

    assert main([], paths=paths) == 0

    allowlist = generated(paths)["URLAllowlist"]
    for entry in ["youtube.com", "netflix.com", "twitch.tv", "primevideo.com"]:
        assert entry in allowlist
    assert not paths.tiles.exists()  # the helper only reads Tiles, it never creates the file


def test_shields_are_enabled_for_every_tile_site(paths, store):
    store.add("BBC", "https://www.bbc.co.uk")
    store.add("Server", "http://192.168.1.20:8096")

    assert main([], paths=paths) == 0

    shields = generated(paths)["BraveShieldsEnabledForUrls"]
    assert "[*.]bbc.co.uk" in shields
    assert "192.168.1.20:8096" in shields


def test_policy_has_the_fixed_privacy_and_popup_settings(paths):
    assert main([], paths=paths) == 0

    policy = generated(paths)
    assert policy["DefaultPopupsSetting"] == 2  # 2 = block
    assert policy["BackgroundModeEnabled"] is False
    assert policy["DefaultNotificationsSetting"] == 2
    assert policy["DefaultGeolocationSetting"] == 2
    assert policy["BraveRewardsDisabled"] is True
    assert policy["BraveWalletDisabled"] is True
    assert policy["BraveVPNDisabled"] is True
    assert policy["BraveAIChatEnabled"] is False
    assert policy["BraveNewsDisabled"] is True
    assert policy["TorDisabled"] is True
    assert policy["BraveWebDiscoveryEnabled"] is False
    assert policy["BraveP3AEnabled"] is False
    assert policy["BraveStatsPingEnabled"] is False
    assert policy["SyncDisabled"] is True
    assert policy["BrowserSignin"] == 0
    assert policy["MetricsReportingEnabled"] is False


def test_policy_allows_the_browser_settings_pages_for_widevine_setup(paths):
    assert main([], paths=paths) == 0

    allowlist = generated(paths)["URLAllowlist"]
    assert "brave://settings" in allowlist
    assert "brave://components" in allowlist


def test_policy_allows_data_frames_for_stream_player_sandbox_checks(paths):
    assert main([], paths=paths) == 0

    assert "data:" in generated(paths)["URLAllowlist"]


def test_policy_never_disables_the_sandbox(paths):
    assert main([], paths=paths) == 0

    text = paths.policy.read_text(encoding="utf-8").lower()
    assert "sandbox" not in text


def test_generated_policy_is_the_static_base_merged_with_the_tiles(paths, store, tmp_path):
    base = tmp_path / "base.json"
    base.write_text(
        json.dumps(
            {
                "URLBlocklist": ["*"],
                "URLAllowlist": ["brave://settings"],
                "SomeFixedSetting": 7,
            }
        ),
        encoding="utf-8",
    )
    paths = Paths(tiles=paths.tiles, base_policy=base, policy=paths.policy)
    store.add("BBC", "https://www.bbc.co.uk")

    assert main([], paths=paths) == 0

    policy = generated(paths)
    assert policy["SomeFixedSetting"] == 7
    assert policy["URLAllowlist"][0] == "brave://settings"  # base entries come first
    assert "bbc.co.uk" in policy["URLAllowlist"]
    # the base is a separate file and the helper never rewrites it
    assert json.loads(base.read_text(encoding="utf-8"))["URLAllowlist"] == ["brave://settings"]


def test_a_rerun_after_a_tile_change_replaces_the_allowlist(paths, store):
    store.add("BBC", "https://www.bbc.co.uk")
    assert main([], paths=paths) == 0
    store.remove("bbc")

    assert main([], paths=paths) == 0

    assert "bbc.co.uk" not in generated(paths)["URLAllowlist"]


def test_takes_no_arguments(paths, capsys):
    assert main(["--tiles", "/etc/shadow"], paths=paths) != 0

    assert not paths.policy.exists()
    assert "no arguments" in capsys.readouterr().err


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "https://user:secret@example.com",
        "http://[::1]/",
        "javascript:alert(1)",
        "https://co.uk",
        "",
    ],
)
def test_revalidates_every_url_even_in_a_hand_edited_tiles_file(paths, bad_url, capsys):
    paths.tiles.parent.mkdir(parents=True)
    paths.tiles.write_text(
        json.dumps({"tiles": [{"id": "evil", "name": "Evil", "url": bad_url, "allow": []}]}),
        encoding="utf-8",
    )

    assert main([], paths=paths) == 1

    assert not paths.policy.exists()
    assert "Evil" in capsys.readouterr().err


def test_revalidates_extra_allowed_domains_too(paths):
    paths.tiles.parent.mkdir(parents=True)
    paths.tiles.write_text(
        json.dumps(
            {
                "tiles": [
                    {"id": "a", "name": "A", "url": "https://example.com", "allow": ["file:///x"]}
                ]
            }
        ),
        encoding="utf-8",
    )

    assert main([], paths=paths) == 1
    assert not paths.policy.exists()


def test_a_bad_tiles_file_leaves_the_previous_policy_in_place(paths, store):
    store.add("BBC", "https://www.bbc.co.uk")
    assert main([], paths=paths) == 0
    before = paths.policy.read_text(encoding="utf-8")
    paths.tiles.write_text("{ not json", encoding="utf-8")

    assert main([], paths=paths) == 1

    assert paths.policy.read_text(encoding="utf-8") == before


def _symlink_or_skip(link, target):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("this machine does not allow creating symlinks")


def test_refuses_a_tiles_file_that_is_a_symlink(paths, store, tmp_path, capsys):
    store.add("BBC", "https://www.bbc.co.uk")
    real = tmp_path / "elsewhere.json"
    paths.tiles.replace(real)
    _symlink_or_skip(paths.tiles, real)

    assert main([], paths=paths) == 1

    assert not paths.policy.exists()
    assert "symlink" in capsys.readouterr().err


def test_refuses_a_tiles_folder_that_is_a_symlink(paths, store, tmp_path, capsys):
    store.add("BBC", "https://www.bbc.co.uk")
    real_dir = tmp_path / "real-var"
    paths.tiles.parent.rename(real_dir)
    _symlink_or_skip(paths.tiles.parent, real_dir)

    assert main([], paths=paths) == 1

    assert not paths.policy.exists()
    assert "symlink" in capsys.readouterr().err


def test_refuses_a_generated_policy_path_that_is_a_symlink(paths, tmp_path, capsys):
    target = tmp_path / "victim.txt"
    target.write_text("keep me", encoding="utf-8")
    paths.policy.parent.mkdir(parents=True)
    _symlink_or_skip(paths.policy, target)

    assert main([], paths=paths) == 1

    assert target.read_text(encoding="utf-8") == "keep me"
    assert "symlink" in capsys.readouterr().err


def test_policy_is_world_readable_so_brave_can_load_it(paths):
    assert main([], paths=paths) == 0

    if os.name == "posix":
        assert paths.policy.stat().st_mode & 0o777 == 0o644


def test_a_failed_write_leaves_the_old_policy_and_no_temporary_files(paths, store, monkeypatch):
    store.add("BBC", "https://www.bbc.co.uk")
    assert main([], paths=paths) == 0
    before = paths.policy.read_text(encoding="utf-8")
    store.add("Foo", "https://foo.github.io")

    def power_cut(*_args, **_kwargs):
        raise OSError("power cut")

    monkeypatch.setattr(os, "replace", power_cut)  # the one fault we inject
    assert main([], paths=paths) == 1
    monkeypatch.undo()

    assert paths.policy.read_text(encoding="utf-8") == before
    assert [p.name for p in paths.policy.parent.iterdir()] == ["tv-nook.json"]
