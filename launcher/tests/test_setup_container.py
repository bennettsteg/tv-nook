"""The container setup command, run for real in a scratch folder.

`container/tv-nook-setup-container` is a bash script that only a container (a Proxmox LXC)
needs: the /run/udev mount in /etc/fstab and the printed Proxmox host lines. Like the hardware
command it is run with a scratch folder as DPKG_ROOT and stand-in commands first on PATH (see
`setup_machine.py`). Needs bash (Linux, WSL, Git Bash); skipped where there is none. The sound
output is tested in `test_setup_hardware.py`.
"""

import re
import shutil

import pytest

from setup_machine import FSTAB, REPO, Machine

SCRIPT = REPO / "container" / "tv-nook-setup-container"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path, SCRIPT)


# --- Applying -----------------------------------------------------------------------------


def test_in_a_container_it_adds_the_udev_mount_to_fstab_and_mounts_it(machine):
    result = machine.run()

    assert result.returncode == 0, result.stdout + result.stderr
    fstab = machine.read("etc/fstab")
    assert fstab.startswith(FSTAB)  # the owner's own lines are left alone
    assert fstab.count("/mnt/host-udev /run/udev none bind,ro,nofail 0 0") == 1
    assert any("bind,ro" in call and "/mnt/host-udev" in call for call in machine.calls_to("mount"))


def test_on_a_machine_that_is_not_a_container_it_does_nothing(machine):
    machine.write_state("virt", "none\n")

    result = machine.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert "not a container" in result.stdout
    assert machine.read("etc/fstab") == FSTAB
    assert machine.calls_to("mount") == []


def test_it_does_not_touch_the_sound_setup(machine):
    machine.run()

    assert not machine.exists("home/tv/.config")
    assert machine.calls_to("amixer") == []
    assert machine.calls_to("alsactl") == []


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


def test_undo_takes_back_the_fstab_block_and_the_mount(machine):
    machine.run()

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.read("etc/fstab") == FSTAB
    assert machine.calls_to("umount") != []


def test_undo_without_a_previous_run_is_harmless(machine):
    before = machine.listing()

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.listing() == before
    assert machine.calls_to("umount") == []


def test_undo_needs_no_tv_user(machine):
    machine.run()
    machine.write_state("passwd", "")

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.read("etc/fstab") == FSTAB


def test_apply_after_undo_works_again(machine):
    machine.run()
    machine.run("--undo")

    machine.run()

    assert machine.read("etc/fstab").count("/run/udev") == 1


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


@pytest.mark.parametrize(
    "args",
    [
        ["--card", "zero"],
        ["--device", "3; reboot"],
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


def test_a_fstab_block_written_by_the_first_version_is_recognised_not_doubled(machine):
    # The block was first written by tv-nook-setup-hardware: its markers must keep matching.
    old_block = (
        "# BEGIN tv-nook hardware setup (written by tv-nook-setup-hardware; --undo removes it)\n"
        "/mnt/host-udev /run/udev none bind,ro,nofail 0 0\n"
        "# END tv-nook hardware setup\n"
    )
    machine.write("etc/fstab", FSTAB + old_block)

    machine.run()

    assert machine.read("etc/fstab") == FSTAB + old_block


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
