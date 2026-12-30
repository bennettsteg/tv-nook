import pytest

from tvnook.container import DETECT, in_container
from tvnook.fake_runner import FakeRunner


def detect(*, stdout="", returncode=0):
    fake = FakeRunner()
    fake.answer(DETECT, stdout=stdout, returncode=returncode)
    return in_container(fake.run), fake


def test_the_command_is_exactly_systemd_detect_virt_container():
    assert DETECT == ["systemd-detect-virt", "--container"]


def test_a_container_is_reported_with_exit_code_zero_and_its_type():
    answer, fake = detect(stdout="lxc\n", returncode=0)

    assert answer is True
    assert fake.calls == [DETECT]


def test_bare_metal_prints_none_and_exits_with_one():
    answer, _ = detect(stdout="none\n", returncode=1)

    assert answer is False


@pytest.mark.parametrize("returncode", [2, 124, 127])
def test_an_unclear_answer_counts_as_a_container(returncode):
    answer, _ = detect(returncode=returncode)

    assert answer is True
