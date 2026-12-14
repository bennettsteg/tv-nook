# Manual checklist: dev install script and CI

Steps 1 to 3 run anywhere. Steps 4 to 12 need an Ubuntu Server 26.04 machine you can break (bare
metal, a VM or the Proxmox LXC; for the LXC do the hardware setup first, see the separate hardware
setup command). Steps 13 to 18 need the repository on GitHub. ShellCheck could not be run when the
script was written (no shellcheck on the Windows development machine), so step 2 is the first real
run of it.

## Without a machine

1. `pytest`, `ruff check .` and `ruff format --check .` pass. On Linux or WSL the new tests run
   too (`test_install_script.py` needs bash, its last test also `dpkg-deb`).
2. On Linux, WSL or Docker with ShellCheck installed: `packaging/check-shell.sh` prints
   `checking <n> shell scripts` and `clean`. Fix anything it reports (this is the one thing never
   run during development). `packaging/check-shell.sh --list` shows `install.sh` and the files in `packaging/`
   among them, plus `launcher/scripts/tv-nook-respawn`, and not `tv-nook-policy-helper` (Python).
3. `packaging/build-deb.sh --dev` prints `dist/tv-nook_<version>+dev<14 digits>_all.deb`, and doing
   it again a second later prints a different, higher version.

## The dev install script

4. On a machine **without** Brave's repository, `./install.sh` builds the package and then stops with
   the plan before changing anything: the key address, `/usr/share/keyrings/brave-browser-archive-keyring.gpg`,
   `/etc/apt/sources.list.d/brave-browser-release.list`, the one `deb [signed-by=...]` line and
   `apt-get update`, and asks `[y/N]`.
5. Answer `n` (or just Enter). It exits with an error saying nothing was installed. Check:
   `ls /etc/apt/sources.list.d /usr/share/keyrings` shows no Brave file, `dpkg -l tv-nook` finds
   nothing, `dist/` holds the built `.deb`. Run it again with input closed (`./install.sh </dev/null`):
   the same, it counts as "no".
6. Run `./install.sh` and answer `y`. It downloads the key, writes the source file (contents are
   exactly the printed line), runs `apt-get update`, then installs the `.deb`. The output includes
   the package's own lines (`bare metal: using logind` or `container: using seatd`, `created user tv`,
   `enabled lingering`, `built the browser Policy`). `dpkg -l tv-nook` shows a `+dev` version.
7. Run `./install.sh` again. It asks nothing (Brave is already installable), the sources are
   untouched (`ls -l /etc/apt/sources.list.d` unchanged), the install finishes, and
   `tv-nook-install` reports the user, lingering and rules as already done. The Tiles file in
   `/var/lib/tv-nook` is byte for byte unchanged.
8. **Same steps as the package.** On a second machine (or after `sudo apt purge tv-nook`) install
   the released form instead: `packaging/build-deb.sh`, then `sudo apt install ./dist/tv-nook_<version>_all.deb`.
   The results are the same: `dpkg -L tv-nook` lists the same files, and `systemctl cat tv-nook`, `sudo
   cat /etc/sudoers.d/tv-nook` and `/etc/polkit-1/rules.d/50-tv-nook.rules` are identical to what the
   dev install produced.
9. On a machine where Brave is already installed from its own repository, `./install.sh` never
   prints the Brave question and does not modify apt sources.
10. Edit a Python file under `launcher/tvnook`, run `./install.sh` again: the installed copy in
    `/usr/lib/python3/dist-packages/tvnook` has the edit (the new `+dev` version is always an upgrade).
11. Run it as a user without sudo rights: it says so (`sudo not found`) or stops at the first
    privileged command with sudo's message, having changed no apt source. Run as root it works
    without sudo, but `dist/` is then root-owned, so run it as your own user.
12. `grep -rn "brave-browser-apt-release" . --exclude-dir=.git` finds the address only in
    `install.sh`, the root `README.md`, `launcher/tests/` and `.github`/`docs` text. Never in
    `packaging/`, `launcher/scripts/` or `.github/workflows/`.

## CI

13. Push a branch. On GitHub, Actions shows the `CI` run with the `checks` job (ruff, ruff format,
    ShellCheck, pytest) green, and no `release` job.
14. Push a commit with a deliberate `ruff` error (an unused import). `checks` goes red at the ruff
    step. Push a shell script with an unquoted variable: red at ShellCheck. Remove both.
15. Open a pull request: the same checks run on it.
16. Push the tag `v<version in pyproject.toml>`. After `checks`, the `release` job builds the `.deb`:
    its log shows `dpkg-deb --info` with `Architecture: all` and `Depends:` starting with
    `brave-browser`. The run has a `tv-nook-deb` artifact, and the release for the tag lists the
    `.deb` as an asset.
17. Push a tag that differs from `pyproject.toml` (for example `v9.9.9`). The `release` job fails at
    "The tag must name the version in pyproject.toml" and builds nothing.
18. Download the released `.deb`, `sudo apt install ./tv-nook_<version>_all.deb` on a machine with
    Brave's repository: it installs as in step 8.
