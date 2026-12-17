"""Tests for the Sway module: list windows, close a window, enforce the one-App rule, watch.

Seam: the subprocess boundary. A FakeRunner returns a canned Sway window tree and the
tests assert on the exact argument lists issued. Nothing starts a real program.
"""

import json

import pytest

from sway_tree import DEBUG_TERMINAL, GET_TREE, LAUNCHER, NETFLIX, POPUP, YOUTUBE, tree, win
from tvnook.fake_runner import FakeRunner
from tvnook.sway import Sway, SwayError, main
from tvnook.widevine import SETUP_APP_ID


@pytest.fixture
def fake():
    return FakeRunner()


def sway_with(fake, *windows, **kwargs):
    fake.answer(GET_TREE, stdout=tree(*windows, **kwargs))
    return Sway(run=fake.run)


# --- listing windows ------------------------------------------------------


def test_windows_come_from_one_get_tree_call_and_skip_workspaces_and_outputs(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, NETFLIX, focused=True))

    windows = sway.windows()

    assert fake.calls == [GET_TREE]
    assert [(w.id, w.app_id, w.focused) for w in windows] == [
        (10, LAUNCHER, False),
        (11, NETFLIX, True),
    ]


def test_floating_and_nested_windows_are_found_too(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, POPUP, floating=True), nested=True)

    assert sorted(w.id for w in sway.windows()) == [10, 11]


def test_an_xwayland_window_is_identified_by_its_class(fake):
    sway = sway_with(fake, win(12, None, x11_class="Steam"))

    assert [w.app_id for w in sway.windows()] == ["Steam"]


def test_a_failing_swaymsg_or_unreadable_tree_is_an_error_not_an_empty_list(fake):
    fake.answer(GET_TREE, returncode=1, stderr="Unable to connect to sway")
    with pytest.raises(SwayError, match="Sway"):
        Sway(run=fake.run).windows()

    broken = FakeRunner()
    broken.answer(GET_TREE, stdout="not json")
    with pytest.raises(SwayError, match="Sway"):
        Sway(run=broken.run).windows()


# --- closing a window -----------------------------------------------------


def test_close_asks_the_window_to_close_by_its_container_id(fake):
    sway = sway_with(fake, win(11, NETFLIX))
    (window,) = sway.windows()
    fake.calls.clear()

    sway.close(window)

    assert fake.calls == [["swaymsg", "[con_id=11]", "kill"]]


def test_the_launcher_window_is_never_closed(fake):
    sway = sway_with(fake, win(10, LAUNCHER))
    (launcher,) = sway.windows()
    fake.calls.clear()

    with pytest.raises(SwayError, match="Launcher"):
        sway.close(launcher)

    assert fake.calls == []


def test_a_failed_close_is_an_error(fake):
    sway = sway_with(fake, win(11, NETFLIX))
    (window,) = sway.windows()
    fake.answer(["swaymsg", "[con_id=11]", "kill"], returncode=2, stderr="No matching node")

    with pytest.raises(SwayError, match="close"):
        sway.close(window)


# --- the one-App rule -----------------------------------------------------

TILES = [
    {"id": "netflix", "name": "Netflix", "url": "https://www.netflix.com/", "allow": []},
    {"id": "youtube", "name": "YouTube", "url": "https://www.youtube.com/", "allow": []},
    {"id": "plex", "name": "Plex", "url": "http://192.168.1.5:32400/web", "allow": []},
]


def kill(con_id):
    return ["swaymsg", f"[con_id={con_id}]", "kill"]


def test_the_launcher_and_one_tiles_app_are_left_alone(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, NETFLIX, focused=True))

    closed = sway.enforce_one_app(TILES)

    assert closed == []
    assert fake.calls == [GET_TREE]


def test_a_popup_that_is_not_a_tiles_app_is_closed(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, NETFLIX), win(12, POPUP, floating=True))

    closed = sway.enforce_one_app(TILES)

    assert [w.id for w in closed] == [12]
    assert fake.calls == [GET_TREE, kill(12)]


def test_windows_that_are_not_brave_at_all_are_closed(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(12, "foot"), win(13, None, x11_class="Steam"))

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE, kill(12), kill(13)]


def test_with_two_apps_only_the_oldest_stays(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(21, YOUTUBE), win(15, NETFLIX))

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE, kill(21)]


def test_an_app_for_a_removed_tile_is_closed(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, NETFLIX))

    sway.enforce_one_app([t for t in TILES if t["id"] != "netflix"])

    assert fake.calls == [GET_TREE, kill(11)]


def test_a_local_service_tile_matches_on_its_host_without_the_port(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, "brave-192.168.1.5__web-plex"))

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE]


def test_the_browser_setup_window_counts_as_the_app_and_is_left_alone(fake):
    # Settings > Browser setup opens brave://settings/extensions (widevine.py). Brave names that
    # window by --class; without it Brave says "brave-browser" and the window was closed at once.
    sway = sway_with(fake, win(10, LAUNCHER), win(11, SETUP_APP_ID))

    closed = sway.enforce_one_app(TILES)

    assert closed == []
    assert fake.calls == [GET_TREE]


def test_a_plain_brave_window_is_still_a_stray_and_is_closed(fake):
    # "brave-browser" is what a normal browser window (a popup, a tab) is called, not the setup one.
    sway = sway_with(fake, win(10, LAUNCHER), win(11, "brave-browser"))

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE, kill(11)]


def test_the_setup_window_is_still_only_one_app_and_a_lookalike_is_closed(fake):
    sway = sway_with(
        fake,
        win(10, LAUNCHER),
        win(11, SETUP_APP_ID),
        win(15, NETFLIX),
        win(12, "brave-settings.evil.example__-netflix"),
        win(13, SETUP_APP_ID + "-two"),
    )

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE, kill(15), kill(12), kill(13)]


SUBSCRIBE = ["swaymsg", "-t", "subscribe", '["window"]']


def test_waiting_for_a_window_event_subscribes_once_and_says_whether_one_came(fake):
    fake.answer(SUBSCRIBE, stdout='{"change": "new"}\n')
    fake.answer(SUBSCRIBE, returncode=124, stderr="swaymsg: timed out")
    sway = Sway(run=fake.run)

    assert sway.wait_for_window_event(timeout=5) is True
    assert sway.wait_for_window_event(timeout=5) is False
    assert fake.calls == [SUBSCRIBE, SUBSCRIBE]


def test_a_broken_subscription_is_an_error(fake):
    fake.answer(SUBSCRIBE, returncode=1, stderr="Unable to connect")

    with pytest.raises(SwayError, match="watch"):
        Sway(run=fake.run).wait_for_window_event(timeout=5)


def test_watching_checks_the_windows_at_start_and_again_after_every_event(fake):
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, NETFLIX)))
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, NETFLIX), win(12, POPUP)))
    fake.answer(SUBSCRIBE, stdout='{"change": "new"}\n')
    rounds = iter([False, True])  # stop after the second check

    Sway(run=fake.run).watch(lambda: TILES, stop=lambda: next(rounds))

    assert fake.calls == [GET_TREE, SUBSCRIBE, GET_TREE, kill(12)]


def test_the_launcher_alone_means_nothing_to_do(fake):
    sway = sway_with(fake, win(10, LAUNCHER, focused=True))

    assert sway.enforce_one_app(TILES) == []
    assert fake.calls == [GET_TREE]


# --- the debug terminal ---------------------------------------------------


def test_the_debug_terminal_is_left_alone_so_the_owner_can_fix_the_machine(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, DEBUG_TERMINAL, focused=True))

    closed = sway.enforce_one_app(TILES)

    assert closed == []
    assert fake.calls == [GET_TREE]


def test_the_debug_terminal_does_not_count_as_the_one_app(fake):
    sway = sway_with(fake, win(10, LAUNCHER), win(11, DEBUG_TERMINAL), win(12, NETFLIX))

    sway.enforce_one_app(TILES)

    assert fake.calls == [GET_TREE]


# --- running the watcher in the session -----------------------------------


def write_tiles(tmp_path, tiles):
    path = tmp_path / "tiles.json"
    path.write_text(json.dumps({"tiles": tiles}), encoding="utf-8")
    return path


def test_the_watcher_command_closes_a_popup_using_the_tiles_file(fake, tmp_path):
    tiles_file = write_tiles(tmp_path, TILES)
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, NETFLIX), win(12, POPUP)))

    code = main([], run=fake.run, tiles_file=tiles_file, stop=lambda: True)

    assert code == 0
    assert fake.calls == [GET_TREE, kill(12)]


def test_with_no_tiles_file_yet_the_presets_decide_which_apps_are_allowed(fake, tmp_path):
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, YOUTUBE)))

    code = main([], run=fake.run, tiles_file=tmp_path / "missing.json", stop=lambda: True)

    assert code == 0
    assert fake.calls == [GET_TREE]  # YouTube is a Preset, so its App stays


def test_an_unreadable_tiles_file_stops_the_watcher_instead_of_closing_every_app(
    fake, tmp_path, capsys
):
    tiles_file = tmp_path / "tiles.json"
    tiles_file.write_text("not json", encoding="utf-8")
    fake.answer(GET_TREE, stdout=tree(win(10, LAUNCHER), win(11, NETFLIX)))

    code = main([], run=fake.run, tiles_file=tiles_file, stop=lambda: True)

    assert code == 1
    assert fake.calls == []  # nothing was closed
    assert "tv-nook" in capsys.readouterr().err


def test_a_sway_error_ends_the_watcher_with_a_message_so_the_respawn_loop_retries(
    fake, tmp_path, capsys
):
    fake.answer(GET_TREE, returncode=1, stderr="Unable to connect to sway")

    code = main([], run=fake.run, tiles_file=tmp_path / "missing.json", stop=lambda: True)

    assert code == 1
    assert "Sway" in capsys.readouterr().err
