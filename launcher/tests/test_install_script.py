"""Tests for `install.sh` (development install and `--release`), run for real with stand-ins.

The script is copied into a scratch "repository" next to a stand-in `packaging/build-deb.sh`
and run with bash. Every command that would change the machine or use the network (`sudo`,
`curl`, `apt-get`, `apt-cache`, `dpkg-deb`) is a stand-in first on `PATH` that only writes to a
log, and `id` says the user is not root so that every privileged command goes through the logged
`sudo` stand-in. Nothing outside the scratch folder is touched and nothing is downloaded. Needs
bash, so it is skipped where there is none.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent.parent
INSTALL = REPO / "install.sh"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")

KEY_URL = "https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg"
SOURCE_FILE = "/etc/apt/sources.list.d/brave-browser-release.list"
RELEASE_URL = "https://github.com/bennettsteg/tv-nook/releases/latest/download/tv-nook.deb"


def write_stub(directory, name, body):
    path = directory / name
    path.write_bytes(f"#!/bin/bash\n{body}\n".encode())  # bytes: keep Unix line endings
    path.chmod(0o755)


class Machine:
    """A scratch repository and a scratch "machine" whose commands are stand-ins."""

    def __init__(self, tmp_path, brave_installable):
        self.repo = tmp_path / "repo"
        self.state = tmp_path / "state"
        self.bin = tmp_path / "bin"
        for folder in (self.repo / "packaging", self.state, self.bin):
            folder.mkdir(parents=True)
        (self.repo / "install.sh").write_bytes(INSTALL.read_bytes())
        self.brave_installable = brave_installable

        log = 'echo "$(basename "$0") $*" >>"${STUB_STATE}/log"'
        # The builder prints the path of the package, like the real one.
        write_stub(
            self.repo / "packaging",
            "build-deb.sh",
            log
            + '\nout="."; while [ "$#" -gt 0 ]; do [ "$1" = --output ] && out="$2"; shift; done'
            + '\nmkdir -p "${out}"; : >"${out}/tv-nook_fake_all.deb"'
            + '\necho "${out}/tv-nook_fake_all.deb"',
        )
        write_stub(self.bin, "id", "echo 1000")
        # sudo only logs what it was asked to run (and keeps what `tee` is given); it runs nothing.
        write_stub(
            self.bin,
            "sudo",
            log + '\n[ "${1}" = tee ] && cat >"${STUB_STATE}/tee-stdin"; exit 0',
        )
        # curl (the release download) writes an empty file to the path after -fsSLo.
        write_stub(self.bin, "curl", log + '\n: >"$2"')
        write_stub(self.bin, "apt-get", log)
        write_stub(self.bin, "dpkg-deb", log)
        # Brave is "installable" from the start, or once `apt-get update` was asked for.
        write_stub(
            self.bin,
            "apt-cache",
            'if [ -n "${STUB_BRAVE}" ] || grep -qs "apt-get update" "${STUB_STATE}/log"\n'
            'then printf "brave-browser:\\n  Installed: (none)\\n  Candidate: 1.2.3\\n"\n'
            'else printf "brave-browser:\\n  Installed: (none)\\n  Candidate: (none)\\n"; fi',
        )

    def run(self, answer="", args=(), piped=False):
        """Run the script. `piped=True` feeds the script itself on stdin, like `curl | bash`."""
        if piped:
            command = [BASH, "-s", "--", *args]
            stdin = (self.repo / "install.sh").read_bytes()
        else:
            command = [BASH, (self.repo / "install.sh").as_posix(), *args]
            stdin = answer.encode()  # bytes: Windows text mode would turn "\n" into "\r\n"
        result = subprocess.run(
            command,
            input=stdin,
            start_new_session=True,  # no controlling terminal, so /dev/tty can never be asked
            env={
                "PATH": f"{self.bin.as_posix()}:/usr/bin:/bin",
                "STUB_STATE": self.state.as_posix(),
                "STUB_BRAVE": "yes" if self.brave_installable else "",
            },
            capture_output=True,
            timeout=60,
            check=False,
        )
        result.stdout = result.stdout.decode(errors="replace")
        result.stderr = result.stderr.decode(errors="replace")
        return result

    @property
    def log(self):
        path = self.state / "log"
        return path.read_text().splitlines() if path.exists() else []

    def commands(self, program):
        return [line for line in self.log if line.startswith(program + " ")]


@pytest.fixture
def no_brave(tmp_path):
    return Machine(tmp_path, brave_installable=False)


def test_without_brave_it_says_what_it_would_do_and_declining_changes_nothing(no_brave):
    result = no_brave.run(answer="n\n")

    assert result.returncode != 0
    assert KEY_URL in result.stdout
    assert SOURCE_FILE in result.stdout
    assert no_brave.commands("sudo") == []
    assert no_brave.commands("apt-get") == []


def test_agreeing_adds_the_repository_and_then_installs_the_built_package(no_brave):
    result = no_brave.run(answer="y\n")

    assert result.returncode == 0, result.stdout + result.stderr
    sudo = no_brave.commands("sudo")
    assert sudo[0].startswith("sudo curl ") and KEY_URL in sudo[0]
    assert f"sudo tee {SOURCE_FILE}" in sudo[1]
    tee_input = (no_brave.state / "tee-stdin").read_text()
    assert tee_input.strip() == (
        "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] "
        "https://brave-browser-apt-release.s3.brave.com/ stable main"
    )
    assert sudo[2] == "sudo apt-get update"
    # The package that was built is the one installed, after the repository is usable.
    assert sudo[3].startswith("sudo apt-get install ")
    assert sudo[3].endswith("/dist/tv-nook_fake_all.deb")


def test_when_brave_is_already_installable_nothing_is_asked_or_added(tmp_path):
    machine = Machine(tmp_path, brave_installable=True)

    result = machine.run(answer="")

    assert result.returncode == 0, result.stdout + result.stderr
    installs = [line.split()[:3] for line in machine.commands("sudo")]
    assert installs == [["sudo", "apt-get", "install"]]
    assert not (machine.state / "tee-stdin").exists()
    assert "Brave's apt repository" not in result.stdout


def test_the_package_is_built_as_a_dev_version_so_apt_always_takes_the_new_files(tmp_path):
    machine = Machine(tmp_path, brave_installable=True)

    machine.run()

    (build,) = machine.commands("build-deb.sh")
    assert build.startswith("build-deb.sh --dev --output ")
    assert build.endswith("/repo/dist")


def test_no_answer_at_all_counts_as_no(no_brave):
    result = no_brave.run(answer="")  # input closed, nobody to ask

    assert result.returncode != 0
    assert no_brave.commands("sudo") == []


def test_anything_but_yes_counts_as_no(no_brave):
    result = no_brave.run(answer="maybe\n")

    assert result.returncode != 0
    assert no_brave.commands("sudo") == []


def test_help_changes_nothing_and_unknown_options_are_refused(no_brave):
    assert no_brave.run(args=("--help",)).returncode == 0
    refused = no_brave.run(args=("--surprise",))

    assert refused.returncode == 2
    assert no_brave.log == []


def test_it_stops_when_brave_is_still_missing_after_adding_the_repository(tmp_path):
    machine = Machine(tmp_path, brave_installable=False)
    write_stub(machine.bin, "apt-cache", 'echo "brave-browser:"; echo "  Candidate: (none)"')

    result = machine.run(answer="y\n")

    assert result.returncode != 0
    assert not [line for line in machine.commands("sudo") if "install" in line]


# --- --release: install the latest released package, no checkout needed ------------------


def test_release_downloads_the_latest_package_and_installs_it_without_building(tmp_path):
    machine = Machine(tmp_path, brave_installable=True)

    result = machine.run(args=("--release",))

    assert result.returncode == 0, result.stdout + result.stderr
    (download,) = machine.commands("curl")
    assert RELEASE_URL in download
    assert machine.commands("build-deb.sh") == []
    (install,) = machine.commands("sudo")
    assert install.startswith("sudo apt-get install ") and install.endswith("/tv-nook.deb")


def test_release_adds_braves_repository_first_when_it_is_missing_and_you_agree(no_brave):
    result = no_brave.run(answer="y\n", args=("--release",))

    assert result.returncode == 0, result.stdout + result.stderr
    sudo = no_brave.commands("sudo")
    assert sudo[0].startswith("sudo curl ") and KEY_URL in sudo[0]
    assert sudo[2] == "sudo apt-get update"
    assert sudo[3].startswith("sudo apt-get install ")


def test_a_failed_download_stops_before_anything_changes(tmp_path):
    machine = Machine(tmp_path, brave_installable=False)
    write_stub(machine.bin, "curl", "exit 22")

    result = machine.run(answer="y\n", args=("--release",))

    assert result.returncode != 0
    assert machine.commands("sudo") == []
    assert machine.commands("apt-get") == []


def test_a_download_that_is_not_a_package_is_refused(tmp_path):
    machine = Machine(tmp_path, brave_installable=True)
    write_stub(machine.bin, "dpkg-deb", "exit 1")

    result = machine.run(args=("--release",))

    assert result.returncode != 0
    assert machine.commands("sudo") == []


# --- --yes and the piped form -----------------------------------------------------------


def test_yes_adds_braves_repository_without_asking_but_still_says_what_it_does(no_brave):
    result = no_brave.run(answer="", args=("--yes",))

    assert result.returncode == 0, result.stdout + result.stderr
    assert KEY_URL in result.stdout and SOURCE_FILE in result.stdout
    sudo = no_brave.commands("sudo")
    assert sudo[0].startswith("sudo curl ") and sudo[2] == "sudo apt-get update"


def test_run_from_a_pipe_never_takes_its_answer_from_the_script_itself(no_brave):
    # `curl ... | bash`: stdin is the script. With no terminal to ask, the answer is "no".
    result = no_brave.run(args=("--release",), piped=True)

    assert "unbound variable" not in result.stderr
    assert result.returncode != 0
    assert no_brave.commands("sudo") == []
    assert no_brave.commands("apt-get") == []


def test_run_from_a_pipe_with_yes_installs_the_release(no_brave):
    result = no_brave.run(args=("--release", "--yes"), piped=True)

    assert result.returncode == 0, result.stdout + result.stderr
    assert [line for line in no_brave.commands("sudo") if "apt-get install" in line]


@pytest.mark.skipif(shutil.which("dpkg-deb") is None, reason="needs dpkg-deb (Linux or WSL)")
def test_a_dev_build_gets_a_newer_version_than_the_release_it_is_based_on(tmp_path):
    release = subprocess.run(
        [BASH, (REPO / "packaging" / "build-deb.sh").as_posix(), "--output", tmp_path.as_posix()],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    dev = subprocess.run(
        [
            BASH,
            (REPO / "packaging" / "build-deb.sh").as_posix(),
            "--dev",
            "--output",
            tmp_path.as_posix(),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    def version(deb):
        return subprocess.run(
            ["dpkg-deb", "-f", deb, "Version"], capture_output=True, text=True, check=True
        ).stdout.strip()

    base = version(release)
    assert re.fullmatch(re.escape(base) + r"\+dev\d{14}", version(dev))
    # Debian orders "0.1.0+dev..." after "0.1.0", so apt treats the dev build as an upgrade.
    newer = subprocess.run(
        ["dpkg", "--compare-versions", version(dev), "gt", base], check=False
    ).returncode
    assert newer == 0
