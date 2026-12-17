"""Tests for the root update helper's logic (`tvnook/update_helper.py`).

Seam: `main()` and its pieces, with a FakeRunner standing in for curl, dpkg, apt-get and
systemd-run, so nothing is downloaded or installed. The helper runs as root, so the tests pin
the exact commands it runs and the things it must refuse.
"""

import pathlib

import pytest

from tvnook import update_helper as helper
from tvnook.fake_runner import FakeRunner
from tvnook.paths import UPDATE_FILE


def deb_path(work):
    return str(pathlib.Path(work) / "tv-nook.deb")  # the helper joins paths the same way


def dpkg_field(work, field):
    return [helper.DPKG_DEB, "-f", deb_path(work), field]


def newer(fake, candidate, installed, *, is_newer=True):
    compare = [helper.DPKG, "--compare-versions", candidate, "gt", installed]
    fake.answer(compare, returncode=0 if is_newer else 1)


def prepare(work, *, package="tv-nook", version="0.1.4", installed="0.1.3", is_newer=True):
    fake = FakeRunner()
    fake.answer(dpkg_field(work, "Package"), stdout=package + "\n")
    fake.answer(dpkg_field(work, "Version"), stdout=version + "\n")
    if installed is not None:
        fake.answer([helper.DPKG_QUERY, "-W", "-f=${Version}", "tv-nook"], stdout=installed)
        newer(fake, version, installed, is_newer=is_newer)
    else:
        fake.answer([helper.DPKG_QUERY, "-W", "-f=${Version}", "tv-nook"], returncode=1)
    return fake


@pytest.fixture
def work(tmp_path):
    """A stand-in work folder (a path string), so the tests never touch /var/tmp."""
    made = tmp_path / "tv-nook-update-abc123"
    made.mkdir()
    return str(made)


def commands(fake):
    return [call[0].rsplit("/", 1)[-1] for call in fake.calls]


def test_the_release_is_downloaded_from_the_one_fixed_https_address(work):
    fake = prepare(work)

    helper.check_and_start(fake.run, make_folder=lambda: work)

    (curl,) = [c for c in fake.calls if c[0] == helper.CURL]
    assert curl[-1] == "https://github.com/bennettsteg/tv-nook/releases/latest/download/tv-nook.deb"
    assert ["--proto", "=https"] == curl[curl.index("--proto") : curl.index("--proto") + 2]
    assert "--fail" in curl


def test_a_newer_release_is_installed_in_its_own_unit_and_reported(work):
    fake = prepare(work, version="0.1.4", installed="0.1.3")
    deb = deb_path(work)

    answer = helper.check_and_start(fake.run, make_folder=lambda: work)

    assert answer == "installed 0.1.4"
    (unit,) = [c for c in fake.calls if c[0] == helper.SYSTEMD_RUN]
    # --wait so its exit status is ours; --pipe so its messages are; a fixed unit name so a
    # second update cannot start while one runs.
    assert unit == [
        helper.SYSTEMD_RUN,
        "--quiet",
        "--wait",
        "--collect",
        "--pipe",
        "--unit=tv-nook-update",
        UPDATE_FILE,
        "--install",
        deb,
    ]


def test_the_release_that_is_already_installed_changes_nothing(work):
    fake = prepare(work, version="0.1.3", installed="0.1.3", is_newer=False)

    answer = helper.check_and_start(fake.run, make_folder=lambda: work)

    assert answer == "up-to-date 0.1.3"
    assert helper.SYSTEMD_RUN not in [c[0] for c in fake.calls]
    assert helper.APT_GET not in [c[0] for c in fake.calls]


def test_an_older_release_never_replaces_a_newer_dev_build(work):
    fake = prepare(work, version="0.1.3", installed="0.1.4+dev20261216", is_newer=False)

    assert (
        helper.check_and_start(fake.run, make_folder=lambda: work) == "up-to-date 0.1.4+dev20261216"
    )


def test_a_machine_dpkg_does_not_know_the_package_on_takes_the_release(work):
    fake = prepare(work, installed=None)

    assert helper.check_and_start(fake.run, make_folder=lambda: work) == "installed 0.1.4"


def test_a_file_that_is_not_the_tv_nook_package_is_never_installed(work):
    fake = prepare(work, package="something-else")

    with pytest.raises(helper.UpdateError, match="something-else"):
        helper.check_and_start(fake.run, make_folder=lambda: work)

    assert helper.SYSTEMD_RUN not in [c[0] for c in fake.calls]


def test_a_failed_download_says_so_and_installs_nothing(work):
    fake = FakeRunner()
    # The FakeRunner answers by exact arguments, so spell out the real curl command.
    args = [helper.CURL, "--fail", "--silent", "--show-error", "--location", "--proto", "=https"]
    args += ["--max-time", str(helper.DOWNLOAD_SECONDS), "--output", deb_path(work)]
    args += [helper.RELEASE_URL]
    fake.answer(args, stderr="curl: (22) The requested URL returned error: 404", returncode=22)

    with pytest.raises(helper.UpdateError, match=r"download the latest release: curl: \(22\)"):
        helper.check_and_start(fake.run, make_folder=lambda: work)

    assert commands(fake) == ["curl"]


def test_the_work_folder_is_deleted_whatever_happens(work):
    fake = prepare(work, package="something-else")

    with pytest.raises(helper.UpdateError):
        helper.check_and_start(fake.run, make_folder=lambda: work)

    assert not pathlib.Path(work).exists()


# --- the unit's side: `--install FILE` ---------------------------------------------------


def downloaded(tmp_path, monkeypatch):
    """A downloaded package in a work folder of the shape the helper makes itself."""
    monkeypatch.setattr(helper, "WORK_ROOT", str(tmp_path))
    made = tmp_path / "tv-nook-update-abc123"
    made.mkdir()
    deb = made / "tv-nook.deb"
    deb.write_bytes(b"deb")
    return deb


def test_install_runs_apt_without_questions_keeping_edited_config_then_restarts(
    tmp_path, monkeypatch
):
    deb = downloaded(tmp_path, monkeypatch)
    fake = FakeRunner()

    helper.install(fake.run, str(deb))

    assert fake.calls == [
        [
            helper.APT_GET,
            "install",
            "-y",
            "-o",
            "Dpkg::Options::=--force-confold",
            "-o",
            "DPkg::Lock::Timeout=120",
            str(deb),
        ],
        [helper.SYSTEMCTL, "try-restart", "tv-nook.service"],
    ]
    assert fake.envs[0]["DEBIAN_FRONTEND"] == "noninteractive"
    assert "PATH" in fake.envs[0]  # root's own, not the caller's


def test_the_folder_is_deleted_before_the_restart_that_would_end_the_downloader(
    tmp_path, monkeypatch
):
    deb = downloaded(tmp_path, monkeypatch)
    seen = []
    fake = FakeRunner()
    original = fake.run

    def run(args, **kwargs):
        seen.append((args[1], deb.parent.exists()))
        return original(args, **kwargs)

    helper.install(run, str(deb))

    assert seen == [("install", True), ("try-restart", False)]


def test_a_failed_install_does_not_restart_and_reports_apts_first_line(tmp_path, monkeypatch):
    deb = downloaded(tmp_path, monkeypatch)
    fake = FakeRunner()
    args = [helper.APT_GET, "install", "-y", "-o", "Dpkg::Options::=--force-confold"]
    args += ["-o", "DPkg::Lock::Timeout=120", str(deb)]
    fake.answer(args, stderr="E: Could not get lock\nE: more\n", returncode=100)

    with pytest.raises(helper.UpdateError, match="apt could not install the update: E: Could not"):
        helper.install(fake.run, str(deb))

    assert helper.SYSTEMCTL not in [c[0] for c in fake.calls]
    assert not deb.parent.exists()


def test_install_refuses_a_file_that_is_not_one_the_helper_downloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(helper, "WORK_ROOT", str(tmp_path))
    elsewhere = tmp_path / "other" / "tv-nook.deb"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"deb")
    fake = FakeRunner()

    with pytest.raises(helper.UpdateError):
        helper.install(fake.run, str(elsewhere))
    with pytest.raises(helper.UpdateError):
        helper.install(fake.run, str(tmp_path / "tv-nook-update-abc123" / "missing.deb"))

    assert fake.calls == []


# --- main ---------------------------------------------------------------------------------


def test_main_prints_one_line_and_returns_zero(work, capsys, monkeypatch):
    monkeypatch.setattr(helper, "make_work_folder", lambda: work)
    fake = prepare(work, version="0.1.3", installed="0.1.3", is_newer=False)

    code = helper.main([], run=fake.run)

    assert code == 0
    assert capsys.readouterr().out == "up-to-date 0.1.3\n"


def test_main_prints_the_failure_on_stderr_and_returns_one(work, capsys, monkeypatch):
    monkeypatch.setattr(helper, "make_work_folder", lambda: work)
    fake = prepare(work, package="other")

    code = helper.main([], run=fake.run)

    assert code == 1
    assert "other" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--install"], ["--install", "a", "b"], ["--help"], ["x"]])
def test_main_refuses_any_other_arguments(argv, capsys):
    fake = FakeRunner()

    assert helper.main(argv, run=fake.run) == 2

    assert fake.calls == []
