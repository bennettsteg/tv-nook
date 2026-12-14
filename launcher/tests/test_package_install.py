"""The package installed for real: `packaging/test-package.sh` run from pytest.

That script is the "install script run twice" seam of the spec. It builds the `.deb`, then
installs, upgrades, removes and purges it with the real `dpkg` into a scratch folder, with
stand-ins for every command that would change the machine (see the script's header). It needs
bash and dpkg (Linux, WSL or an Ubuntu container), so on plain Windows this test is skipped.
Each check prints `ok` or `FAIL`; a failure shows the whole output below.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent.parent / "packaging" / "test-package.sh"
SKIPPED = 77  # the script's own "this machine cannot run me" exit code


@pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("dpkg-deb") is None,
    reason="needs bash and dpkg-deb (Linux or WSL)",
)
def test_the_package_installs_twice_upgrades_removes_and_purges_as_promised():
    result = subprocess.run(
        ["bash", SCRIPT.as_posix()],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )

    if result.returncode == SKIPPED:
        pytest.skip(result.stdout.strip())
    assert result.returncode == 0, result.stdout + result.stderr
