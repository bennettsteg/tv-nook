import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent.parent
SCRIPT = REPO / "launcher" / "scripts" / "tv-nook-respawn"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def run_loop(tmp_path, body, *args):
    fake = tmp_path / "fake-launcher"
    fake.write_bytes(f"#!/bin/bash\n{body}\n".encode())  # bytes: keep Unix line endings
    log = tmp_path / "starts"
    result = subprocess.run(
        [BASH, SCRIPT.as_posix(), "bash", fake.as_posix(), log.as_posix(), *args],
        env={"PATH": "/usr/bin:/bin:/mingw64/bin", "TV_NOOK_RESPAWN_DELAY": "0"},
        capture_output=True,
        timeout=30,
        check=False,
    )
    starts = log.read_text().split() if log.exists() else []
    return result, starts


STOP_AFTER_THREE = """
echo start >> "$1"
[ "$(wc -l < "$1")" -ge 3 ] && kill "$PPID"
"""


def test_a_launcher_that_crashes_is_started_again_each_time(tmp_path):
    result, starts = run_loop(tmp_path, STOP_AFTER_THREE + "exit 1")

    assert starts == ["start"] * 3
    assert result.returncode != 0


def test_a_launcher_that_exits_cleanly_is_also_started_again(tmp_path):
    _, starts = run_loop(tmp_path, STOP_AFTER_THREE + "exit 0")

    assert starts == ["start"] * 3


def test_the_command_and_its_arguments_are_passed_through_unchanged(tmp_path):
    body = 'echo "$2" >> "$1"; [ "$(wc -l < "$1")" -ge 2 ] && kill "$PPID"; exit 1'

    _, starts = run_loop(tmp_path, body, "two words")

    assert starts == ["two", "words"] * 2


def test_without_a_command_it_refuses_to_start(tmp_path):
    result = subprocess.run([BASH, SCRIPT.as_posix()], capture_output=True, timeout=30, check=False)

    assert result.returncode == 2
    assert b"usage" in result.stderr.lower()
