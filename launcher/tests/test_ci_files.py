"""Tests for the tooling around the package: the CI workflow and the shell-script lister.

The workflow cannot run here (it needs GitHub), so it is read as text for what the ticket
promises: ruff, ShellCheck and pytest on every push, and a tagged release builds the `.deb`.
`packaging/check-shell.sh --list` is run for real (needs bash and git) to prove that every
shell script in the repository is covered by the ShellCheck step, including new ones. The last
tests read the repository for the one rule that matters for safety: only `install.sh` may add
Brave's apt repository. Everything runs on plain Windows with Git for Windows.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
BASH = shutil.which("bash")
GIT = shutil.which("git")


def workflow():
    return WORKFLOW.read_text(encoding="utf-8")


def job(name):
    """The text of one top-level job of the workflow (two-space indented key under `jobs:`)."""
    match = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", workflow(), re.S | re.M)
    assert match, f"no job named {name}"
    return match.group(1)


def test_every_push_and_pull_request_runs_the_checks():
    on = re.search(r"^on:\n(.*?)(?=^\S)", workflow(), re.S | re.M).group(1)

    assert re.search(r"^  push:", on, re.M)
    assert re.search(r"^  pull_request:", on, re.M)
    # "Every push" means every branch. Naming only `tags` would turn branch pushes off.
    push_block = on.split("pull_request:")[0]
    assert re.search(r"branches:\s*\n\s*- ['\"]\*\*['\"]", push_block)


def test_the_checks_job_runs_ruff_shellcheck_and_pytest():
    checks = job("checks")

    assert "ruff check ." in checks
    assert "ruff format --check ." in checks
    assert "packaging/check-shell.sh" in checks
    assert "pytest" in checks
    assert "if:" not in checks  # not conditional: runs on every push


def test_a_tagged_release_builds_the_deb_after_the_checks_pass():
    release = job("release")
    triggers = workflow().split("jobs:")[0]

    assert re.search(r"tags:\s*\n\s*- ['\"]?v\*", triggers)
    assert "startsWith(github.ref, 'refs/tags/v')" in release
    assert "needs: checks" in release
    assert "packaging/build-deb.sh" in release
    assert "upload-artifact" in release
    # The one-command install downloads these two names from the latest release.
    assert "dist/tv-nook.deb" in release and "dist/install.sh" in release


def test_the_release_refuses_a_tag_that_does_not_match_the_version_in_pyproject():
    release = job("release")

    assert "pyproject.toml" in release
    assert "GITHUB_REF_NAME" in release


def test_only_the_release_job_may_write_to_the_repository():
    text = workflow()

    assert re.search(r"^permissions:\n  contents: read", text, re.M)
    assert "contents: write" in job("release")
    assert "contents: write" not in job("checks")


@pytest.mark.skipif(BASH is None or GIT is None, reason="needs bash and git")
def test_the_shellcheck_step_covers_every_shell_script_in_the_repository():
    result = subprocess.run(
        [BASH, (REPO / "packaging" / "check-shell.sh").as_posix(), "--list"],
        capture_output=True,
        text=True,
        cwd=REPO,
        env=os.environ,
        check=False,
    )
    covered = set(result.stdout.split())

    assert result.returncode == 0, result.stderr
    # Files with and without a .sh name, found by their first line.
    assert {
        "install.sh",
        "packaging/build-deb.sh",
        "packaging/test-package.sh",
        "packaging/check-shell.sh",
        "packaging/tv-nook-install",
        "packaging/postinst",
        "packaging/prerm",
        "packaging/postrm",
        "launcher/scripts/tv-nook-respawn",
    } <= covered
    # The Python helper and the markdown are not shell.
    assert "launcher/scripts/tv-nook-policy-helper" not in covered
    assert not any(name.endswith((".md", ".py", ".png")) for name in covered)


def test_the_dev_install_script_is_bash_with_unix_line_endings():
    raw = (REPO / "install.sh").read_bytes()

    assert raw.startswith(b"#!/bin/bash\n")
    assert b"\r" not in raw


def test_the_dev_install_script_is_executable_in_git():
    if GIT is None:
        pytest.skip("needs git")
    listing = subprocess.run(
        [GIT, "ls-files", "--stage", "install.sh"],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=True,
    ).stdout

    assert listing.startswith("100755 ")


def scripts_and_code():
    """Every tracked-looking text file that can run: scripts, Python, workflows, the service."""
    skip_dirs = {".git", ".venv", ".claude", "dist", "build", "__pycache__", ".pytest_cache"}
    for folder, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in skip_dirs and not d.endswith(".egg-info")]
        for name in files:
            path = Path(folder) / name
            if path.suffix in {".md", ".png", ".pyc"} or path.name == "LICENSE":
                continue
            yield path


def test_only_the_dev_install_script_adds_braves_apt_repository():
    # The package depends on Brave and never adds a repository; neither does CI, the other
    # scripts or the Python code. Tests that mention the address are the only exception, and the
    # development Dockerfile: it builds a throwaway test image and never touches a real machine.
    adders = re.compile(r"sources\.list|brave-browser-apt-release|brave-browser-archive-keyring")
    offenders = []
    for path in scripts_and_code():
        relative = path.relative_to(REPO).as_posix()
        if relative in {"install.sh", "launcher/tests/test_install_script.py", "dev/Dockerfile"}:
            continue
        if relative == "launcher/tests/test_ci_files.py":
            continue
        if adders.search(path.read_text(encoding="utf-8", errors="ignore")):
            offenders.append(relative)

    assert offenders == []


def test_the_dev_install_script_asks_before_it_touches_apt_sources():
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))

    prompt = code.index("read -r answer")
    # Every command that changes apt sources comes after the question.
    assert code.index("as_root curl") > prompt
    assert code.index("as_root tee") > prompt
    assert code.index("as_root apt-get update") > prompt
