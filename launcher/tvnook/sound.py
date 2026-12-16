"""The sound outputs, volume and mute behind the Settings Sound page.

Outputs are read from the PipeWire dump (`pw-dump`); the default output, volume and mute are
changed with `wpctl`. The dump is parsed defensively: anything missing or odd is skipped.
"""

import json
import re
from typing import NamedTuple

from tvnook import runner
from tvnook.runner import ActionError, run_checked

PW_DUMP = ["pw-dump"]
DEFAULT_SINK = "@DEFAULT_AUDIO_SINK@"  # wpctl's name for the current default output
STEP_PERCENT = 5  # one volume step

# `wpctl get-volume` prints "Volume: 0.50" or "Volume: 0.50 [MUTED]".
_VOLUME = re.compile(r"Volume:\s+([0-9]+(?:\.[0-9]+)?)\b")


class SoundError(ActionError):
    """Sound could not be read or changed. The message is for the viewer."""


class Output(NamedTuple):
    id: int  # PipeWire's node id; what `wpctl set-default` takes
    name: str  # the stable node name, e.g. alsa_output.pci-0000_00_1f.3.hdmi-stereo
    description: str  # what the viewer sees, e.g. "HDMI / DisplayPort"
    is_default: bool


class Volume(NamedTuple):
    level: float | None  # 0.0 to 1.0 (can be higher); None when wpctl's line was unreadable
    muted: bool


class Sound:
    def __init__(self, *, run=runner.run):
        self._run = run

    def outputs(self):
        """The sound outputs in PipeWire's order. Raises SoundError if `pw-dump` fails."""
        result = run_checked(
            self._run, PW_DUMP, SoundError, "Cannot read the sound outputs", timeout=10
        )
        try:
            objects = json.loads(result.stdout)
        except ValueError:  # an unreadable dump means no outputs, not an error
            return []
        if not isinstance(objects, list):
            return []
        default = _default_sink_name(objects)  # to mark which output is the default
        outputs = []
        for item in objects:
            output = _parse_output(item, default)
            if output is not None:
                outputs.append(output)
        return outputs

    def set_default(self, output_id):
        """Make the output with PipeWire node id `output_id` the default one."""
        # An int node id only (bool is an int in Python, so it is refused explicitly).
        if not isinstance(output_id, int) or isinstance(output_id, bool) or output_id < 0:
            raise SoundError("That is not a sound output")
        self._wpctl("Cannot change the sound output", "set-default", str(output_id))

    def volume(self):
        """The default output's Volume (level 0.0 to 1.0, None if unreadable, and mute)."""
        result = self._wpctl("Cannot read the volume", "get-volume", DEFAULT_SINK)
        match = _VOLUME.match(result.stdout.strip())
        level = float(match.group(1)) if match else None  # None when the line was unreadable
        return Volume(level, "[MUTED]" in result.stdout)

    def change_volume(self, direction):
        """Raise (direction > 0) or lower (direction < 0) the volume by one step, capped at 100%."""
        sign = "+" if direction > 0 else "-"
        step = f"{STEP_PERCENT}%{sign}"
        self._wpctl("Cannot change the volume", "set-volume", "-l", "1.0", DEFAULT_SINK, step)

    def toggle_mute(self):
        self._wpctl("Cannot change mute", "set-mute", DEFAULT_SINK, "toggle")

    def _wpctl(self, what, *args):
        return run_checked(self._run, ["wpctl", *args], SoundError, what, timeout=10)


def _dict(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value if isinstance(value, str) and value else None


def _parse_output(item, default):
    """One Output from one dump object, or None if it is not a usable sound output."""
    item = _dict(item)
    node_id = item.get("id")
    if not isinstance(node_id, int) or isinstance(node_id, bool):
        return None
    props = _dict(_dict(item.get("info")).get("props"))
    if props.get("media.class") != "Audio/Sink":  # only playback outputs
        return None
    name = _text(props.get("node.name"))
    if name is None:
        return None
    description = _text(props.get("node.description")) or _text(props.get("node.nick")) or name
    return Output(node_id, name, description, name == default)


# Live default first, then the one the viewer chose (it applies when that sink is present).
_DEFAULT_KEYS = ("default.audio.sink", "default.configured.audio.sink")


def _default_sink_name(objects):
    """The node name of the default sink from the `default` metadata, or None."""
    found = {}
    for item in objects:
        item = _dict(item)
        entries = item.get("metadata")
        if item.get("type") != "PipeWire:Interface:Metadata" or not isinstance(entries, list):
            continue
        for entry in entries:
            entry = _dict(entry)
            if entry.get("key") in _DEFAULT_KEYS:
                name = _metadata_name(entry.get("value"))
                if name is not None:
                    found.setdefault(entry["key"], name)
    return next((found[key] for key in _DEFAULT_KEYS if key in found), None)


def _metadata_name(value):
    """The sink name inside a metadata value: {"name": ...}, or the same as a JSON string."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return _text(_dict(value).get("name"))
