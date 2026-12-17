"""Tests for the files the package will install for the Policy helper.

We cannot run sudo or visudo on plain Windows, so these read the shipped files and
check the promises the ticket makes about them.
"""

import re
from pathlib import Path

from tvnook.paths import HELPER_FILE, UPDATE_FILE

REPO = Path(__file__).parent.parent.parent


def sudoers_rules():
    text = (REPO / "data" / "sudoers" / "tv-nook").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def test_sudoers_allows_the_tv_user_to_run_exactly_the_two_helpers_and_nothing_else():
    # The Policy helper (ADR-0003) and the update helper (ADR-0004). A third root command is
    # a new decision: it needs its own ADR and this list changed on purpose.
    rules = sudoers_rules()

    assert rules == [
        f'tv ALL=(root) NOPASSWD: {HELPER_FILE} ""',
        f'tv ALL=(root) NOPASSWD: {UPDATE_FILE} ""',
    ]


def test_every_sudoers_rule_pins_its_helper_to_no_arguments():
    # In sudoers a command with no arguments listed allows ANY arguments; an empty ""
    # allows none. The helpers refuse arguments too, but the rule should not allow them.
    for rule in sudoers_rules():
        assert rule.endswith(' ""')


def polkit_rule_code():
    """The polkit rule with its // comments removed, so only what polkit runs is left."""
    text = (REPO / "data" / "polkit" / "50-tv-nook.rules").read_text(encoding="utf-8")
    return "\n".join(line.split("//")[0] for line in text.splitlines())


def test_the_polkit_rule_allows_exactly_reboot_and_poweroff_in_every_variant():
    actions = set(re.findall(r"""["'](org\.[A-Za-z0-9_.-]+)["']""", polkit_rule_code()))

    # Every variant of the two actions: with another session open logind asks for the
    # -multiple-sessions one, with a shutdown lock held for the -ignore-inhibit one.
    assert actions == {
        f"org.freedesktop.login1.{what}{variant}"
        for what in ("reboot", "power-off")
        for variant in ("", "-multiple-sessions", "-ignore-inhibit")
    }


def test_the_polkit_rule_only_applies_to_the_tv_user_and_only_ever_says_yes():
    code = polkit_rule_code()

    assert re.findall(r"""subject\.user\s*==\s*["']([^"']+)["']""", code) == ["tv"]
    assert re.findall(r"polkit\.Result\.\w+", code) == ["polkit.Result.YES"]
    assert code.count("addRule") == 1


def test_the_helper_scripts_run_python_in_isolated_mode():
    # -I ignores PYTHON* environment variables and the user's site folder, so the
    # caller cannot slip code into a program that runs as root.
    for name in ("tv-nook-policy-helper", "tv-nook-update"):
        text = (REPO / "launcher" / "scripts" / name).read_text(encoding="utf-8")

        assert text.splitlines()[0] == "#!/usr/bin/python3 -I", name


def test_the_update_helper_is_installed_where_the_sudoers_rule_names_it():
    build = (REPO / "packaging" / "build-deb.sh").read_text(encoding="utf-8")

    assert f"put 0755 launcher/scripts/tv-nook-update {UPDATE_FILE}" in build
