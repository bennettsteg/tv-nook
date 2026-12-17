"""Tests for the shipped Sway config (`config/sway.conf`).

We cannot run Sway on plain Windows, so the seam is the file itself: it is read the way
Sway reads it (one command per line, `set $name value` variables expanded, comments and
blank lines ignored) and the tests check the promises the ticket makes about the session.
Whether Sway really does what the lines say is checked on the real machine (dev/sway-test.sh runs
the real config headless in Docker).
"""

import re
from pathlib import Path

from tvnook.paths import RESPAWN_FILE
from tvnook.sway import DEBUG_TERMINAL_APP_ID

REPO = Path(__file__).parent.parent.parent
SWAY_CONF = REPO / "config" / "sway.conf"


def commands():
    """The config's commands, one string per line, with variables already expanded."""
    variables = {}
    result = []
    for raw in SWAY_CONF.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # Longest names first so `$home_cmd` is not clobbered by a shorter `$home`.
        for name in sorted(variables, key=len, reverse=True):
            line = line.replace(name, variables[name])
        match = re.fullmatch(r"set (\$\w+) (.+)", line)
        if match:
            variables[match.group(1)] = match.group(2)
        else:
            result.append(line)
    return result


def bindings():
    """{key combination: command} for every `bindsym` line (flags such as --locked dropped)."""
    found = {}
    for line in commands():
        if line.startswith("bindsym "):
            words = line.split()[1:]
            while words[0].startswith("--"):  # flags such as --locked come before the key
                words = words[1:]
            found[words[0]] = " ".join(words[1:])
    return found


# --- windows and cursor ---------------------------------------------------


def test_every_window_is_forced_fullscreen_wayland_and_xwayland():
    assert 'for_window [app_id=".*"] fullscreen enable' in commands()
    assert 'for_window [class=".*"] fullscreen enable' in commands()


def test_no_window_ever_gets_a_title_bar_or_a_border():
    found = commands()

    # Sway's default is a blue title bar and frame; these keep them off even if the
    # fullscreen rules above do not match a window.
    assert "default_border none" in found
    assert "default_floating_border none" in found


def test_the_idle_cursor_hides_after_a_few_seconds_on_every_seat():
    (rule,) = [c for c in commands() if " hide_cursor " in c]

    match = re.fullmatch(r"seat \* hide_cursor (\d+)", rule)
    assert match, rule
    assert 1000 <= int(match.group(1)) <= 10000


# --- hotkeys --------------------------------------------------------------


def test_home_is_xf86homepage_with_super_escape_as_fallback_and_both_run_the_home_command():
    keys = bindings()

    assert keys["XF86HomePage"] == "exec python3 -m tvnook.home"
    # Sway has no name "Super" for a modifier; Mod4 is the Super (logo) key.
    assert keys["Mod4+Escape"] == "exec python3 -m tvnook.home"


def test_the_home_command_is_written_once_so_the_two_keys_cannot_drift_apart():
    text = SWAY_CONF.read_text(encoding="utf-8")

    assert text.count("tvnook.home") == 1


def test_plain_home_key_is_never_bound_because_it_breaks_text_editing():
    plain = [key for key in bindings() if key.split("+")[-1].lower() in ("home", "end")]

    assert plain == []


def test_close_runs_the_close_command_and_the_debug_terminal_has_its_own_key():
    keys = bindings()

    assert keys["Mod4+q"] == "exec python3 -m tvnook.close"
    assert keys["Mod4+Return"] == "exec foot --app-id tv-nook-debug"


def test_volume_up_down_and_mute_go_to_the_default_sound_output():
    keys = bindings()

    sink = "@DEFAULT_AUDIO_SINK@"
    assert keys["XF86AudioRaiseVolume"] == f"exec wpctl set-volume -l 1.0 {sink} 5%+"
    assert keys["XF86AudioLowerVolume"] == f"exec wpctl set-volume {sink} 5%-"
    assert keys["XF86AudioMute"] == f"exec wpctl set-mute {sink} toggle"


def test_alt_left_is_left_unbound_so_it_reaches_the_app_as_the_browsers_back_key():
    # A binding here would swallow the key; with shortcut inhibition off, an unbound key
    # goes straight to the focused window, which is what "go back inside an App" needs.
    assert not [key for key in bindings() if key.lower() in ("mod1+left", "alt+left")]


def test_bindings_use_the_key_names_not_key_codes():
    # Which codes the remote sends is an open hardware question (see the TODO in the file).
    assert not [key for key in bindings() if "code:" in key]


# --- keys must not be stolen by web pages ---------------------------------


def test_the_shortcuts_inhibitor_is_disabled_for_all_seats():
    assert "seat * shortcuts_inhibitor disable" in commands()


# --- what the session starts ----------------------------------------------


def test_the_launcher_starts_through_the_respawn_loop():
    assert f"exec {RESPAWN_FILE} python3 -m tvnook.launcher" in commands()


def test_the_one_app_watcher_starts_through_the_respawn_loop_too():
    assert f"exec {RESPAWN_FILE} python3 -m tvnook.sway" in commands()


def test_the_remote_is_set_up_from_the_config_file_whenever_sway_starts_or_reloads():
    assert "exec_always python3 -m tvnook.remote" in commands()


def test_the_debug_terminal_uses_the_app_id_the_watcher_leaves_alone():
    (terminal,) = [c for c in bindings().values() if "foot" in c]

    assert terminal == f"exec foot --app-id {DEBUG_TERMINAL_APP_ID}"


def test_the_respawn_script_is_where_the_config_says_it_is_installed():
    # The config names the installed path; the packaging ticket copies this file there.
    assert (REPO / "launcher" / "scripts" / Path(RESPAWN_FILE).name).is_file()


# --- wallpaper ------------------------------------------------------------


def test_a_wallpaper_is_shown_on_every_output_with_a_plain_colour_if_the_file_is_missing():
    (rule,) = [c for c in commands() if c.startswith("output ")]

    match = re.fullmatch(r"output \* bg (\S+) fill (#[0-9a-fA-F]{6})", rule)
    assert match, rule
    shipped = REPO / "data" / "wallpaper" / Path(match.group(1)).name
    assert match.group(1) == "/usr/share/tv-nook/" + shipped.name
    assert shipped.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


# --- open questions -------------------------------------------------------


def test_each_open_hardware_question_is_one_todo_and_all_are_in_this_file():
    text = SWAY_CONF.read_text(encoding="utf-8")

    todos = re.findall(r"TODO\(([^)]*)\)", text)

    assert todos == ["shortcut inhibition", "remote keycodes"]
