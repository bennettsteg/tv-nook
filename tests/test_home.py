"""Tests for the Home command: close every non-Launcher window, wait, then force-kill Brave.

Seam: the subprocess boundary. A FakeRunner returns canned Sway trees and `ps` listings;
tests assert on the exact argument lists, in order. Sleep is replaced: nothing waits.
"""

import pytest

from sway_tree import GET_TREE, LAUNCHER, NETFLIX, POPUP, tree, win
from tvnook.browser import Browser
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.home import home, main
from tvnook.sway import Sway

DATA = "/home/tv/.config/tv-nook/browser"
PS = ["ps", "-eo", "pid=,args="]
BRAVE = "/opt/brave.com/brave/brave"
RUNNING = f"  200 {BRAVE} --user-data-dir={DATA} --app=https://www.netflix.com/\n"
NOTHING = "    1 /sbin/init\n"

ONLY_LAUNCHER = tree(win(10, LAUNCHER, focused=True))
WITH_APP = tree(win(10, LAUNCHER), win(11, NETFLIX, focused=True))
WITH_APP_AND_POPUP = tree(win(10, LAUNCHER), win(11, NETFLIX), win(12, POPUP, floating=True))


def kill(con_id):
    return ["swaymsg", f"[con_id={con_id}]", "kill"]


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


def run_home(fake, sleeper):
    sway = Sway(run=fake.run)
    browser = Browser(Config(), DATA, run=fake.run, sleep=sleeper, close_timeout=1.0)
    return home(sway, browser, sleep=sleeper, timeout=1.0, interval=0.5)


def test_with_only_the_launcher_home_does_nothing_at_all(fake, sleeper):
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)

    outcome = run_home(fake, sleeper)

    assert outcome == "already home"
    assert fake.calls == [GET_TREE]  # looked, touched nothing, did not even check ps
    assert sleeper.naps == []


def test_pressing_home_twice_is_harmless(fake, sleeper):
    fake.answer(GET_TREE, stdout=WITH_APP)  # first press
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)  # the App is gone from then on
    fake.answer(PS, stdout=NOTHING)

    assert run_home(fake, sleeper) == "closed"
    fake.calls.clear()

    assert run_home(fake, sleeper) == "already home"
    assert fake.calls == [GET_TREE]


def test_the_app_is_closed_gracefully_through_sway_and_nothing_is_force_killed(fake, sleeper):
    fake.answer(GET_TREE, stdout=WITH_APP)
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)  # gone after the first wait
    fake.answer(PS, stdout=NOTHING)

    outcome = run_home(fake, sleeper)

    assert outcome == "closed"
    assert fake.calls == [GET_TREE, kill(11), GET_TREE, PS]
    assert sleeper.naps == [0.5]


def test_every_extra_window_is_closed_and_the_launcher_never_is(fake, sleeper):
    fake.answer(GET_TREE, stdout=WITH_APP_AND_POPUP)
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)
    fake.answer(PS, stdout=NOTHING)

    run_home(fake, sleeper)

    assert fake.calls == [GET_TREE, kill(11), kill(12), GET_TREE, PS]
    assert kill(10) not in fake.calls


def test_a_window_that_will_not_close_gets_the_browser_force_killed_after_the_timeout(
    fake, sleeper
):
    fake.answer(GET_TREE, stdout=WITH_APP)  # the App never goes away
    fake.answer(PS, stdout=RUNNING)

    outcome = run_home(fake, sleeper)

    assert outcome == "forced"
    assert fake.calls == [
        GET_TREE,
        kill(11),
        GET_TREE,  # polled twice (1.0s timeout / 0.5s interval)
        GET_TREE,
        PS,  # then the Browser's own close: look,
        ["kill", "-TERM", "200"],  # ask politely,
        PS,  # wait,
        PS,
        ["kill", "-KILL", "200"],  # then force
    ]


def test_a_browser_that_lingers_after_its_window_closed_is_still_cleaned_up(fake, sleeper):
    fake.answer(GET_TREE, stdout=WITH_APP)
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)
    fake.answer(PS, stdout=RUNNING)  # a helper process outlived the window
    fake.answer(PS, stdout=NOTHING)  # but exits when asked

    outcome = run_home(fake, sleeper)

    assert outcome == "closed"
    assert ["kill", "-TERM", "200"] in fake.calls


def test_no_call_ever_goes_through_a_shell(fake, sleeper):
    fake.answer(GET_TREE, stdout=WITH_APP)
    fake.answer(PS, stdout=RUNNING)

    run_home(fake, sleeper)

    assert all(isinstance(call, list) for call in fake.calls)
    assert not any(call[0] in ("sh", "bash", "dash") or "-c" in call for call in fake.calls)


def test_the_command_reports_errors_on_stderr_and_exits_nonzero(capsys, tmp_path):
    fake = FakeRunner()
    fake.answer(GET_TREE, stdout=ONLY_LAUNCHER)
    assert main(run=fake.run, sleep=lambda s: None, config_path=tmp_path / "none.conf") == 0

    broken = FakeRunner()
    broken.answer(GET_TREE, returncode=1, stderr="Unable to connect to sway")
    code = main(run=broken.run, sleep=lambda s: None, config_path=tmp_path / "none.conf")
    assert code == 1
    assert "Sway" in capsys.readouterr().err
