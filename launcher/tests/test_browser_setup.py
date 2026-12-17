"""Tests for Browser setup: opening the browser's Widevine settings page.

Seam: the Browser's public `launch_setup()` with a FakeRunner standing in for the
subprocess boundary, as in test_browser.py. What comes out is the exact argument list
issued: the browser opened on its own settings page (never a Tile's web address) in a
separate Profile that no Tile can have, and never a sandbox flag. Nothing starts a real
program.
"""

import pytest

from tvnook.browser import Browser, BrowserError
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.widevine import SETUP_APP_ID, WIDEVINE_SETTINGS_URL

DATA = "/home/tv/.config/tv-nook/browser"
PS = ["ps", "-eo", "pid=,args="]
SETUP_LAUNCH = [
    "brave-browser",
    "--ozone-platform=wayland",
    f"--user-data-dir={DATA}",
    "--profile-directory=_setup",
    "--kiosk",
    "--app=brave://settings/extensions",
    # Brave gives a brave:// page the plain window id "brave-browser", which the one-App watcher
    # cannot tell from a stray window and closes (seen on the real machine): --class names it.
    "--class=tv-nook-setup",
]


def make(fake, **config):
    return Browser(Config(**config), DATA, run=fake.run, sleep=lambda _: None)


def test_the_widevine_page_is_the_browsers_extensions_settings():
    assert WIDEVINE_SETTINGS_URL == "brave://settings/extensions"


def test_the_setup_window_class_is_the_id_the_watcher_looks_for():
    assert SETUP_APP_ID == "tv-nook-setup"
    assert f"--class={SETUP_APP_ID}" in SETUP_LAUNCH


def test_a_tiles_app_gets_no_window_class_of_its_own():
    fake = FakeRunner()

    make(fake).launch("netflix", "https://www.netflix.com/")

    assert not [arg for arg in fake.calls[-1] if arg.startswith("--class")]


def test_launch_setup_opens_the_widevine_page_in_its_own_profile():
    fake = FakeRunner()

    make(fake).launch_setup(WIDEVINE_SETTINGS_URL)

    assert fake.calls == [PS, SETUP_LAUNCH]


def test_the_setup_profile_can_never_be_a_tile_id():
    # Tile ids are lowercase letters, digits and hyphens (see tiles.py), so no Tile has
    # this Profile and the setup window never mixes with a Tile's logins.
    from tvnook.tiles import ID_PATTERN

    assert not ID_PATTERN.match("_setup")


def test_a_lingering_browser_is_closed_before_the_setup_page_opens():
    fake = FakeRunner()
    fake.answer(PS, stdout=f"  200 /opt/brave --user-data-dir={DATA}\n")
    fake.answer(PS, stdout="")  # gone after the polite close

    make(fake).launch_setup(WIDEVINE_SETTINGS_URL)

    assert fake.calls[1] == ["kill", "-TERM", "200"]
    assert fake.calls[-1] == SETUP_LAUNCH


def test_extra_flags_are_added_like_for_a_tile_and_a_sandbox_flag_is_refused():
    fake = FakeRunner()
    make(fake, brave_extra_flags=["--enable-features=VaapiVideoDecoder"]).launch_setup(
        WIDEVINE_SETTINGS_URL
    )
    assert fake.calls[-1] == [*SETUP_LAUNCH, "--enable-features=VaapiVideoDecoder"]  # after --class

    fake = FakeRunner()
    with pytest.raises(BrowserError, match="sandbox"):
        make(fake, brave_extra_flags=["--no-sandbox"]).launch_setup(WIDEVINE_SETTINGS_URL)
    assert fake.calls == []


@pytest.mark.parametrize(
    "url",
    ["https://example.com/", "file:///etc/passwd", "brave://settings; reboot", "", "javascript:1"],
)
def test_only_the_browsers_own_pages_can_be_opened_as_setup(url):
    fake = FakeRunner()

    with pytest.raises(BrowserError):
        make(fake).launch_setup(url)

    assert fake.calls == []
