import json
import re
from typing import NamedTuple

from tvnook import runner
from tvnook.runner import ActionError, run_checked

PW_DUMP = ["pw-dump"]
DEFAULT_SINK = "@DEFAULT_AUDIO_SINK@"
STEP_PERCENT = 5

# `wpctl get-volume` prints "Volume: 0.50" or "Volume: 0.50 [MUTED]".
_VOLUME = re.compile(r"Volume:\s+([0-9]+(?:\.[0-9]+)?)\b")


class SoundError(ActionError):
    pass


class Output(NamedTuple):
    id: int
    name: str
    description: str
    is_default: bool


class Volume(NamedTuple):
    level: float | None
    muted: bool


class Sound:
    def __init__(self, *, run=runner.run):
        self._run = run

    def outputs(self):
        result = run_checked(
            self._run, PW_DUMP, SoundError, "Cannot read the sound outputs", timeout=10
        )
        try:
            objects = json.loads(result.stdout)
        except ValueError:
            return []
        if not isinstance(objects, list):
            return []
        default = _default_sink_name(objects)
        outputs = []
        for item in objects:
            output = _parse_output(item, default)
            if output is not None:
                outputs.append(output)
        return outputs

    def set_default(self, output_id):
        if not isinstance(output_id, int) or isinstance(output_id, bool) or output_id < 0:
            raise SoundError("That is not a sound output")
        self._wpctl("Cannot change the sound output", "set-default", str(output_id))

    def volume(self):
        result = self._wpctl("Cannot read the volume", "get-volume", DEFAULT_SINK)
        match = _VOLUME.match(result.stdout.strip())
        level = float(match.group(1)) if match else None
        return Volume(level, "[MUTED]" in result.stdout)

    def change_volume(self, direction):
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
    item = _dict(item)
    node_id = item.get("id")
    if not isinstance(node_id, int) or isinstance(node_id, bool):
        return None
    props = _dict(_dict(item.get("info")).get("props"))
    if props.get("media.class") != "Audio/Sink":
        return None
    name = _text(props.get("node.name"))
    if name is None:
        return None
    description = _text(props.get("node.description")) or _text(props.get("node.nick")) or name
    return Output(node_id, name, description, name == default)


# Live default first, then the one the viewer chose (it applies when that sink is present).
_DEFAULT_KEYS = ("default.audio.sink", "default.configured.audio.sink")


def _default_sink_name(objects):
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
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return _text(_dict(value).get("name"))
