"""Tests for the configuration file, read through `load_config(path)`.

Seam: a config file in a temporary folder -> a Config. The shipped file in
`config/` is also read, both from Python and from a real shell, to prove the two
readers agree.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tvnook.config import _SETTINGS, ConfigError, load_config

SHIPPED = Path(__file__).resolve().parent.parent.parent / "config" / "tv-nook.conf"


def write(tmp_path, text):
    path = tmp_path / "tv-nook.conf"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_missing_file_gives_the_defaults(tmp_path):
    config = load_config(tmp_path / "nope.conf")

    assert config.user == "tv"
    assert config.brave_extra_flags == []


def test_reads_every_setting(tmp_path):
    path = write(
        tmp_path,
        """
# a comment
TV_USER="kiosk"
TV_TTY=tty2
TV_HDMI_CARD=1
TV_HDMI_DEVICE=7
TV_REMOTE_VENDOR_ID="1a2b"
TV_REMOTE_PRODUCT_ID='3c4d'
TV_BRAVE_EXTRA_FLAGS="--enable-features=A,B --disable-gpu-vsync"
""",
    )

    config = load_config(path)

    assert config.user == "kiosk"
    assert config.tty == "tty2"
    assert config.hdmi_card == "1"
    assert config.hdmi_device == "7"
    assert config.remote_vendor_id == "1a2b"
    assert config.remote_product_id == "3c4d"
    assert config.brave_extra_flags == ["--enable-features=A,B", "--disable-gpu-vsync"]


def test_an_empty_tty_is_allowed_for_containers(tmp_path):
    assert load_config(write(tmp_path, 'TV_TTY=""\n')).tty == ""


@pytest.mark.parametrize(
    "line",
    [
        "this is not a setting",
        'TV_USER="a$HOME"',  # a shell would expand it, Python would not: refuse both
        "TV_USER=`whoami`",
        "TV_USER=Bad User",
        "TV_TTY=console",
        "TV_REMOTE_VENDOR_ID=xyz",
        "TV_HDMI_CARD=one",
    ],
)
def test_a_bad_line_is_refused_with_its_line_number(tmp_path, line):
    path = write(tmp_path, f"# fine\n{line}\n")

    with pytest.raises(ConfigError, match="line 2"):
        load_config(path)


def test_unknown_keys_are_ignored_so_newer_files_still_load(tmp_path):
    assert load_config(write(tmp_path, "TV_FUTURE=1\n")).user == "tv"


def test_the_shipped_file_loads_in_python():
    config = load_config(SHIPPED)

    assert config.user == "tv"
    assert config.tty.startswith("tty")


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")
def test_the_shipped_file_reads_the_same_in_a_shell():
    config = load_config(SHIPPED)
    script = '. "$1"; printf "%s|%s|%s|%s" "$TV_USER" "$TV_TTY" "$TV_HDMI_CARD" "$TV_HDMI_DEVICE"'

    out = subprocess.run(
        ["sh", "-c", script, "sh", SHIPPED.as_posix()], capture_output=True, text=True, check=True
    ).stdout

    assert out == f"{config.user}|{config.tty}|{config.hdmi_card}|{config.hdmi_device}"


def test_the_shell_scripts_check_every_setting_with_the_same_pattern_as_config_py():
    # tv-nook-install, tv-nook-setup-hardware and tv-nook-setup-container re-check the values they
    # use in bash; this keeps those patterns and the ones in config.py from drifting apart.
    root = SHIPPED.parent.parent
    check = re.compile(r'\[\[ "\$\{(TV_[A-Z_]+)\}" =~ \^(.*)\$ \]\]')
    seen = 0

    for script in (
        "packaging/tv-nook-install",
        "packaging/tv-nook-setup-hardware",
        "container/tv-nook-setup-container",
    ):
        text = (root / script).read_text(encoding="utf-8")
        for key, pattern in check.findall(text):
            seen += 1
            assert pattern == _SETTINGS[key][1].pattern, (script, key)

    assert seen >= 6  # TV_USER and TV_TTY, then TV_USER and the four hardware settings
