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
    return json.dumps([*objects, metadata(default, configured)])
