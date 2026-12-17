"""The root update helper (ADR-0004): downloads the latest release and installs it.

Run by `tv` through sudo with no arguments. It downloads the one fixed release address, refuses
anything that is not the `tv-nook` package or is not newer than the installed one, and installs
it with apt inside its own systemd unit (so restarting the Sway session at the end cannot cut the
install short). A fixed address, a fixed package name and fixed commands: nothing the caller
passes steers it. The unit runs this same script again with `--install FILE`, which only root can
start (sudoers allows no arguments).

It prints one line on success, `up-to-date VERSION` or `installed VERSION`, and a message on
stderr with a non-zero exit code on failure. Because it runs as root, the package lives in a
root-owned folder and the script starts Python with `-I`.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

from tvnook import runner
from tvnook.paths import UPDATE_FILE
from tvnook.runner import describe_failure

RELEASE_URL = "https://github.com/bennettsteg/tv-nook/releases/latest/download/tv-nook.deb"
PACKAGE = "tv-nook"
SERVICE = "tv-nook.service"
UNIT = "tv-nook-update"  # a second update while one runs is refused: the unit name is taken
WORK_ROOT = "/var/tmp"  # root-owned, and not wiped by a service restart
DOWNLOAD_SECONDS = 600
INSTALL_SECONDS = 1200
# Fixed, so what runs does not depend on the caller's PATH.
CURL = "/usr/bin/curl"
DPKG = "/usr/bin/dpkg"
DPKG_DEB = "/usr/bin/dpkg-deb"
DPKG_QUERY = "/usr/bin/dpkg-query"
APT_GET = "/usr/bin/apt-get"
SYSTEMD_RUN = "/usr/bin/systemd-run"
SYSTEMCTL = "/usr/bin/systemctl"


class UpdateError(Exception):
    """The update stopped. The message is for the viewer."""


def _check(run, args, what, *, timeout=60, env=None):
    """Run `args`; raise UpdateError(`what` + the first line of stderr) if it fails."""
    result = run(args, timeout=timeout, env=env)
    if result.returncode != 0:
        raise UpdateError(describe_failure(what, result))
    return result.stdout.strip()


def installed_version(run):
    """The installed package's version, or None when dpkg does not know it (a checkout)."""
    result = run([DPKG_QUERY, "-W", "-f=${Version}", PACKAGE], timeout=30)
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def is_newer(run, candidate, installed):
    """True if `candidate` sorts after `installed`, by dpkg's own rule (so +dev builds stay)."""
    if installed is None:
        return True
    return run([DPKG, "--compare-versions", candidate, "gt", installed], timeout=30).returncode == 0


def download(run, folder):
    """Fetch the latest release into `folder` and return (path, its version). Raises UpdateError."""
    deb = Path(folder) / "tv-nook.deb"
    _check(
        run,
        [CURL, "--fail", "--silent", "--show-error", "--location", "--proto", "=https"]
        + ["--max-time", str(DOWNLOAD_SECONDS), "--output", str(deb), RELEASE_URL],
        "Cannot download the latest release",
        timeout=DOWNLOAD_SECONDS + 30,
    )
    name = _check(run, [DPKG_DEB, "-f", str(deb), "Package"], "The download is not a package")
    if name != PACKAGE:  # a wrong file at that address must never be installed as root
        raise UpdateError(f"The download is the package '{name}', not {PACKAGE}")
    version = _check(run, [DPKG_DEB, "-f", str(deb), "Version"], "The download has no version")
    return deb, version


def make_work_folder(root=WORK_ROOT):
    """A fresh folder only root can write, readable by apt's download user."""
    folder = tempfile.mkdtemp(prefix="tv-nook-update-", dir=root)
    os.chmod(folder, 0o755)
    return folder


def check_and_start(run, *, make_folder=None):
    """The no-argument run: "up-to-date VERSION", or install in a unit and "installed VERSION"."""
    folder = (make_folder or make_work_folder)()  # looked up now, so a test can swap it
    try:
        deb, version = download(run, folder)
        current = installed_version(run)
        if not is_newer(run, version, current):
            return f"up-to-date {current}"
        # --wait: come back with the unit's exit status; --pipe: its output is ours. The unit, not
        # this process, installs, so the restart at the end cannot kill the installer.
        _check(
            run,
            [SYSTEMD_RUN, "--quiet", "--wait", "--collect", "--pipe", f"--unit={UNIT}"]
            + [UPDATE_FILE, "--install", str(deb)],
            "The update failed",
            timeout=INSTALL_SECONDS + 60,
        )
        return f"installed {version}"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def install(run, deb):
    """What the unit does: install the downloaded package, then restart the session if it runs."""
    deb = Path(deb)
    _require_ours(deb)
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "DEBIAN_FRONTEND": "noninteractive",  # nobody can answer a question
        "LC_ALL": "C",
    }
    try:
        _check(
            run,
            # --force-confold: a config file the owner edited is kept, never asked about.
            [APT_GET, "install", "-y", "-o", "Dpkg::Options::=--force-confold"]
            + ["-o", "DPkg::Lock::Timeout=120", str(deb)],
            "apt could not install the update",
            timeout=INSTALL_SECONDS,
            env=env,
        )
    finally:
        # Before the restart: it ends the process that downloaded the file, so it cannot tidy up.
        shutil.rmtree(deb.parent, ignore_errors=True)
    # The new files are on disk but the running Launcher and Sway are the old ones. try-restart
    # does nothing if the session is not running (for example when the Launcher runs by hand).
    _check(run, [SYSTEMCTL, "try-restart", SERVICE], "Installed, but the restart failed")


def _require_ours(deb):
    """Only the file this helper downloaded itself: a regular file, in one of its own folders."""
    if deb.is_symlink() or not deb.is_file():
        raise UpdateError("There is no downloaded package to install")
    if not deb.parent.name.startswith("tv-nook-update-") or deb.parent.parent != Path(WORK_ROOT):
        raise UpdateError("That package is not one this update downloaded")


def main(argv=None, *, run=runner.run):
    """Entry point. Returns the exit code: 0 done (one line printed), 1 failed (see stderr)."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        if not argv:
            print(check_and_start(run))
        elif len(argv) == 2 and argv[0] == "--install":
            install(run, argv[1])
        else:
            print("tv-nook-update takes no arguments.", file=sys.stderr)
            return 2
    except UpdateError as error:
        print(f"tv-nook-update: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
