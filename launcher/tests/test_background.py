"""Tests for slow jobs kept off the GTK thread: saving a Tile and connecting to Wi-Fi.

Seam: a Background with a pretend main loop (`deliver=queue.put`: what GTK would run on its
own thread is taken off the queue and run by the test). The models are the real
LauncherModel and SettingsModel over a real TilesStore and a Wifi on a FakeRunner. No GTK is
involved; that the window shows the busy state is checked by hand (see the phase 4 and
Wi-Fi/Power checklists in docs/).
"""

import queue
import threading

import pytest

from tvnook.background import Background
from tvnook.browser import Browser, default_data_dir
from tvnook.config import Config
from tvnook.fake_runner import FakeRunner
from tvnook.launcher_model import LauncherModel
from tvnook.settings_model import SettingsModel
from tvnook.tile_editor import TileEditor
from tvnook.tiles import TilesStore
from tvnook.wifi import Wifi

LIST = ["nmcli", "--terse", "--fields", "IN-USE,SSID,SECURITY,SIGNAL", "device", "wifi", "list"]
CONNECT = ["nmcli", "--wait", "45", "device", "wifi", "connect", "Cafe"]


class MainLoop:
    """A pretend GTK main loop: a job hands its result over with `deliver`; the test runs it."""

    def __init__(self):
        self._queue = queue.Queue()
        self.deliver = self._queue.put

    def run_next(self):
        self._queue.get(timeout=5)()


@pytest.fixture
def loop():
    return MainLoop()


def test_without_a_main_loop_the_job_and_its_result_run_at_once():
    background = Background()
    seen = []

    background.start(lambda: 41 + 1, seen.append)

    assert seen == [42]
    assert background.busy is False


def test_with_a_main_loop_the_job_runs_on_another_thread_and_the_result_comes_back_on_the_loop(
    loop,
):
    background = Background(loop.deliver)
    ran_on, seen = [], []

    def job():
        ran_on.append(threading.current_thread())
        return "saved"

    background.start(job, seen.append)

    assert background.busy is True
    assert seen == []  # only the loop hands the result over
    loop.run_next()
    assert ran_on[0] is not threading.current_thread()
    assert seen == ["saved"]
    assert background.busy is False


def test_a_second_job_is_refused_while_one_runs(loop):
    background = Background(loop.deliver)
    seen = []
    background.start(lambda: "first", seen.append)

    started = background.start(lambda: "second", seen.append)

    assert started is False
    loop.run_next()
    assert seen == ["first"]


def test_the_view_is_told_when_a_job_ends_even_if_the_job_crashed(loop, capsys):
    background = Background(loop.deliver)
    told = []
    background.on_idle = lambda: told.append(True)
    seen = []

    def crash():
        raise RuntimeError("boom")

    background.start(crash, seen.append)
    loop.run_next()

    assert told == [True]
    assert seen == []  # nothing to hand over, and no longer busy
    assert background.busy is False
    assert "boom" in capsys.readouterr().err


# --- saving a Tile -------------------------------------------------------------------------


def make_launcher(tmp_path, loop):
    store = TilesStore(tmp_path / "tiles.json")
    store.first_run()
    config = Config()
    browser = Browser(config, default_data_dir(config), run=FakeRunner().run, sleep=lambda _: None)
    return LauncherModel(
        store.load(),
        browser,
        columns=3,
        editor=TileEditor(store),
        background=Background(loop.deliver),
    )


def names(model):
    return [tile["name"] for tile in model.tiles]


def test_saving_a_tile_ignores_input_until_it_is_done_then_shows_the_new_tile(tmp_path, loop):
    model = make_launcher(tmp_path, loop)
    model.click(model.add_index)  # the Add Tile dialog
    names_before = names(model)

    saved = model.submit_form("Jellyfin", "http://192.168.1.20:8096", "")

    assert saved is False  # not saved yet: the worker is still on it
    assert model.busy is True
    assert model.message == "Saving the Tile..."
    selected = model.selected
    model.press("Escape")  # ignored: the form cannot be cancelled half way
    model.press("Down")
    model.click(0)
    model.hover(1)
    assert model.dialog is not None and model.selected == selected
    assert model.message == "Saving the Tile..."
    assert names(model) == names_before

    loop.run_next()

    assert model.busy is False
    assert model.message == ""
    assert model.dialog is None
    assert names(model) == [*names_before, "Jellyfin"]
    assert model.tiles[model.selected]["name"] == "Jellyfin"


def test_a_second_save_is_ignored_while_the_first_is_running(tmp_path, loop):
    model = make_launcher(tmp_path, loop)
    model.click(model.add_index)
    model.submit_form("Jellyfin", "http://192.168.1.20:8096", "")

    model.submit_form("Plex", "http://192.168.1.21:32400", "")
    loop.run_next()

    assert names(model)[-1] == "Jellyfin"
    assert "Plex" not in names(model)


def test_a_rejected_form_comes_back_with_its_error_and_the_window_free_again(tmp_path, loop):
    model = make_launcher(tmp_path, loop)
    model.click(model.add_index)

    model.submit_form("Bad", "file:///x", "")
    loop.run_next()

    assert model.busy is False
    assert model.dialog is not None and "file:" in model.dialog.error
    assert model.message == ""


# --- connecting to Wi-Fi -------------------------------------------------------------------


def make_settings(loop, *, connect_error=None):
    fake = FakeRunner()
    fake.answer(LIST, stdout=" :Cafe:--:40\n")
    if connect_error:
        fake.answer(CONNECT, stderr=connect_error, returncode=4)
    model = SettingsModel(wifi=Wifi(run=fake.run), background=Background(loop.deliver))
    model.open()
    model.press("Down")
    model.press("Return")  # the Wi-Fi page
    return model, fake


def test_connecting_ignores_input_until_it_is_done_then_shows_the_result(loop):
    model, fake = make_settings(loop)

    model.press("Return")  # Cafe is an open network: connect at once

    assert model.busy is True
    assert model.message == "Connecting to Cafe..."
    model.press("Down")
    model.press("Escape")
    model.click(1)
    assert model.title == "Wi-Fi" and model.selected == 0
    assert model.message == "Connecting to Cafe..."

    loop.run_next()

    assert model.busy is False
    assert model.message == "Connected to Cafe."
    assert CONNECT in fake.calls


def test_a_failed_connect_shows_the_reason_when_it_returns(loop):
    model, _ = make_settings(loop, connect_error="Error: Connection activation failed.\n")

    model.press("Return")
    loop.run_next()

    assert model.busy is False
    assert "Connection activation failed" in model.message


def test_the_launcher_is_busy_while_its_settings_are(loop):
    model, _ = make_settings(loop)
    launcher = LauncherModel([], browser=None, settings=model)

    model.press("Return")

    assert launcher.busy is True
    loop.run_next()
    assert launcher.busy is False
