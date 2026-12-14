"""Tests for the Close command: closes the focused window gracefully, never the Launcher.

Seam: the subprocess boundary (FakeRunner with a canned Sway tree, exact arguments).
"""

from sway_tree import GET_TREE, LAUNCHER, NETFLIX, POPUP, tree, win
from tvnook.close import close_focused, main
from tvnook.fake_runner import FakeRunner
from tvnook.sway import Sway


def run_close(*windows):
    fake = FakeRunner()
    fake.answer(GET_TREE, stdout=tree(*windows))
    outcome = close_focused(Sway(run=fake.run))
    return outcome, fake.calls


def test_the_focused_app_is_asked_to_close_and_nothing_else():
    outcome, calls = run_close(win(10, LAUNCHER), win(11, NETFLIX, focused=True))

    assert outcome == "closed"
    assert calls == [GET_TREE, ["swaymsg", "[con_id=11]", "kill"]]


def test_only_the_focused_window_is_closed_when_there_are_several():
    outcome, calls = run_close(
        win(10, LAUNCHER), win(11, NETFLIX), win(12, POPUP, floating=True, focused=True)
    )

    assert outcome == "closed"
    assert calls == [GET_TREE, ["swaymsg", "[con_id=12]", "kill"]]


def test_the_launcher_is_never_closed_even_when_focused():
    outcome, calls = run_close(win(10, LAUNCHER, focused=True), win(11, NETFLIX))

    assert outcome == "nothing to close"
    assert calls == [GET_TREE]


def test_with_no_focused_window_nothing_happens():
    outcome, calls = run_close(win(10, LAUNCHER), win(11, NETFLIX))

    assert outcome == "nothing to close"
    assert calls == [GET_TREE]


def test_the_command_exits_zero_on_success_and_nonzero_with_a_message_on_error(capsys):
    fake = FakeRunner()
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, NETFLIX, focused=True)))
    assert main(run=fake.run) == 0

    broken = FakeRunner()
    broken.answer(GET_TREE, returncode=1, stderr="Unable to connect to sway")
    assert main(run=broken.run) == 1
    assert "Sway" in capsys.readouterr().err
