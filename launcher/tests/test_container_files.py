"""The container-only files, read as text (they run on plain Windows).

Everything that only a container needs lives in `container/`: the container setup command and the
Proxmox host examples. The behaviour of the command is in `test_setup_container.py`. These check
what can be seen in the files: the examples hardcode no group id, the package ships the command
and the examples but never runs it, the command downloads nothing and holds no sound code, the
container questions are written once, and nothing container-only is left outside `container/`.
"""

import re
from pathlib import Path

from test_hardware_files import code, text, todo_places

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "container" / "tv-nook-setup-container"
EXAMPLES = REPO / "container" / "proxmox"


def test_the_proxmox_examples_hardcode_no_group_id():
    lxc = text(EXAMPLES / "lxc.conf.example")
    rules = text(EXAMPLES / "99-tv-nook-remote.rules.example")

    gids = re.findall(r"gid=(\S+)", lxc)
    assert gids and all(re.fullmatch(r"@[A-Z]+_GID@", gid) for gid in gids)
    assert re.search(r'GROUP="@HOST_INPUT_GID@"', rules)


def test_the_examples_cover_the_host_side_the_spec_lists():
    lxc = text(EXAMPLES / "lxc.conf.example")
    rules = text(EXAMPLES / "99-tv-nook-remote.rules.example")

    assert re.search(r"^dev\d+: /dev/dri/", lxc, re.M)  # device lines
    assert re.search(r"^dev\d+: /dev/snd/", lxc, re.M)
    assert re.search(r"^lxc\.cgroup2\.devices\.allow: ", lxc, re.M)
    assert re.search(r"^lxc.mount.entry: /dev/input ", lxc, re.M)  # /dev/input mount
    assert re.search(r"^lxc.mount.entry: /run/udev ", lxc, re.M)  # /run/udev mount
    assert 'SUBSYSTEM=="input"' in rules and "idVendor" in rules  # udev rule for the remote


def test_the_package_ships_the_container_command_and_the_examples():
    build = text(REPO / "packaging" / "build-deb.sh")

    assert "put 0755 container/tv-nook-setup-container /usr/sbin/tv-nook-setup-container" in build
    assert "container/proxmox/${name}" in build
    assert "/usr/share/tv-nook/container/proxmox/" in build


def test_no_package_script_ever_runs_the_container_setup():
    # An upgrade must never touch fstab.
    for name in ("postinst", "prerm", "postrm", "tv-nook-install", "tv-nook.service"):
        assert "setup-container" not in code(REPO / "packaging" / name), name


def test_the_command_does_not_hardcode_group_ids_or_download_anything():
    body = code(SCRIPT)

    assert "getent group" in body
    assert not re.search(r"\b(curl|wget|apt|apt-get)\b", body)
    assert not re.search(r"\b(eval)\b", body)


def test_the_container_setup_holds_no_sound_code():
    # The sound output is not container-specific: it lives in packaging/tv-nook-setup-hardware.
    body = code(SCRIPT)

    for word in ("amixer", "alsactl", "pipewire", "asound"):
        assert word not in body, word


def test_each_container_question_is_written_once_in_its_own_place():
    assert todo_places("udev mount in lxc") == [SCRIPT]
    assert todo_places("remote input access") == [EXAMPLES / "99-tv-nook-remote.rules.example"]


def test_nothing_container_only_is_left_outside_the_container_folder():
    assert not (REPO / "data" / "proxmox").exists()
    assert not list((REPO / "packaging").glob("*proxmox*"))
    assert not list((REPO / "packaging").glob("*container*"))


def test_the_container_command_explains_itself_and_the_checklist_is_in_place():
    header = text(SCRIPT).split("set -")[0]

    assert (REPO / "container" / "checklist-container.md").is_file()
    assert not list((REPO / "container").rglob("README*"))
    assert "container/proxmox/" in header and "--proxmox" in header
    assert "container/" in text(REPO / "README.md")
    assert "CONTAINER ONLY" in text(REPO / "packaging" / "tv-nook-install")
