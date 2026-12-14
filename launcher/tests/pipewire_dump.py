"""A canned `pw-dump` listing for the Sound tests.

`pw-dump` prints one JSON array holding every PipeWire object: devices, nodes, ports,
links and metadata. Only the parts the code reads are filled in here.

    dump(sink(50, HDMI, "HDMI / DisplayPort"), default=HDMI)
"""

import json

PW_DUMP = ["pw-dump"]

HDMI = "alsa_output.pci-0000_00_1f.3.hdmi-stereo"
SPEAKERS = "alsa_output.pci-0000_00_1f.3.analog-stereo"


def sink(node_id, name, description=None, *, media_class="Audio/Sink"):
    props = {"node.name": name, "media.class": media_class}
    if description is not None:
        props["node.description"] = description
    return {"id": node_id, "type": "PipeWire:Interface:Node", "info": {"props": props}}


def _entry(key, name):
    return {"subject": 0, "key": key, "type": "Spa:String:JSON", "value": {"name": name}}


def metadata(default=None, configured=None):
    """The `default` metadata object, which says which sink is the default one."""
    entries = []
    if default is not None:
        entries.append(_entry("default.audio.sink", default))
    if configured is not None:
        entries.append(_entry("default.configured.audio.sink", configured))
    return {
        "id": 40,
        "type": "PipeWire:Interface:Metadata",
        "props": {"metadata.name": "default"},
        "metadata": entries,
    }


def dump(*objects, default=None, configured=None):
    """The text `pw-dump` would print for `objects`, plus the default-sink metadata."""
    return json.dumps([*objects, metadata(default, configured)])
