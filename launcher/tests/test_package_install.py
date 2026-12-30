import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent.parent / "packaging" / "test-package.sh"
SKIPPED = 77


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
