"""A scratch machine for the shell setup commands (shared by the two test files).

`Machine(tmp_path, script)` builds a scratch folder used as DPKG_ROOT (every file the command
writes lands there) plus stand-in commands (`mount`, `amixer`, `alsactl`, `getent` ...) that
only write to a log, and runs the given script in it. Used by `test_setup_hardware.py` (the
full-machine setup) and `test_setup_container.py` (the container-only setup).
"""

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

REPO = Path(__file__).parent.parent.parent

FSTAB = "UUID=abc / ext4 defaults 0 1\n/swapfile none swap sw 0 0\n"
ASOUND_STATE = (
    "state.HDA {\n\tcontrol.1 { iface MIXER name 'IEC958 Playback Switch' value false }\n}\n"
)
AMIXER_CARD0 = textwrap.dedent(
    """\
    Simple mixer control 'Master',0
    Simple mixer control 'IEC958',0
    Simple mixer control 'IEC958',1
    Simple mixer control 'Speaker',0
    Simple mixer control 'PCM',0
    """
)
PASSWD = "tv:x:1000:1000:TV Nook:/home/tv:/bin/bash\n"
GROUPS_DB = "audio:x:29:tv\nvideo:x:44:tv\nrender:x:108:tv\ninput:x:106:tv\n"


def posix(path):
    """A path in the form bash wants (Git Bash on Windows needs /c/... instead of C:/...)."""
    text = Path(path).as_posix()
    if os.name == "nt" and len(text) > 1 and text[1] == ":":
        return "/" + text[0].lower() + text[2:]
    return text


STAND_INS = {
    # getent passwd|group NAME: answers from the scratch folder's little databases.
    "getent": 'grep -m1 "^$2:" "$STATE/$1" || exit 2',
    # id -nG USER: the groups the user is in; anything else is the real id.
    "id": 'if [ "$1" = "-nG" ]; then cat "$STATE/user-groups"; else exec /usr/bin/id "$@"; fi',
    "systemd-detect-virt": (
        'if [ "$(cat "$STATE/virt")" = none ]; then echo none; exit 1; fi; cat "$STATE/virt"'
    ),
    "mountpoint": 'test -e "$STATE/mounted"',
    "mount": 'touch "$STATE/mounted"',
    "umount": 'rm -f "$STATE/mounted"',
    # amixer -c N scontrols prints the card's controls; sset only gets logged.
    "amixer": 'if [ "$3" = scontrols ]; then cat "$STATE/amixer-$2" || exit 1; fi',
    "alsactl": "true",
    "chown": "true",
    "systemctl": "true",
}


class Machine:
    """A scratch root plus stand-in commands, and a way to run a setup command in it."""

    def __init__(self, tmp_path, script):
        self.script = script
        self.root = tmp_path / "root"
        self.bin = tmp_path / "bin"
        self.state = tmp_path / "state"
        self.log = tmp_path / "calls.log"
        for folder in (self.bin, self.state, self.root / "etc/tv-nook", self.root / "home/tv"):
            folder.mkdir(parents=True)
        (self.root / "var/lib/alsa").mkdir(parents=True)
        (self.root / "mnt/host-udev").mkdir(parents=True)
        (self.root / "usr/share/tv-nook").mkdir(parents=True)
        shutil.copytree(
            REPO / "container" / "proxmox", self.root / "usr/share/tv-nook/container/proxmox"
        )
        self.log.write_text("", encoding="utf-8")
        for name, body in STAND_INS.items():
            script = self.bin / name
            script.write_bytes(f'#!/bin/bash\necho "{name} $*" >> "$LOG"\n{body}\n'.encode())
            script.chmod(0o755)
        self.write_state("passwd", PASSWD)
        self.write_state("group", GROUPS_DB)
        self.write_state("user-groups", "tv audio video render input\n")
        self.write_state("virt", "lxc\n")
        self.write_state("amixer-0", AMIXER_CARD0)
        self.write("etc/fstab", FSTAB)
        self.write("var/lib/alsa/asound.state", ASOUND_STATE)
        self.set_config()

    def write_state(self, name, text):
        (self.state / name).write_bytes(text.encode())

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def read(self, relative):
        return (self.root / relative).read_bytes().decode()

    def exists(self, relative):
        return (self.root / relative).exists()

    def set_config(self, **values):
        lines = {"TV_USER": "tv", "TV_HDMI_CARD": "0", "TV_HDMI_DEVICE": "3"}
        lines.update(values)
        self.write("etc/tv-nook/tv-nook.conf", "".join(f'{k}="{v}"\n' for k, v in lines.items()))

    def run(self, *args):
        env = dict(os.environ)
        env.update(DPKG_ROOT=posix(self.root), STATE=posix(self.state), LOG=posix(self.log))
        command = 'PATH="$1:$PATH"; shift; exec bash "$@"'
        return subprocess.run(
            ["bash", "-c", command, "--", posix(self.bin), posix(self.script), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def calls_to(self, name):
        return [line for line in self.calls() if line.startswith(name + " ")]

    def listing(self):
        """Every file under the root with its content: equal listings mean nothing changed."""
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in sorted(self.root.rglob("*"))
            if path.is_file()
        }
