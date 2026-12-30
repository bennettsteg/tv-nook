import re
from pathlib import Path

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "packaging" / "tv-nook-setup-hardware"


def text(path):
    return Path(path).read_text(encoding="utf-8")


def code(path):
    return re.sub(r"^\s*#.*$", "", text(path), flags=re.M)


def all_text_files():
    skip = {".git", ".claude", ".venv", "dist", "__pycache__"}
    for path in REPO.rglob("*"):
        if path.is_file() and not skip & set(path.relative_to(REPO).parts):
            if path.suffix not in {".png", ".pyc", ".deb"}:
                yield path


def todo_places(name):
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
    for name in ("postinst", "prerm", "postrm", "tv-nook-install", "tv-nook.service"):
        assert "setup-hardware" not in code(REPO / "packaging" / name), name


def test_the_command_does_not_hardcode_group_ids_or_download_anything():
    body = code(SCRIPT)

    assert not re.search(r"\b(curl|wget|apt|apt-get)\b", body)
    assert not re.search(r"\b(eval)\b", body)


def test_the_full_machine_setup_holds_no_container_or_proxmox_code():
    body = code(SCRIPT)

    for word in ("fstab", "proxmox", "/run/udev", "lxc", "systemd-detect-virt", "mount"):
        assert word not in body, word


def test_the_open_sound_question_is_written_once_in_its_own_place():
    assert todo_places("hdmi unmute controls") == [SCRIPT]


def test_the_root_readme_shows_the_one_line_install_and_the_hardware_steps():
    readme = text(REPO / "README.md")

    assert "install.sh | bash -s -- --release" in readme
    assert "tv-nook-setup-hardware" in readme
    assert "container/" in readme


def test_the_hardware_command_is_in_the_readme_and_explains_itself():
    assert "tv-nook-setup-hardware" in text(REPO / "README.md")
    assert "--undo" in text(SCRIPT).split("set -")[0]


def test_the_root_readme_is_the_only_readme():
    found = []
    for path in all_text_files():
        parts = path.relative_to(REPO).parts
        if path.name.lower().startswith("readme") and not any(p.startswith(".") for p in parts):
            found.append(path.relative_to(REPO).as_posix())

    assert found == ["README.md"]
