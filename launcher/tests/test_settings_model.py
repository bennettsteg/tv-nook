"""Tests for the Settings pages' logic: what shows, what each key does.

Seam: the SettingsModel's public interface. Key names go in (the same names GTK
reports: "Up", "Return", ...); what comes out is the title, the rows (label and
value text), the selection, the message line, whether Settings is still open, and
the exact `wpctl` argument lists issued through a FakeRunner with canned PipeWire
output. No GTK and no PipeWire are involved.
"""

import pytest

from pipewire_dump import HDMI, PW_DUMP, SPEAKERS, dump, sink
from tvnook.fake_runner import FakeRunner
from tvnook.settings_model import SettingsModel
from tvnook.sound import Sound
from tvnook.update import Outcome, UpdateError

SINK = "@DEFAULT_AUDIO_SINK@"
GET_VOLUME = ["wpctl", "get-volume", SINK]
TWO_OUTPUTS = dump(
    sink(50, HDMI, "HDMI / DisplayPort"),
    sink(51, SPEAKERS, "Built-in Speakers"),
    default=HDMI,
)


def make(*, volume="Volume: 0.50\n", outputs=TWO_OUTPUTS):
    # `volume` and `outputs` may be lists: replies are played in order, one per read.
    fake = FakeRunner()
    for text in [outputs] if isinstance(outputs, str) else outputs:
        fake.answer(PW_DUMP, stdout=text)
    for text in [volume] if isinstance(volume, str) else volume:
        fake.answer(GET_VOLUME, stdout=text)
    model = SettingsModel(Sound(run=fake.run))
    model.open()
    return model, fake


def labels(model):
    return [row.label for row in model.rows]


def values(model):
    return {row.label: row.value for row in model.rows}


def press(model, *keys):
    for key in keys:
        model.press(key)


def to_sound(model):
    press(model, "Return")  # the menu's only choice


def test_settings_opens_on_a_menu_with_sound_and_back():
    model, fake = make()

    assert model.is_open
    assert model.title == "Settings"
    assert labels(model) == ["Sound", "Back"]
    assert model.selected == 0
    assert fake.calls == []  # nothing is read until Sound is opened


def test_the_sound_page_lists_volume_mute_every_output_and_back():
    model, fake = make()

    to_sound(model)

    assert model.title == "Sound"
    assert labels(model) == [
        "Volume",
        "Mute",
        "HDMI / DisplayPort",
        "Built-in Speakers",
        "Back",
    ]
    assert values(model) == {
        "Volume": "50%",
        "Mute": "Off",
        "HDMI / DisplayPort": "Default",
        "Built-in Speakers": "",
        "Back": "",
    }
    assert sorted(fake.calls) == sorted([PW_DUMP, GET_VOLUME])  # each read once, any order


def test_a_muted_default_output_shows_mute_on():
    model, _ = make(volume="Volume: 0.30 [MUTED]\n")

    to_sound(model)

    assert values(model)["Mute"] == "On"
    assert values(model)["Volume"] == "30%"


def test_the_selection_moves_with_up_and_down_and_stops_at_the_edges():
    model, _ = make()
    to_sound(model)

    press(model, "Up")
    assert model.selected == 0
    press(model, "Down", "Down", "Down")
    assert model.selected == 3
    press(model, "Down", "Down", "Down", "Down")
    assert model.selected == 4  # Back, the last row
    press(model, "Up")
    assert model.selected == 3


def test_right_and_left_on_the_volume_row_raise_and_lower_the_volume():
    model, fake = make()
    to_sound(model)
    fake.calls.clear()

    press(model, "Right")
    press(model, "Left")

    assert [c for c in fake.calls if c[:2] == ["wpctl", "set-volume"]] == [
        ["wpctl", "set-volume", "-l", "1.0", SINK, "5%+"],
        ["wpctl", "set-volume", "-l", "1.0", SINK, "5%-"],
    ]


def test_the_volume_row_shows_the_new_level_after_a_change():
    model, _ = make(volume=["Volume: 0.50\n", "Volume: 0.55\n"])
    to_sound(model)

    press(model, "Right")

    assert values(model)["Volume"] == "55%"


def test_left_and_right_do_nothing_on_other_rows():
    model, fake = make()
    to_sound(model)
    press(model, "Down", "Down")  # on an output
    fake.calls.clear()

    press(model, "Left", "Right")

    assert fake.calls == []


def test_enter_on_the_mute_row_toggles_mute_and_shows_it():
    model, fake = make(volume=["Volume: 0.50\n", "Volume: 0.50 [MUTED]\n"])
    to_sound(model)
    press(model, "Down")

    press(model, "Return")

    assert ["wpctl", "set-mute", SINK, "toggle"] in fake.calls
    assert values(model)["Mute"] == "On"


def test_enter_on_an_output_makes_it_the_default():
    speakers_default = dump(
        sink(50, HDMI, "HDMI / DisplayPort"),
        sink(51, SPEAKERS, "Built-in Speakers"),
        default=SPEAKERS,
    )
    model, fake = make(outputs=[TWO_OUTPUTS, speakers_default])
    to_sound(model)
    press(model, "Down", "Down", "Down")  # Built-in Speakers

    press(model, "Return")

    assert ["wpctl", "set-default", "51"] in fake.calls
    assert values(model)["Built-in Speakers"] == "Default"
    assert values(model)["HDMI / DisplayPort"] == ""
    assert model.selected == 3  # the highlight stays where it was


def test_a_failing_command_shows_a_message_that_the_next_key_clears():
    model, fake = make()
    to_sound(model)
    press(model, "Down")
    fake.answer(["wpctl", "set-mute", SINK, "toggle"], stderr="no server\n", returncode=1)

    press(model, "Return")
    assert "no server" in model.message
    assert model.is_open

    press(model, "Up")
    assert model.message == ""


def test_pipewire_not_running_shows_a_message_not_a_crash():
    fake = FakeRunner()
    fake.answer(PW_DUMP, stderr="Host is down\n", returncode=1)
    fake.answer(GET_VOLUME, stderr="Host is down\n", returncode=1)
    model = SettingsModel(Sound(run=fake.run))
    model.open()

    to_sound(model)

    assert "Host is down" in model.message
    assert labels(model)[-1] == "Back"  # there is still a way out
    assert values(model)["Volume"] == "unknown"


def test_an_unreadable_volume_line_shows_unknown():
    model, _ = make(volume="garbage")

    to_sound(model)

    assert values(model)["Volume"] == "unknown"


def test_a_machine_with_no_outputs_still_shows_the_page():
    model, _ = make(outputs="[]")

    to_sound(model)

    assert labels(model) == ["Volume", "Mute", "Back"]


def test_escape_goes_back_from_the_page_then_closes_settings():
    model, _ = make()
    to_sound(model)

    press(model, "Escape")
    assert model.is_open
    assert model.title == "Settings"

    press(model, "Escape")
    assert not model.is_open


def test_the_back_row_does_the_same_as_escape():
    model, _ = make()
    to_sound(model)
    press(model, "Down", "Down", "Down", "Down", "Return")
    assert model.title == "Settings"

    press(model, "Down", "Return")  # menu: Sound, Back
    assert not model.is_open


def test_going_back_to_the_menu_puts_the_highlight_on_sound():
    model, _ = make()
    to_sound(model)
    press(model, "Down", "Down")

    press(model, "Escape")

    assert model.selected == 0


def test_reopening_settings_starts_at_the_menu_again():
    model, _ = make()
    to_sound(model)
    press(model, "Escape", "Escape")

    model.open()

    assert model.is_open
    assert model.title == "Settings"
    assert model.message == ""


def test_keys_that_do_nothing_change_nothing_and_run_nothing():
    model, fake = make()
    to_sound(model)
    fake.calls.clear()

    press(model, "Home", "Tab", "a", "F2", "")

    assert fake.calls == []
    assert model.selected == 0
    assert model.is_open


def test_a_click_activates_the_row_and_hover_only_selects_it():
    model, fake = make()
    to_sound(model)
    fake.calls.clear()

    model.hover(3)
    assert model.selected == 3
    assert fake.calls == []

    model.click(3)
    assert ["wpctl", "set-default", "51"] in fake.calls


@pytest.mark.parametrize("index", [-1, 99])
def test_hover_and_click_outside_the_rows_are_ignored(index):
    model, fake = make()
    to_sound(model)
    fake.calls.clear()

    model.hover(index)
    model.click(index)

    assert model.selected == 0
    assert fake.calls == []


# --- following the system volume while the Sound page is open --------------------------
# The remote's volume keys run `wpctl` straight from Sway, so the page can fall behind the
# system. The window's timer reads the volume on a worker thread (`read_volume`) and hands it
# back on the main loop (`show_volume`); both are plain calls here.


def test_only_the_sound_page_wants_its_volume_followed():
    model, _ = make()
    assert not model.on_sound_page

    to_sound(model)
    assert model.on_sound_page

    press(model, "Escape")
    assert not model.on_sound_page


def test_the_page_follows_a_volume_changed_outside_settings():
    model, _ = make(volume=["Volume: 0.50\n", "Volume: 0.70 [MUTED]\n"])
    to_sound(model)

    reading = model.read_volume()
    changed = model.show_volume(reading, model.sound_generation)

    assert changed
    assert values(model)["Volume"] == "70%"
    assert values(model)["Mute"] == "On"


def test_an_unchanged_volume_changes_nothing():
    model, _ = make()
    to_sound(model)

    assert not model.show_volume(model.read_volume(), model.sound_generation)


def test_following_the_volume_keeps_the_highlight_on_its_row():
    model, _ = make(volume=["Volume: 0.50\n", "Volume: 0.70\n"])
    to_sound(model)
    press(model, "Down", "Down")

    model.show_volume(model.read_volume(), model.sound_generation)

    assert model.selected == 2


def test_a_reading_that_arrives_after_leaving_the_sound_page_is_dropped():
    model, _ = make(volume=["Volume: 0.50\n", "Volume: 0.70\n"])
    to_sound(model)
    reading = model.read_volume()
    generation = model.sound_generation

    press(model, "Escape")

    assert not model.show_volume(reading, generation)
    assert labels(model) == ["Sound", "Back"]  # still the menu, not redrawn as Sound


def test_a_reading_older_than_a_change_made_on_the_page_is_dropped():
    model, _ = make(volume=["Volume: 0.50\n", "Volume: 0.50\n", "Volume: 0.55\n"])
    to_sound(model)
    reading = model.read_volume()  # taken before the key press ...
    generation = model.sound_generation

    press(model, "Right")  # ... which changes the volume and re-reads it: 55%

    assert not model.show_volume(reading, generation)
    assert values(model)["Volume"] == "55%"


def test_a_failed_volume_read_is_ignored_without_a_message():
    fake = FakeRunner()
    fake.answer(PW_DUMP, stdout=TWO_OUTPUTS)
    fake.answer(GET_VOLUME, stdout="Volume: 0.50\n")  # opening the page
    fake.answer(GET_VOLUME, stderr="no server\n", returncode=1)  # then PipeWire goes away
    model = SettingsModel(Sound(run=fake.run))
    model.open()
    to_sound(model)

    reading = model.read_volume()

    assert reading is None
    assert not model.show_volume(reading, model.sound_generation)
    assert model.message == ""
    assert values(model)["Volume"] == "50%"


# --- the Update row -----------------------------------------------------------------------
# One row on the menu, then the same "Are you sure?" step as Power (the highlight starts on "No").
# The update itself runs on the background worker (a download and an install take minutes).


class FakeUpdate:
    """Stands in for update.Update: answers with an Outcome, or raises, and counts the runs."""

    def __init__(self, outcome=None, error=None):
        self.outcome = outcome or Outcome(updated=False, version="0.1.3")
        self.error = error
        self.runs = 0

    def run(self):
        self.runs += 1
        if self.error:
            raise UpdateError(self.error)
        return self.outcome


def make_update(**kwargs):
    update = FakeUpdate(**kwargs)
    model = SettingsModel(Sound(run=FakeRunner().run), update=update)
    model.open()
    return model, update


def test_the_menu_offers_update_only_when_there_is_an_updater():
    model, _ = make_update()

    assert labels(model) == ["Sound", "Update", "Back"]
    assert labels(make()[0]) == ["Sound", "Back"]


def test_update_asks_are_you_sure_first_with_no_highlighted_and_runs_nothing():
    model, update = make_update()

    press(model, "Down", "Return")

    assert model.title == "Are you sure?"
    assert labels(model) == ["No, go back", "Yes, update"]
    assert model.selected == 0
    assert update.runs == 0


def test_no_goes_back_to_the_menu_without_updating():
    model, update = make_update()
    press(model, "Down", "Return")

    press(model, "Return")  # the highlighted "No, go back"

    assert model.title == "Settings"
    assert update.runs == 0


def test_escape_on_the_question_goes_back_without_updating():
    model, update = make_update()
    press(model, "Down", "Return")

    press(model, "Escape")

    assert model.title == "Settings"
    assert update.runs == 0


def test_yes_updates_and_says_there_is_nothing_new_when_already_latest():
    model, update = make_update(outcome=Outcome(updated=False, version="0.1.3"))
    press(model, "Down", "Return", "Down", "Return")

    assert update.runs == 1
    assert model.title == "Settings"
    assert model.message == "TV Nook is up to date (0.1.3)."


def test_yes_reports_the_new_version_after_an_install():
    model, _ = make_update(outcome=Outcome(updated=True, version="0.1.4"))
    press(model, "Down", "Return", "Down", "Return")

    assert model.message == "Updated to 0.1.4."


def test_a_failed_update_shows_why_on_the_menu():
    model, _ = make_update(error="Cannot download the latest release: no route")
    press(model, "Down", "Return", "Down", "Return")

    assert model.title == "Settings"
    assert model.message == "Cannot download the latest release: no route"


class Deferred:
    """A background worker that holds the job until the test lets it finish."""

    def __init__(self):
        self.busy = False
        self.job = None

    def start(self, work, done):
        self.busy = True
        self.job = (work, done)
        return True

    def finish(self):
        work, done = self.job
        self.busy = False
        done(work())


def test_while_updating_the_menu_says_so_and_ignores_keys_until_it_ends():
    update = FakeUpdate(outcome=Outcome(updated=False, version="0.1.3"))
    worker = Deferred()
    model = SettingsModel(Sound(run=FakeRunner().run), update=update, background=worker)
    model.open()

    press(model, "Down", "Return", "Down", "Return")

    assert model.message.startswith("Updating TV Nook")
    assert update.runs == 0  # not run on the main loop; the worker has it
    press(model, "Up", "Return")  # busy: nothing moves, nothing opens
    assert model.selected == 1 and model.title == "Settings"

    worker.finish()

    assert update.runs == 1
    assert model.message == "TV Nook is up to date (0.1.3)."
