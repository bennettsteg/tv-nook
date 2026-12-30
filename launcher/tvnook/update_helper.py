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
UNIT = "tv-nook-update"
WORK_ROOT = "/var/tmp"
DOWNLOAD_SECONDS = 600
INSTALL_SECONDS = 1200
CURL = "/usr/bin/curl"
DPKG = "/usr/bin/dpkg"
DPKG_DEB = "/usr/bin/dpkg-deb"
DPKG_QUERY = "/usr/bin/dpkg-query"
APT_GET = "/usr/bin/apt-get"
SYSTEMD_RUN = "/usr/bin/systemd-run"
SYSTEMCTL = "/usr/bin/systemctl"


class UpdateError(Exception):
    pass


def _check(run, args, what, *, timeout=60, env=None):
    result = run(args, timeout=timeout, env=env)
    if result.returncode != 0:
        raise UpdateError(describe_failure(what, result))
    return result.stdout.strip()


def installed_version(run):
    result = run([DPKG_QUERY, "-W", "-f=${Version}", PACKAGE], timeout=30)
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def is_newer(run, candidate, installed):
    if installed is None:
        return True
    return run([DPKG, "--compare-versions", candidate, "gt", installed], timeout=30).returncode == 0


def download(run, folder):
    deb = Path(folder) / "tv-nook.deb"
    _check(
        run,
        [CURL, "--fail", "--silent", "--show-error", "--location", "--proto", "=https"]
        + ["--max-time", str(DOWNLOAD_SECONDS), "--output", str(deb), RELEASE_URL],
        "Cannot download the latest release",
        timeout=DOWNLOAD_SECONDS + 30,
    )
    name = _check(run, [DPKG_DEB, "-f", str(deb), "Package"], "The download is not a package")
    if name != PACKAGE:
        raise UpdateError(f"The download is the package '{name}', not {PACKAGE}")
    version = _check(run, [DPKG_DEB, "-f", str(deb), "Version"], "The download has no version")
    return deb, version


def make_work_folder(root=WORK_ROOT):
    folder = tempfile.mkdtemp(prefix="tv-nook-update-", dir=root)
    os.chmod(folder, 0o755)
    return folder


def check_and_start(run, *, make_folder=None):
    folder = (make_folder or make_work_folder)()
    try:
        deb, version = download(run, folder)
        current = installed_version(run)
        if not is_newer(run, version, current):
            return f"up-to-date {current}"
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
    deb = Path(deb)
    _require_ours(deb)
    env = {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "DEBIAN_FRONTEND": "noninteractive",
        "LC_ALL": "C",
    }
    try:
        _check(
            run,
            [APT_GET, "install", "-y", "-o", "Dpkg::Options::=--force-confold"]
            + ["-o", "DPkg::Lock::Timeout=120", str(deb)],
            "apt could not install the update",
            timeout=INSTALL_SECONDS,
            env=env,
        )
    finally:
        shutil.rmtree(deb.parent, ignore_errors=True)
    _check(run, [SYSTEMCTL, "try-restart", SERVICE], "Installed, but the restart failed")


def _require_ours(deb):
    if deb.is_symlink() or not deb.is_file():
        raise UpdateError("There is no downloaded package to install")
    if not deb.parent.name.startswith("tv-nook-update-") or deb.parent.parent != Path(WORK_ROOT):
        raise UpdateError("That package is not one this update downloaded")


def main(argv=None, *, run=runner.run):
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
