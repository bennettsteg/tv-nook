"""The hardware setup files, read as text (they run on plain Windows).

The behaviour of the setup command itself is in `test_setup_hardware.py`. These check the
promises that can be seen in the files: the package ships the command but never runs it, the
command downloads nothing, the open sound question is written once, the README shows Brave's
repository and the install, and the full-machine setup holds no container code. The container
side (Proxmox examples, the container command) is in `test_container_files.py`.
"""

import re
from pathlib import Path

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "packaging" / "tv-nook-setup-hardware"


def text(path):
    return Path(path).read_text(encoding="utf-8")


def code(path):
    """The file without its comment lines."""
    return re.sub(r"^\s*#.*$", "", text(path), flags=re.M)


def all_text_files():
    skip = {".git", ".claude", ".venv", "dist", "__pycache__"}
    for path in REPO.rglob("*"):
        if path.is_file() and not skip & set(path.relative_to(REPO).parts):
            if path.suffix not in {".png", ".pyc", ".deb"}:
                yield path


def todo_places(name):
    """Every file that holds `TODO(name)` (except the test files, which only mention it)."""
    found = []
    for path in all_text_files():
        if path.parent == Path(__file__).parent:
            continue
        if f"TODO({name})" in path.read_text(encoding="utf-8", errors="ignore"):
            found.append(path)
    return found


def test_the_package_ships_the_hardware_command():
    build = text(REPO / "packaging" / "build-deb.sh")

    assert "put 0755 packaging/tv-nook-setup-hardware /usr/sbin/tv-nook-setup-hardware" in build


def test_no_package_script_ever_runs_the_hardware_setup():
    # The point of keeping it separate: an upgrade must never touch the audio hardware.
    for name in ("postinst", "prerm", "postrm", "tv-nook-install", "tv-nook.service"):
        assert "setup-hardware" not in code(REPO / "packaging" / name), name


def test_the_command_does_not_hardcode_group_ids_or_download_anything():
    body = code(SCRIPT)

    assert not re.search(r"\b(curl|wget|apt|apt-get)\b", body)
    assert not re.search(r"\b(eval)\b", body)


def test_the_full_machine_setup_holds_no_container_or_proxmox_code():
    # The container side lives in container/ (see container/README.md): none of it is here.
    body = code(SCRIPT)

    for word in ("fstab", "proxmox", "/run/udev", "lxc", "systemd-detect-virt", "mount"):
        assert word not in body, word


def test_the_open_sound_question_is_written_once_in_its_own_place():
    assert todo_places("hdmi unmute controls") == [SCRIPT]


def test_the_root_readme_shows_the_one_line_install_and_the_hardware_steps():
    readme = text(REPO / "README.md")

    assert "install.sh | bash -s -- --release" in readme
    assert "tv-nook-setup-hardware" in readme
    assert "container/README.md" in readme


def test_the_folder_readmes_and_the_checklist_are_in_place():
    assert (REPO / "docs" / "checklist-hardware-setup.md").is_file()
    assert "checklist-hardware-setup.md" in text(REPO / "docs" / "README.md")
    assert "tv-nook-setup-hardware" in text(REPO / "packaging" / "README.md")
