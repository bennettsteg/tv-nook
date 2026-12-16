"""The hardware setup command, run for real in a scratch folder.

`packaging/tv-nook-setup-hardware` is a bash script (the HDMI sound output, the same on a mini PC,
a virtual machine and a container), so the seam is its command line: run it with a scratch folder
as DPKG_ROOT and stand-in commands first on PATH (see `setup_machine.py`). The tests then look
at the files it left and the commands it issued. Needs bash (Linux, WSL, Git Bash); skipped where
there is none. The container-only command is tested in `test_setup_container.py`.
"""

import shutil

import pytest

from setup_machine import AMIXER_CARD0, ASOUND_STATE, FSTAB, REPO, Machine

SCRIPT = REPO / "packaging" / "tv-nook-setup-hardware"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path, SCRIPT)


SINK = "home/tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf"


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


def test_the_volume_option_sets_the_level(machine):
    machine.run("--volume", "70")

    assert "amixer -c 0 -q sset Master,0 70% unmute" in machine.calls()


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


def test_an_unreadable_sound_card_is_a_warning_not_a_failure(machine):
    result = machine.run("--card", "5")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "warning" in result.stderr
    assert not any(call.startswith("alsactl store") for call in machine.calls())


def test_a_user_missing_from_the_hardware_groups_is_reported(machine):
    machine.write_state("user-groups", "tv audio\n")

    result = machine.run()

    assert "video" in result.stderr and "render" in result.stderr and "input" in result.stderr


def test_a_missing_tv_user_is_refused_with_a_clear_message(machine):
    machine.write_state("passwd", "")

    result = machine.run()

    assert result.returncode != 0
    assert "install the tv-nook package first" in result.stderr
    assert machine.read("etc/fstab") == FSTAB


def test_it_does_not_touch_fstab_or_mount_anything_in_any_environment(machine):
    for virt in ("lxc\n", "none\n"):
        machine.write_state("virt", virt)

        result = machine.run()

        assert result.returncode == 0, result.stdout + result.stderr
        assert machine.read("etc/fstab") == FSTAB
        assert machine.calls_to("mount") == []
        assert machine.exists(SINK)


def test_running_it_twice_changes_no_file(machine):
    machine.run()
    first = machine.listing()

    second = machine.run()

    assert second.returncode == 0, second.stdout + second.stderr
    assert machine.listing() == first
    assert "already" in second.stdout


def test_undo_takes_back_the_sound_output_and_the_alsa_state(machine):
    machine.run()
    machine.write("var/lib/alsa/asound.state", "changed by the setup\n")  # what alsactl stored

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not machine.exists(SINK)
    assert machine.read("var/lib/alsa/asound.state") == ASOUND_STATE
    assert "alsactl restore 0" in machine.calls()


def test_undo_without_a_previous_run_is_harmless(machine):
    before = machine.listing()

    result = machine.run("--undo")

    assert result.returncode == 0, result.stdout + result.stderr
    assert machine.listing() == before


def test_apply_after_undo_works_again(machine):
    machine.run()
    machine.run("--undo")

    machine.run()

    assert machine.exists(SINK)


@pytest.mark.parametrize(
    "args",
    [
        ["--card", "zero"],
        ["--device", "3; reboot"],
        ["--volume", "101"],
        ["--proxmox"],  # that is the container command now
        ["--surprise"],
    ],
)
def test_bad_options_are_refused_before_anything_changes(machine, args):
    before = machine.listing()

    result = machine.run(*args)

    assert result.returncode != 0
    assert machine.listing() == before
