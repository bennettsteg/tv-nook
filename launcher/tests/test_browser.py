"""Tests for the Browser: launch, stale-process check, graceful close, force-kill.

Seam: the subprocess boundary. A FakeRunner returns canned `ps` listings and the
tests assert on the exact argument lists the Browser issues, in order. Nothing
here starts a real program or really waits (sleep is replaced too).
"""

import pytest

from tvnook.browser import Browser, BrowserError, default_data_dir
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner

DATA = "/home/tv/.config/tv-nook/browser"
PS = ["ps", "-eo", "pid=,args="]
BRAVE = "/opt/brave.com/brave/brave"

LAUNCH_NETFLIX = [
    "brave-browser",
    "--ozone-platform=wayland",
    f"--user-data-dir={DATA}",
    "--profile-directory=netflix",
    "--kiosk",
    "--app=https://www.netflix.com/",
]


def listing(*lines):
    return "\n".join(lines) + "\n"


# A lingering Brave: the main process plus two children, all sharing the data dir.
STALE = listing(
    "    1 /sbin/init",
    f"  200 {BRAVE} --user-data-dir={DATA} --profile-directory=youtube --app=https://youtube.com/",
    f"  201 {BRAVE} --type=zygote --user-data-dir={DATA}",
    f"  202 {BRAVE} --type=renderer --user-data-dir={DATA} --lang=en-US",
    "  300 python3 something_else.py",
)
NOTHING = listing("    1 /sbin/init", "  300 python3 something_else.py")


class Sleeper:
    def __init__(self):
        self.naps = []

    def __call__(self, seconds):
        self.naps.append(seconds)


@pytest.fixture
def fake():
    return FakeRunner()


@pytest.fixture
def sleeper():
    return Sleeper()


def make(fake, sleeper, **config):
    return Browser(
        Config(**config), DATA, run=fake.run, sleep=sleeper, close_timeout=2.0, poll_interval=0.5
    )


# --- the launch command ---------------------------------------------------


def test_launch_command_is_exactly_wayland_data_dir_profile_kiosk_and_app_mode(fake, sleeper):
    command = make(fake, sleeper).launch_command("netflix", "https://www.netflix.com/")

    assert command == LAUNCH_NETFLIX


def test_configured_extra_flags_come_last(fake, sleeper):
    browser = make(fake, sleeper, brave_extra_flags=["--enable-features=VaapiVideoDecoder", "--x"])

    command = browser.launch_command("netflix", "https://www.netflix.com/")

    assert command == [*LAUNCH_NETFLIX, "--enable-features=VaapiVideoDecoder", "--x"]


@pytest.mark.parametrize("flag", ["--no-sandbox", "--disable-setuid-sandbox", "--NO-SANDBOX"])
def test_the_no_sandbox_flag_is_refused_even_if_configured(fake, sleeper, flag):
    browser = make(fake, sleeper, brave_extra_flags=[flag])

    with pytest.raises(BrowserError, match="sandbox"):
        browser.launch_command("netflix", "https://www.netflix.com/")
    with pytest.raises(BrowserError, match="sandbox"):
        browser.launch("netflix", "https://www.netflix.com/")
    assert fake.calls == []  # refused before anything ran


@pytest.mark.parametrize("tile_id", ["", "../evil", "Net Flix", "-flag", "a/b"])
def test_a_tile_id_that_is_not_a_plain_slug_is_refused(fake, sleeper, tile_id):
    with pytest.raises(BrowserError):
        make(fake, sleeper).launch_command(tile_id, "https://example.com/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "--no-sandbox", ""])
def test_only_http_and_https_urls_are_launched(fake, sleeper, url):
    with pytest.raises(BrowserError):
        make(fake, sleeper).launch_command("netflix", url)


def test_the_default_data_dir_belongs_to_the_configured_user():
    assert default_data_dir(Config(user="kiosk")) == "/home/kiosk/.config/tv-nook/browser"


def test_the_data_dir_is_in_the_users_real_home_when_it_is_not_under_home():
    # An existing user can have any home (the setup command reads it with getent too).
    homes = {"kiosk": "/srv/kiosk"}

    path = default_data_dir(Config(user="kiosk"), home_of=homes.get)

    assert path == "/srv/kiosk/.config/tv-nook/browser"


def test_an_unknown_user_falls_back_to_slash_home_slash_user():
    assert default_data_dir(Config(user="kiosk"), home_of=lambda _user: None) == (
        "/home/kiosk/.config/tv-nook/browser"
    )


# --- launching ------------------------------------------------------------


def test_launch_checks_for_a_stale_process_then_starts_the_app_in_the_background(fake, sleeper):
    fake.answer(PS, stdout=NOTHING)

    make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert fake.calls == [PS, LAUNCH_NETFLIX]
    assert sleeper.naps == []


def test_launch_starts_the_app_without_waiting_for_it(fake):
    calls = []

    def run(args, *, timeout=None, background=False):
        calls.append((list(args), background))
        return fake.run(args)

    fake.answer(PS, stdout=NOTHING)
    Browser(Config(), DATA, run=run, sleep=lambda s: None).launch("netflix", "https://x.com/")

    assert calls[-1] == (
        [*LAUNCH_NETFLIX[:-1], "--app=https://x.com/"],
        True,
    )


def test_a_stale_browser_is_asked_to_quit_then_the_new_app_launches(fake, sleeper):
    fake.answer(PS, stdout=STALE)  # found before launch
    fake.answer(PS, stdout=NOTHING)  # gone after the polite request

    make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert fake.calls == [PS, ["kill", "-TERM", "200"], PS, LAUNCH_NETFLIX]


def test_a_stale_browser_that_will_not_quit_is_force_killed_before_launching(fake, sleeper):
    fake.answer(PS, stdout=STALE)  # it never goes away

    make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert fake.calls == [
        PS,  # the stale check
        ["kill", "-TERM", "200"],
        PS,  # polled 4 times (2.0s timeout / 0.5s interval)
        PS,
        PS,
        PS,
        ["kill", "-KILL", "200", "201", "202"],
        LAUNCH_NETFLIX,
    ]


def test_launch_does_not_start_an_app_if_the_stale_process_survives_the_kill(fake, sleeper):
    fake.answer(PS, stdout=STALE)
    fake.answer(["kill", "-KILL", "200", "201", "202"], returncode=1, stderr="not permitted")

    with pytest.raises(BrowserError, match="still running"):
        make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert LAUNCH_NETFLIX not in fake.calls


def test_launch_refuses_to_guess_if_the_process_listing_fails(fake, sleeper):
    fake.answer(PS, returncode=1, stderr="ps: boom")

    with pytest.raises(BrowserError, match="process list"):
        make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert fake.calls == [PS]


# --- closing --------------------------------------------------------------


def test_close_with_nothing_running_does_nothing_more_than_look(fake, sleeper):
    fake.answer(PS, stdout=NOTHING)

    outcome = make(fake, sleeper).close()

    assert outcome == "not running"
    assert fake.calls == [PS]


def test_close_is_graceful_first_and_only_the_main_process_gets_the_request(fake, sleeper):
    fake.answer(PS, stdout=STALE)
    fake.answer(PS, stdout=STALE)  # still there after the first nap
    fake.answer(PS, stdout=NOTHING)  # gone after the second

    outcome = make(fake, sleeper).close()

    assert outcome == "graceful"
    assert fake.calls == [PS, ["kill", "-TERM", "200"], PS, PS]
    assert sleeper.naps == [0.5, 0.5]


def test_close_force_kills_every_process_of_the_data_dir_after_the_timeout(fake, sleeper):
    fake.answer(PS, stdout=STALE)

    outcome = make(fake, sleeper).close()

    assert outcome == "forced"
    assert fake.calls[-1] == ["kill", "-KILL", "200", "201", "202"]
    assert sum(sleeper.naps) == 2.0  # waited the whole timeout, no longer


def test_leftover_children_without_a_main_process_are_killed_straight_away(fake, sleeper):
    children_only = listing(
        f"  201 {BRAVE} --type=zygote --user-data-dir={DATA}",
        f"  202 {BRAVE} --type=gpu-process --user-data-dir={DATA}",
    )
    fake.answer(PS, stdout=children_only)
    fake.answer(PS, stdout=children_only)

    outcome = make(fake, sleeper).close()

    assert outcome == "forced"
    assert ["kill", "-TERM", "201"] not in fake.calls
    assert fake.calls[1] == ["kill", "-KILL", "201", "202"]


def test_another_browser_with_a_different_data_dir_is_left_alone(fake, sleeper):
    other = listing(
        f"  400 {BRAVE} --user-data-dir={DATA}-backup",
        f"  401 {BRAVE} --user-data-dir=/home/someone/else",
        f"  402 {BRAVE} --profile-directory=x",
        "  403 vim /home/tv/.config/tv-nook/browser/notes.txt",
    )
    fake.answer(PS, stdout=other)

    assert make(fake, sleeper).close() == "not running"
    assert fake.calls == [PS]


def test_no_call_ever_goes_through_a_shell(fake, sleeper):
    fake.answer(PS, stdout=STALE)

    make(fake, sleeper).launch("netflix", "https://www.netflix.com/")

    assert all(isinstance(call, list) for call in fake.calls)
    assert not any(call[0] in ("sh", "bash", "dash") or "-c" in call for call in fake.calls)
