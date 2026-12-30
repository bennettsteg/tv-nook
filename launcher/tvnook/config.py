import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path("/etc/tv-nook/tv-nook.conf")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    user: str = "tv"
    tty: str = "tty1"
    hdmi_card: str = "0"
    hdmi_device: str = "3"
    remote_vendor_id: str = ""
    remote_product_id: str = ""
    brave_extra_flags: list = field(default_factory=list)


_SETTINGS = {
    "TV_USER": ("user", re.compile(r"[a-z_][a-z0-9_-]{0,31}")),
    "TV_TTY": ("tty", re.compile(r"(tty[0-9]{1,2})?")),
    "TV_HDMI_CARD": ("hdmi_card", re.compile(r"[0-9]{1,2}")),
    "TV_HDMI_DEVICE": ("hdmi_device", re.compile(r"[0-9]{1,2}")),
    "TV_REMOTE_VENDOR_ID": ("remote_vendor_id", re.compile(r"([0-9a-fA-F]{4})?")),
    "TV_REMOTE_PRODUCT_ID": ("remote_product_id", re.compile(r"([0-9a-fA-F]{4})?")),
    "TV_BRAVE_EXTRA_FLAGS": ("brave_extra_flags", re.compile(r"[^\n]*")),
}

_LINE = re.compile(r"""^([A-Z][A-Z0-9_]*)=(?:"([^"]*)"|'([^']*)'|(\S*))\s*$""")
_FORBIDDEN = re.compile(r"""[$`"'\\]""")


def load_config(path=DEFAULT_PATH):
    path = Path(path)
    if not path.exists():
        return Config()
    values = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _LINE.match(line)
        if not match:
            raise ConfigError(f"{path}: line {number} is not KEY=value")
        key = match.group(1)
        value = next(group for group in match.groups()[1:] if group is not None)
        if _FORBIDDEN.search(value):
            raise ConfigError(
                f"{path}: line {number}: $, backticks, quotes and backslashes "
                "are not allowed inside a value"
            )
        if key not in _SETTINGS:
            continue
        field_name, pattern = _SETTINGS[key]
        if not pattern.fullmatch(value):
            raise ConfigError(f"{path}: line {number}: {key} has an invalid value")
        values[field_name] = value.split() if field_name == "brave_extra_flags" else value
    return Config(**values)
