"""Tests for the Launcher's side of the update (`tvnook/update.py`).

Seam: `Update.run()` with a FakeRunner standing in for `sudo`, so the exact command and the way the
helper's one-line answer and failures are turned into an Outcome or a message are pinned.
"""

import pytest

from tvnook.fake_runner import FakeRunner
from tvnook.paths import UPDATE_FILE
from tvnook.update import Outcome, Update, UpdateError

COMMAND = ["sudo", "-n", UPDATE_FILE]


def make(**answer):
    fake = FakeRunner()
    fake.answer(COMMAND, **answer)
    return Update(run=fake.run), fake


def test_it_runs_exactly_the_one_helper_through_sudo_without_a_password_prompt():
    update, fake = make(stdout="up-to-date 0.1.3\n")

    update.run()

    assert fake.calls == [COMMAND]


def test_an_install_is_reported_as_updated_with_the_new_version():
    update, _ = make(stdout="installed 0.1.4\n")

    assert update.run() == Outcome(updated=True, version="0.1.4")


def test_the_release_already_installed_is_reported_as_not_updated():
    update, _ = make(stdout="up-to-date 0.1.3\n")

    assert update.run() == Outcome(updated=False, version="0.1.3")


def test_only_the_helpers_last_line_counts():
    update, _ = make(stdout="some noise\ninstalled 0.1.4+dev1\n")

    assert update.run() == Outcome(updated=True, version="0.1.4+dev1")


def test_a_failure_shows_the_helpers_own_message_without_its_program_name():
    update, _ = make(
        stderr="tv-nook-update: Cannot download the latest release: curl: (6) no route\n",
        returncode=1,
    )

    with pytest.raises(UpdateError) as caught:
        update.run()

    assert str(caught.value) == "Cannot download the latest release: curl: (6) no route"


def test_a_sudo_refusal_is_shown_as_it_is():
    update, _ = make(stderr="sudo: a password is required\n", returncode=1)

    with pytest.raises(UpdateError, match="sudo: a password is required"):
        update.run()


def test_a_failure_with_no_message_says_what_failed_in_general():
    update, _ = make(returncode=1)

    with pytest.raises(UpdateError, match="Cannot update"):
        update.run()


@pytest.mark.parametrize("stdout", ["", "done\n", "installed\n", "updated 0.1.4\n"])
def test_an_answer_that_cannot_be_read_is_an_error_not_a_guess(stdout):
    update, _ = make(stdout=stdout)

    with pytest.raises(UpdateError, match="cannot read"):
        update.run()
