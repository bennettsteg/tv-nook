"""The hardware setup files, read as text (they run on plain Windows).

The behaviour of the setup command itself is in `test_setup_hardware.py`. These check the
promises that can be seen in the files: the Proxmox examples hardcode no group id, the package
ships the command and the examples but never runs the command, each open hardware question is
written once, and the README shows Brave's repository and the install.
"""

import re
from pathlib import Path

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "packaging" / "tv-nook-setup-hardware"
EXAMPLES = REPO / "data" / "proxmox"


def text(path):
    return Path(path).read_text(encoding="utf-8")


def all_text_files():
    skip = {".git", ".claude", ".venv", "dist", "__pycache__"}
    for path in REPO.rglob("*"):
        if path.is_file() and not skip & set(path.relative_to(REPO).parts):
            if path.suffix not in {".png", ".pyc", ".deb"}:
                yield path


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
    assert re.search(r"^lxc\.cgroup2\.devices\.allow: ", lxc, re.M)  # cgroup allow
    assert re.search(r"^lxc\.mount\.entry: /dev/input ", lxc, re.M)  # /dev/input mount
    assert re.search(r"^lxc\.mount\.entry: /run/udev ", lxc, re.M)  # /run/udev mount
    assert 'SUBSYSTEM=="input"' in rules and "idVendor" in rules  # udev rule for the remote


def test_the_package_ships_the_command_and_the_examples():
    build = text(REPO / "packaging" / "build-deb.sh")

    assert "put 0755 packaging/tv-nook-setup-hardware /usr/sbin/tv-nook-setup-hardware" in build
    assert "data/proxmox/${name}" in build and "/usr/share/tv-nook/proxmox/" in build


def test_no_package_script_ever_runs_the_hardware_setup():
    # The point of keeping it separate: an upgrade must never touch fstab or the audio hardware.
    for name in ("postinst", "prerm", "postrm", "tv-nook-install", "tv-nook.service"):
        assert "setup-hardware" not in re.sub(
            r"^\s*#.*$", "", text(REPO / "packaging" / name), flags=re.M
        ), name


def test_the_command_does_not_hardcode_group_ids_or_download_anything():
    code = re.sub(r"^\s*#.*$", "", text(SCRIPT), flags=re.M)

    assert "getent group" in code
    assert not re.search(r"\b(curl|wget|apt|apt-get)\b", code)
    assert not re.search(r"\b(eval)\b", code)


def test_each_open_hardware_question_is_written_once_in_its_own_place():
    questions = {
        "TODO(udev mount in lxc)": SCRIPT,
        "TODO(hdmi unmute controls)": SCRIPT,
        "TODO(remote input access)": EXAMPLES / "99-tv-nook-remote.rules.example",
    }
    found = {}
    for path in all_text_files():
        if path == Path(__file__):
            continue
        for match in re.findall(
            r"TODO\(([^)]*)\)", path.read_text(encoding="utf-8", errors="ignore")
        ):
            found.setdefault(match, []).append(path)

    for question, place in questions.items():
        assert found.get(question[5:-1]) == [place], question


def test_the_root_readme_shows_brave_s_repository_the_install_and_the_hardware_steps():
    readme = text(REPO / "README.md")

    # (The repository's address itself is deliberately not written in a test: another test
    # allows it only in install.sh.)
    assert "signed-by=/usr/share/keyrings/" in readme and "| sudo tee /etc/apt/" in readme
    assert "apt update" in readme
    assert "sudo apt install ./tv-nook_" in readme
    assert "tv-nook-setup-hardware" in readme
    assert "data/proxmox/README.md" in readme


def test_the_folder_readmes_and_the_checklist_are_in_place():
    assert (REPO / "docs" / "checklist-hardware-setup.md").is_file()
    assert "checklist-hardware-setup.md" in text(REPO / "docs" / "README.md")
    assert "proxmox/" in text(REPO / "data" / "README.md")
    assert (EXAMPLES / "README.md").is_file()
    assert "tv-nook-setup-hardware" in text(REPO / "packaging" / "README.md")
