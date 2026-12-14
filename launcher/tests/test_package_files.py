"""Tests for the files the `.deb` is made of, read as text (they run on plain Windows).

The real installing is tested in `test_package_install.py` (needs Linux and dpkg). These
check the promises that can be seen in the files themselves: Brave is a hard dependency,
the service is a dedicated unit and not getty autologin, nothing downloads anything, and the
one open TTY question is written once.
"""

import re
from pathlib import Path

REPO = Path(__file__).parent.parent.parent
PACKAGING = REPO / "packaging"


def control_fields():
    """The package's `control` file as a dict, continuation lines joined."""
    fields = {}
    key = None
    for line in (PACKAGING / "control").read_text(encoding="utf-8").splitlines():
        if line.startswith((" ", "\t")) and key:
            fields[key] += " " + line.strip()
        elif ":" in line:
            key, value = line.split(":", 1)
            fields[key] = value.strip()
    return fields


def depends():
    """The names in `Depends`, alternatives (`a | b`) kept together as one string."""
    entries = [entry.strip() for entry in control_fields()["Depends"].split(",")]
    return [re.sub(r"\s*\(.*?\)", "", entry) for entry in entries if entry]


def test_brave_is_a_hard_dependency_so_apt_and_dpkg_refuse_without_it():
    assert "brave-browser" in depends()
    assert "brave-browser" not in control_fields().get("Recommends", "")


def test_the_package_needs_what_the_session_runs():
    # foot (debug terminal), wpctl (WirePlumber), pw-dump, the GTK4 bindings, the Public Suffix
    # List package, seatd, sudo, polkit: all named by earlier tickets for this one to install.
    needed = {
        "sway",
        "seatd",
        "foot",
        "wireplumber",
        "python3-gi",
        "gir1.2-gtk-4.0",
        "python3-tldextract",
        "sudo",
    }

    assert needed <= set(depends())


def test_the_package_is_architecture_independent():
    assert control_fields()["Architecture"] == "all"


def test_conffiles_are_the_config_file_and_the_sway_config_only():
    lines = (PACKAGING / "conffiles").read_text(encoding="utf-8").split()

    assert lines == ["/etc/tv-nook/sway.conf", "/etc/tv-nook/tv-nook.conf"]


def unit_text():
    return (PACKAGING / "tv-nook.service").read_text(encoding="utf-8")


def test_the_service_is_a_dedicated_unit_that_starts_sway_with_the_shipped_config():
    text = unit_text()

    assert "ExecStart=/usr/bin/sway --config /etc/tv-nook/sway.conf" in text
    assert "agetty" not in text and "--autologin" not in text


def test_the_service_restarts_on_failure_and_waits_for_seatd():
    text = unit_text()

    assert "Restart=on-failure" in text
    assert re.search(r"^After=.*\bseatd\.service\b", text, re.MULTILINE)


def test_the_service_never_runs_as_root_even_without_the_generated_drop_in():
    assert re.search(r"^User=tv$", unit_text(), re.MULTILINE)


def test_the_service_starts_at_boot_without_a_graphical_target():
    # Ubuntu Server boots to multi-user.target.
    assert re.search(r"^WantedBy=multi-user\.target$", unit_text(), re.MULTILINE)


def package_scripts():
    names = ["tv-nook-install", "postinst", "prerm", "postrm", "build-deb.sh"]
    return {name: (PACKAGING / name).read_text(encoding="utf-8") for name in names}


def test_nothing_in_the_package_scripts_downloads_anything():
    # Installing never touches the network: no fetchers, no package managers, no pip.
    forbidden = re.compile(r"\b(curl|wget|apt|apt-get|aptitude|pip|pip3|git|nc)\b")

    for name, text in package_scripts().items():
        code = "\n".join(line.split("#")[0] for line in text.splitlines())
        assert not forbidden.search(code), name


def test_the_package_scripts_are_bash_with_unix_line_endings():
    for name in package_scripts():
        raw = (PACKAGING / name).read_bytes()
        assert raw.startswith(b"#!/bin/bash\n"), name
        assert b"\r" not in raw, name


def test_the_tty_in_lxc_question_is_one_todo_in_one_place():
    hits = []
    for folder in ("packaging", "config", "data", "launcher/tvnook"):
        for file in (REPO / folder).rglob("*"):
            if not file.is_file() or file.suffix in {".png", ".pyc"}:
                continue
            text = file.read_text(encoding="utf-8")
            hits += [file.relative_to(REPO).as_posix()] * text.count("TODO(tty in lxc)")

    assert hits == ["packaging/tv-nook-install"]
