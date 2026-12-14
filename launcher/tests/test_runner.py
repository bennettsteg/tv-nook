"""Tests for the subprocess boundary: the one function that runs external commands.

Seam: `run(args)` and the `FakeRunner` that stands in for it. These use the real
operating system only through the Python interpreter, so they run on plain Windows.
"""

import sys

import pytest

from tvnook.fake_runner import FakeRunner
from tvnook.runner import NOT_FOUND, Result, describe_failure, run


def test_run_returns_exit_code_and_output():
    result = run([sys.executable, "-c", "import sys; print('hi'); sys.exit(3)"])

    assert result.returncode == 3
    assert result.stdout.strip() == "hi"


def test_run_refuses_a_shell_string():
    with pytest.raises(TypeError):
        run("echo hello")


def test_run_refuses_non_text_arguments():
    with pytest.raises(TypeError):
        run([sys.executable, 5])


def test_run_refuses_an_empty_command():
    with pytest.raises(ValueError):
        run([])


def test_shell_characters_are_passed_through_as_plain_text():
    # If a shell were involved, `;` would start a second command.
    result = run([sys.executable, "-c", "import sys; print(sys.argv[1])", "a; echo injected"])

    assert result.stdout.strip() == "a; echo injected"


def test_a_missing_program_is_a_result_not_a_crash():
    result = run(["tv-nook-no-such-program"])

    assert result.returncode == NOT_FOUND


def test_background_run_returns_without_waiting():
    result = run([sys.executable, "-c", "pass"], background=True)

    assert result.returncode == 0


def test_fake_runner_records_exact_argument_lists_and_returns_canned_output():
    fake = FakeRunner()
    fake.answer(["ps", "-eo", "pid=,args="], stdout="1 init\n")

    result = fake.run(["ps", "-eo", "pid=,args="])
    fake.run(["kill", "-TERM", "1"])

    assert result == Result(0, "1 init\n", "")
    assert fake.calls == [["ps", "-eo", "pid=,args="], ["kill", "-TERM", "1"]]


def test_fake_runner_plays_canned_answers_in_order_then_repeats_the_last():
    fake = FakeRunner()
    fake.answer(["ps"], stdout="first")
    fake.answer(["ps"], stdout="second")

    outputs = [fake.run(["ps"]).stdout for _ in range(3)]

    assert outputs == ["first", "second", "second"]


def test_fake_runner_refuses_a_shell_string_like_the_real_one():
    with pytest.raises(TypeError):
        FakeRunner().run("ps -e")


def test_describe_failure_names_what_failed_and_adds_the_first_line_of_stderr():
    result = Result(1, "", "\nError: no such device\nsecond line\n")

    assert describe_failure("Cannot do it", result) == "Cannot do it: Error: no such device"


def test_describe_failure_without_stderr_is_just_what_failed():
    assert describe_failure("Cannot do it", Result(1)) == "Cannot do it"
    assert describe_failure("Cannot do it", Result(1, "out", "  \n")) == "Cannot do it"
