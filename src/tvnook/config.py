"""Reads the one TV Nook configuration file (`/etc/tv-nook/tv-nook.conf`).

The file is plain `KEY=value` lines, which is also valid shell, so shell scripts
and the systemd service can simply `source` it while Python parses it here. To
keep the two readers in agreement, a value may not contain `$`, a backtick or a
quote inside it (a shell would act on those, this parser would not).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path("/etc/tv-nook/tv-nook.conf")


class ConfigError(ValueError):
    """The config file has a line we refuse to read. The message names the line."""


@dataclass(frozen=True)
class Config:
    user: str = "tv"
    tty: str = "tty1"  # empty: no TTY (unprivileged container)
    hdmi_card: str = "0"
    hdmi_device: str = "3"
    remote_vendor_id: str = ""
    remote_product_id: str = ""
    brave_extra_flags: list = field(default_factory=list)


# key -> (Config field, pattern the value must match). Everything is checked
# because the same values end up in unit files, udev rules and command lines.
_SETTINGS = {
    "TV_USER": ("user", re.compile(r"[a-z_][a-z0-9_-]{0,31}")),
    "TV_TTY": ("tty", re.compile(r"(tty[0-9]{1,2})?")),
    "TV_HDMI_CARD": ("hdmi_card", re.compile(r"[0-9]{1,2}")),
    "TV_HDMI_DEVICE": ("hdmi_device", re.compile(r"[0-9]{1,2}")),
    "TV_REMOTE_VENDOR_ID": ("remote_vendor_id", re.compile(r"([0-9a-fA-F]{4})?")),
    "TV_REMOTE_PRODUCT_ID": ("remote_product_id", re.compile(r"([0-9a-fA-F]{4})?")),
    "TV_BRAVE_EXTRA_FLAGS": ("brave_extra_flags", re.compile(r"[^\n]*")),
}

# KEY=value, KEY="value" or KEY='value'. Quotes are optional and never nested.
_LINE = re.compile(r"""^([A-Z][A-Z0-9_]*)=(?:"([^"]*)"|'([^']*)'|(\S*))\s*$""")
_FORBIDDEN = re.compile(r"""[$`"'\\]""")


def load_config(path=DEFAULT_PATH):
    """Read the file at `path`. A missing file gives the defaults."""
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
            continue  # a newer file read by older code: ignore what we do not know
        field_name, pattern = _SETTINGS[key]
        if not pattern.fullmatch(value):
            raise ConfigError(f"{path}: line {number}: {key} has an invalid value")
        values[field_name] = value.split() if field_name == "brave_extra_flags" else value
    return Config(**values)
