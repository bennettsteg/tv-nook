"""Tests for Sound: the PipeWire dump and `wpctl` behind Settings.

Seam: the Sound class's public interface. A FakeRunner stands in for the subprocess
boundary: canned `pw-dump` JSON (tests/pipewire_dump.py) and canned `wpctl` replies go
in; what comes out is the list of outputs, the volume, and the exact argument lists
issued to the runner. No PipeWire is involved.
"""

import json

import pytest

from pipewire_dump import HDMI, PW_DUMP, SPEAKERS, dump, sink
from tvnook.fake_runner import FakeRunner
from tvnook.sound import Sound, SoundError


def make(text=None, *, returncode=0):
    fake = FakeRunner()
    if text is not None:
        fake.answer(PW_DUMP, stdout=text, returncode=returncode)
    return Sound(run=fake.run), fake


def test_outputs_are_listed_with_the_default_marked():
    text = dump(
        sink(50, HDMI, "HDMI / DisplayPort"),
        sink(51, SPEAKERS, "Built-in Audio Analog Stereo"),
        default=HDMI,
    )
    sound, fake = make(text)

    outputs = sound.outputs()

    assert [(o.id, o.description, o.is_default) for o in outputs] == [
        (50, "HDMI / DisplayPort", True),
        (51, "Built-in Audio Analog Stereo", False),
    ]
    assert fake.calls == [PW_DUMP]


def test_only_audio_sinks_are_outputs():
    text = dump(
        sink(50, HDMI, "HDMI / DisplayPort"),
        sink(60, "alsa_input.usb-mic", "Microphone", media_class="Audio/Source"),
        sink(61, "bluez_output.x", "Video thing", media_class="Video/Sink"),
        default=HDMI,
    )
    sound, _ = make(text)

    assert [o.id for o in sound.outputs()] == [50]


def test_the_configured_default_is_used_when_no_live_default_is_set():
    text = dump(sink(50, HDMI, "HDMI"), sink(51, SPEAKERS, "Speakers"), configured=SPEAKERS)
    sound, _ = make(text)

    assert [o.is_default for o in sound.outputs()] == [False, True]


def test_no_default_metadata_means_no_output_is_marked_default():
    text = json.dumps([sink(50, HDMI, "HDMI")])
    sound, _ = make(text)

    assert [o.is_default for o in sound.outputs()] == [False]


def test_an_output_without_a_description_falls_back_to_nick_then_name():
    nick = sink(50, HDMI)
    nick["info"]["props"]["node.nick"] = "TV"
    bare = sink(51, SPEAKERS)
    sound, _ = make(dump(nick, bare))

    assert [o.description for o in sound.outputs()] == ["TV", SPEAKERS]


@pytest.mark.parametrize(
    "odd",
    [
        None,
        42,
        "text",
        [],
        {},
        {"id": 7},
        {"id": 7, "info": None},
        {"id": 7, "info": {"props": None}},
        {"id": 7, "info": {"props": {"media.class": "Audio/Sink"}}},  # no node.name
        {"id": "seven", "info": {"props": {"media.class": "Audio/Sink", "node.name": "x"}}},
        {"id": True, "info": {"props": {"media.class": "Audio/Sink", "node.name": "x"}}},
        {"info": {"props": {"media.class": "Audio/Sink", "node.name": "x"}}},  # no id
        {"id": 7, "info": {"props": {"media.class": ["Audio/Sink"], "node.name": "x"}}},
        {"id": 7, "type": "PipeWire:Interface:Metadata", "metadata": "nonsense"},
        {"id": 7, "type": "PipeWire:Interface:Metadata", "metadata": [None, 3, {"key": 4}]},
        {
            "id": 7,
            "type": "PipeWire:Interface:Metadata",
            "metadata": [{"key": "default.audio.sink", "value": None}],
        },
    ],
)
def test_odd_objects_in_the_dump_are_skipped_not_fatal(odd):
    good = sink(50, HDMI, "HDMI")
    sound, _ = make(json.dumps([odd, good, odd]))

    assert [o.id for o in sound.outputs()] == [50]


def test_the_default_may_be_a_json_string_value():
    text = json.dumps(
        [
            sink(50, HDMI, "HDMI"),
            {
                "type": "PipeWire:Interface:Metadata",
                "metadata": [{"key": "default.audio.sink", "value": json.dumps({"name": HDMI})}],
            },
        ]
    )
    sound, _ = make(text)

    assert [o.is_default for o in sound.outputs()] == [True]


@pytest.mark.parametrize("text", ["", "not json", "{}", "null", '{"a": 1}', "42"])
def test_a_dump_that_is_not_a_list_gives_no_outputs(text):
    sound, _ = make(text)

    assert sound.outputs() == []


def test_a_failing_pw_dump_is_a_sound_error_for_the_viewer():
    sound, _ = make("", returncode=1)

    with pytest.raises(SoundError, match="sound"):
        sound.outputs()


def test_a_missing_pw_dump_is_a_sound_error_not_a_crash():
    from tvnook.runner import NOT_FOUND

    sound, _ = make("", returncode=NOT_FOUND)

    with pytest.raises(SoundError):
        sound.outputs()


SINK = "@DEFAULT_AUDIO_SINK@"
GET_VOLUME = ["wpctl", "get-volume", SINK]


def test_choosing_the_default_output_runs_wpctl_set_default_with_its_id():
    sound, fake = make()

    sound.set_default(51)

    assert fake.calls == [["wpctl", "set-default", "51"]]


@pytest.mark.parametrize("bad", ["51", "51; reboot", -1, True, None, 1.5])
def test_the_output_id_must_be_a_plain_non_negative_integer(bad):
    sound, fake = make()

    with pytest.raises(SoundError):
        sound.set_default(bad)

    assert fake.calls == []


def test_a_failing_wpctl_set_default_is_a_sound_error_with_its_message():
    sound, fake = make()
    fake.answer(["wpctl", "set-default", "51"], stderr="Node 51 not found\n", returncode=1)

    with pytest.raises(SoundError, match="Node 51 not found"):
        sound.set_default(51)


@pytest.mark.parametrize(
    ("said", "level", "muted"),
    [
        ("Volume: 0.50\n", 0.50, False),
        ("Volume: 0.35 [MUTED]\n", 0.35, True),
        ("Volume: 1.00\n", 1.0, False),
        ("Volume: 0.00 [MUTED]", 0.0, True),
    ],
)
def test_volume_reads_the_level_and_mute_from_wpctl_get_volume(said, level, muted):
    sound, fake = make()
    fake.answer(GET_VOLUME, stdout=said)

    volume = sound.volume()

    assert (volume.level, volume.muted) == (level, muted)
    assert fake.calls == [GET_VOLUME]


@pytest.mark.parametrize("said", ["", "garbage", "Volume: loud", "Volume: nan", "Volume: -1.0"])
def test_a_volume_line_that_cannot_be_read_gives_an_unknown_level(said):
    sound, fake = make()
    fake.answer(GET_VOLUME, stdout=said)

    assert sound.volume().level is None


def test_volume_with_no_default_output_is_a_sound_error():
    sound, fake = make()
    fake.answer(GET_VOLUME, stderr="Object '@DEFAULT_AUDIO_SINK@' not found", returncode=1)

    with pytest.raises(SoundError):
        sound.volume()


def test_volume_up_and_down_step_five_percent_and_never_go_over_full():
    sound, fake = make()

    sound.change_volume(+1)
    sound.change_volume(-1)

    assert fake.calls == [
        ["wpctl", "set-volume", "-l", "1.0", SINK, "5%+"],
        ["wpctl", "set-volume", "-l", "1.0", SINK, "5%-"],
    ]


def test_toggling_mute_runs_wpctl_set_mute_toggle():
    sound, fake = make()

    sound.toggle_mute()

    assert fake.calls == [["wpctl", "set-mute", SINK, "toggle"]]


def test_a_failing_volume_change_is_a_sound_error():
    sound, fake = make()
    fake.answer(["wpctl", "set-mute", SINK, "toggle"], returncode=1)

    with pytest.raises(SoundError):
        sound.toggle_mute()
