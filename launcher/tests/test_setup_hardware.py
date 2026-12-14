"""The hardware setup command, run for real in a scratch folder.

`packaging/tv-nook-setup-hardware` is a bash script, so the seam is its command line: run it
with a scratch folder as DPKG_ROOT (every file it writes lands there) and stand-in commands
first on PATH (`mount`, `amixer`, `alsactl`, `getent` ...) that only write to a log. The tests
then look at the files it left and the commands it issued. Needs bash (Linux, WSL, Git Bash);
skipped where there is none.
"""

import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "packaging" / "tv-nook-setup-hardware"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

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
    """A scratch root plus stand-in commands, and a way to run the setup command in it."""

    def __init__(self, tmp_path):
        self.root = tmp_path / "root"
        self.bin = tmp_path / "bin"
        self.state = tmp_path / "state"
        self.log = tmp_path / "calls.log"
        for folder in (self.bin, self.state, self.root / "etc/tv-nook", self.root / "home/tv"):
            folder.mkdir(parents=True)
        (self.root / "var/lib/alsa").mkdir(parents=True)
        (self.root / "mnt/host-udev").mkdir(parents=True)
        (self.root / "usr/share/tv-nook").mkdir(parents=True)
        shutil.copytree(REPO / "data" / "proxmox", self.root / "usr/share/tv-nook/proxmox")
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
            ["bash", "-c", command, "--", posix(self.bin), posix(SCRIPT), *args],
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


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


SINK = "home/tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf"


# --- Applying -----------------------------------------------------------------------------


def test_in_a_container_it_adds_the_udev_mount_to_fstab_and_mounts_it(machine):
    result = machine.run()

    assert result.returncode == 0, result.stdout + result.stderr
    fstab = machine.read("etc/fstab")
    assert fstab.startswith(FSTAB)  # the owner's own lines are left alone
    assert fstab.count("/mnt/host-udev /run/udev none bind,ro,nofail 0 0") == 1
    assert any("bind,ro" in call and "/mnt/host-udev" in call for call in machine.calls_to("mount"))


def test_it_defines_the_hdmi_sound_output_for_the_configured_card_and_device(machine):
    machine.run()

    sink = machine.read(SINK)
    assert 'api.alsa.path          = "hw:0,3"' in sink
    assert 'media.class            = "Audio/Sink"' in sink


def test_it_unmutes_the_hdmi_controls_sets_the_level_and_stores_it(machine):
    machine.run()

    amixer = machine.calls_to("amixer")
    assert "amixer -c 0 -q sset IEC958,0 unmute" in amixer
    assert "amixer -c 0 -q sset IEC958,1 unmute" in amixer
    assert "amixer -c 0 -q sset Master,0 100% unmute" in amixer
    assert "amixer -c 0 -q sset PCM,0 100% unmute" in amixer
    assert not any("Speaker" in call for call in amixer)  # other controls are not touched
    assert "alsactl store 0" in machine.calls()


def test_it_keeps_a_copy_of_the_old_alsa_state_before_changing_it(machine):
    machine.run()

    assert machine.read("var/lib/tv-nook/hardware-setup/asound.state.before") == ASOUND_STATE


def test_on_bare_metal_it_leaves_fstab_and_mounts_alone_but_still_sets_up_sound(machine):
    machine.write_state("virt", "none\n")

    result = machine.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.read("etc/fstab") == FSTAB
    assert machine.calls_to("mount") == []
    assert machine.exists(SINK)


def test_the_volume_option_sets_the_level(machine):
    machine.run("--volume", "70")

    assert "amixer -c 0 -q sset Master,0 70% unmute" in machine.calls()


# --- Rerunning ----------------------------------------------------------------------------


def test_running_it_twice_changes_no_file_and_mounts_nothing_twice(machine):
    machine.run()
    first = machine.listing()
    mounts = machine.calls_to("mount")

    second = machine.run()

    assert second.returncode == 0, second.stdout + second.stderr
    assert machine.listing() == first
    assert machine.calls_to("mount") == mounts
    assert "already" in second.stdout


# --- Undoing ------------------------------------------------------------------------------


def test_undo_takes_back_the_fstab_block_the_mount_the_sound_output_and_the_alsa_state(machine):
    machine.run()
    machine.write("var/lib/alsa/asound.state", "changed by the setup\n")  # what alsactl stored

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.read("etc/fstab") == FSTAB
    assert machine.calls_to("umount") != []
    assert not machine.exists(SINK)
    assert machine.read("var/lib/alsa/asound.state") == ASOUND_STATE
    assert "alsactl restore 0" in machine.calls()


def test_undo_without_a_previous_run_is_harmless(machine):
    before = machine.listing()

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.listing() == before
    assert machine.calls_to("umount") == []


def test_undo_still_takes_back_fstab_and_mount_when_the_user_is_gone(machine):
    machine.run()
    machine.write_state("passwd", "")

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.read("etc/fstab") == FSTAB
    assert "warning" in result.stderr


def test_apply_after_undo_works_again(machine):
    machine.run()
    machine.run("--undo")

    machine.run()

    assert machine.read("etc/fstab").count("/run/udev") == 1
    assert machine.exists(SINK)


# --- Overriding the card and device -------------------------------------------------------


def test_the_config_file_chooses_the_card_and_device_when_no_option_is_given(machine):
    machine.set_config(TV_HDMI_CARD="1", TV_HDMI_DEVICE="7")
    machine.write_state("amixer-1", AMIXER_CARD0)

    machine.run()

    assert '"hw:1,7"' in machine.read(SINK)
    assert "alsactl store 1" in machine.calls()


def test_the_options_beat_the_config_file(machine):
    machine.set_config(TV_HDMI_CARD="1", TV_HDMI_DEVICE="7")

    machine.run("--card", "0", "--device", "9")

    assert '"hw:0,9"' in machine.read(SINK)
    assert "alsactl store 0" in machine.calls()


def test_changing_the_device_and_rerunning_rewrites_the_sound_output(machine):
    machine.run()

    machine.run("--device", "8")

    assert '"hw:0,8"' in machine.read(SINK)
    assert "hw:0,3" not in machine.read(SINK)


# --- Problems -----------------------------------------------------------------------------


def test_without_the_host_share_it_warns_but_still_writes_the_fstab_block(machine):
    shutil.rmtree(machine.root / "mnt/host-udev")

    result = machine.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert "/mnt/host-udev" in result.stderr
    assert "warning" in result.stderr
    assert machine.calls_to("mount") == []
    assert "/run/udev" in machine.read("etc/fstab")

    (machine.root / "mnt/host-udev").mkdir()
    machine.run()  # once the host shares it, a rerun mounts it
    assert machine.calls_to("mount") != []


def test_an_unreadable_sound_card_is_a_warning_not_a_failure(machine):
    result = machine.run("--card", "5")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "warning" in result.stderr
    assert not any(call.startswith("alsactl store") for call in machine.calls())


def test_a_user_missing_from_the_hardware_groups_is_reported(machine):
    machine.write_state("user-groups", "tv audio\n")

    result = machine.run()

    assert "video" in result.stderr and "render" in result.stderr and "input" in result.stderr


@pytest.mark.parametrize(
    "args",
    [
        ["--card", "zero"],
        ["--device", "3; reboot"],
        ["--volume", "101"],
        ["--udev-source", "/mnt/../etc"],
        ["--udev-source", "relative/path"],
        ["--udev-source", "/run/udev"],
        ["--host-id-offset", "-5"],
        ["--host-id-offset", "1e5"],
        ["--surprise"],
    ],
)
def test_bad_options_are_refused_before_anything_changes(machine, args):
    before = machine.listing()

    result = machine.run(*args)

    assert result.returncode != 0
    assert machine.listing() == before
    assert machine.calls_to("mount") == []


def test_a_missing_tv_user_is_refused_with_a_clear_message(machine):
    machine.write_state("passwd", "")

    result = machine.run()

    assert result.returncode != 0
    assert "install the tv-nook package first" in result.stderr
    assert machine.read("etc/fstab") == FSTAB


def test_a_half_written_fstab_block_is_refused_not_guessed_at(machine):
    half = (
        FSTAB
        + "# BEGIN tv-nook hardware setup (written by tv-nook-setup-hardware; --undo removes it)\n"
    )
    machine.write("etc/fstab", half)

    result = machine.run()

    assert result.returncode != 0
    assert machine.read("etc/fstab") == half


def test_the_udev_source_is_changeable(machine):
    (machine.root / "srv/udev").mkdir(parents=True)

    machine.run("--udev-source", "/srv/udev")

    assert "/srv/udev /run/udev none bind,ro,nofail 0 0" in machine.read("etc/fstab")


# --- The Proxmox host lines ---------------------------------------------------------------


def test_proxmox_lines_use_the_group_ids_found_in_the_container(machine):
    result = machine.run("--proxmox")

    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert "dev0: /dev/dri/card0,gid=44" in out
    assert "dev1: /dev/dri/renderD128,gid=108" in out
    assert "dev2: /dev/snd/controlC0,gid=29" in out
    assert "dev3: /dev/snd/pcmC0D3p,gid=29" in out
    assert re.search(r"@[A-Z_]+_(GID|CARD|DEVICE|SOURCE|ID)@", out) is None  # all filled in
    assert machine.calls_to("mount") == []  # printing changes nothing


def test_other_group_ids_give_other_lines_so_none_are_hardcoded(machine):
    machine.write_state("group", "audio:x:5:\nvideo:x:6:\nrender:x:7:\ninput:x:8:\n")

    out = machine.run("--proxmox").stdout

    assert "card0,gid=6" in out and "renderD128,gid=7" in out and "controlC0,gid=5" in out
    assert 'GROUP="100008"' in out  # the host's id for the container's gid 8


def test_the_host_id_offset_is_changeable_for_a_custom_idmap(machine):
    out = machine.run("--proxmox", "--host-id-offset", "200000").stdout

    assert 'GROUP="200106"' in out  # container input gid 106 + the offset
    assert 'GROUP="100106"' not in out


def test_proxmox_lines_follow_the_card_device_and_remote_ids(machine):
    machine.set_config(TV_REMOTE_VENDOR_ID="1a2b", TV_REMOTE_PRODUCT_ID="3c4d")

    out = machine.run("--proxmox", "--card", "1", "--device", "8").stdout

    assert "pcmC1D8p" in out and "controlC1" in out
    assert 'ATTRS{idVendor}=="1a2b", ATTRS{idProduct}=="3c4d"' in out
    assert "lxc.mount.entry: /run/udev mnt/host-udev none bind,ro" in out


def test_empty_remote_ids_show_xxxx_and_a_warning(machine):
    result = machine.run("--proxmox")

    assert 'idVendor}=="XXXX"' in result.stdout
    assert "TV_REMOTE_VENDOR_ID" in result.stderr


def test_a_missing_group_stops_the_proxmox_output_with_a_clear_message(machine):
    machine.write_state("group", "audio:x:29:\nvideo:x:44:\ninput:x:106:\n")

    result = machine.run("--proxmox")

    assert result.returncode != 0
    assert "no 'render' group" in result.stderr
