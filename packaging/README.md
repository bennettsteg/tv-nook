# packaging

Everything that turns the repository into the single TV Nook `.deb` for Ubuntu Server 26.04 LTS
(architecture-independent, bare metal or an unprivileged Proxmox LXC).

| File | What it is |
| --- | --- |
| `control` | The package description. `Depends` has `brave-browser` (hard) and what the session runs: `sway`, `seatd`, `foot`, `wireplumber` and PipeWire, the GTK4 Python bindings, `python3-tldextract`, `sudo`, polkit, `dbus-user-session`, a font. `Version: @VERSION@` is filled in by the build. |
| `conffiles` | The two conffiles: `/etc/tv-nook/tv-nook.conf` and `/etc/tv-nook/sway.conf`. dpkg keeps the owner's edits to them on upgrade. |
| `tv-nook.service` | The systemd service: Sway as the `tv` user, `Restart=on-failure`, after seatd and logind. The same file on every machine; `tv-nook-install` adds a drop-in with what differs. |
| `tv-nook-install` | The idempotent install script (installed as `/usr/lib/tv-nook/tv-nook-install`). All the real work. |
| `tv-nook-setup-hardware` | The separate one-time hardware setup command (installed as `/usr/sbin/tv-nook-setup-hardware`). No package script runs it. See "The hardware setup command". |
| `postinst`, `prerm`, `postrm` | The dpkg hooks. `postinst` only calls `tv-nook-install`; `prerm` stops the service; `postrm` cleans up on removal and purge. |
| `build-deb.sh` | Builds the `.deb` from the repository with `dpkg-deb` (no debhelper). `packaging/build-deb.sh [--dev] [--version V] [--output DIR]` prints the path; the default folder is `dist/`. `--dev` appends `+dev<UTC time>` to the version: it sorts after the release it is based on and after the previous dev build, so apt always installs it (used by `install.sh`). |
| `check-shell.sh` | Runs ShellCheck on every shell script git knows (first line is a bash or sh shebang, so files such as `postinst` count and Python files do not). `--list` only prints the files. CI and developers run the same command. |
| `test-package.sh` | The package test: builds the `.deb`, installs, reinstalls, removes and purges it with the real `dpkg` into a scratch folder. See "Testing". |

## Where every file ends up

| In the repository | In the package |
| --- | --- |
| `launcher/tvnook/*.py` (not `fake_runner.py`, a test double) | `/usr/lib/python3/dist-packages/tvnook/` (owned by root, so the root Policy helper can trust it) |
| `launcher/scripts/tv-nook-policy-helper`, `tv-nook-respawn` | `/usr/lib/tv-nook/` (0755) |
| `packaging/tv-nook-install` | `/usr/lib/tv-nook/tv-nook-install` (0755) |
| `packaging/tv-nook-setup-hardware` | `/usr/sbin/tv-nook-setup-hardware` (0755) |
| `data/proxmox/*.example` | `/usr/share/tv-nook/proxmox/` (the Proxmox host examples) |
| `packaging/tv-nook.service` | `/usr/lib/systemd/system/tv-nook.service` |
| `config/tv-nook.conf`, `config/sway.conf` | `/etc/tv-nook/` (conffiles) |
| `data/policy/policy-base.json` | `/usr/share/tv-nook/policy-base.json` (the static Policy, replaced on every upgrade) |
| `data/wallpaper/wallpaper.png`, `data/icons/*.png` | `/usr/share/tv-nook/wallpaper.png`, `/usr/share/tv-nook/icons/` |
| `data/sudoers/tv-nook`, `data/polkit/50-tv-nook.rules` | `/usr/share/tv-nook/sudoers`, `/usr/share/tv-nook/polkit.rules`: templates for the user `tv` |
| `LICENSE` | `/usr/share/doc/tv-nook/copyright` |

`/var/lib/tv-nook/` (the Tiles file and the icons) is not in the package: the install script creates
the folder, owned by the `tv` user. The Tiles file is the owner's and no package step creates, changes
or deletes it.

## What `tv-nook-install` does

It runs from `postinst` after every install and upgrade, and the owner can run it by hand
(`sudo /usr/lib/tv-nook/tv-nook-install`), which is how a changed `TV_USER` or `TV_TTY` is picked up.
Every step first checks whether it is already done, so a second run changes nothing.

1. **User.** Created only if missing (home, `/bin/bash`, no password, the audio, video, render, input
   and seat groups that exist). An existing user is never changed.
2. **Folders.** `/var/lib/tv-nook` and `/var/lib/tv-nook/icons`, owned by the user; the Brave managed-policy folder.
3. **Lingering** for the user (`loginctl enable-linger`, or its file if logind is not reachable), so
   `/run/user/<uid>` exists at boot.
4. **Sudoers and polkit rules**, written for `TV_USER` from the templates. The sudoers file is checked
   with `visudo -c` first and never installed if invalid.
5. **Service.** `systemd-detect-virt --container` decides: exit 1 ("none") is bare metal, anything else
   is treated as a container (the same rule as `launcher/tvnook/container.py`). It writes the drop-in
   `/etc/systemd/system/tv-nook.service.d/10-tv-nook.conf` from `tv-nook.conf`:
   the user, `XDG_RUNTIME_DIR`, `Requires=` and `After=user-runtime-dir@<uid>.service` (waiting for the
   runtime directory), and
   * **bare metal:** `LIBSEAT_BACKEND=logind` and `PAMName=login` (a login PAM session);
   * **container:** `LIBSEAT_BACKEND=seatd`, `Wants=seatd.service`, plus a seatd drop-in
     `/etc/systemd/system/seatd.service.d/tv-nook.conf` with `SEATD_VTBOUND=0`, and seatd enabled. The
     seatd drop-in is deleted again if the machine later turns out to be bare metal;
   * **TTY:** only if `TV_TTY` is not empty: `TTYPath`, `Conflicts=getty@<tty>.service` and the
     usual `TTYReset`/`TTYVHangup`/`TTYVTDisallocate`/`StandardInput=tty-fail`/`UtmpIdentifier`.
     Bare metal needs it; in a container it is there only if the config file asks.

   The service is **enabled but not started**: it would take over the screen, so start it with
   `systemctl start tv-nook` or reboot (after the hardware setup, for a container).
6. **Policy.** Runs the root Policy helper last, so a bad Tiles file cannot stop the steps above.
   If the helper fails the script exits non-zero, dpkg leaves the package half-configured and says
   why, and the previous Policy is untouched. Fix the Tiles file and run
   `sudo dpkg --configure -a` (or `tv-nook-install`).

Only generic, reversible steps are here. The `/run/udev` mount, the HDMI sound output and unmute, and
the Proxmox host side belong to the separate hardware setup command (next section).

The script reads its paths relative to `${DPKG_ROOT:-}` (Debian's own convention) so tests can
install into a scratch folder. The commands that act on the running machine are not redirected; the
tests put stand-ins first on `PATH`. The one other test hook is `TV_NOOK_POLICY_HELPER`: only when
`DPKG_ROOT` is set, it names a stand-in for the Policy helper, because the real helper's paths are
fixed on purpose (ADR-0003). With `DPKG_ROOT` empty it is ignored.

## The hardware setup command

`tv-nook-setup-hardware` is the one-time, machine-specific part that is kept out of the package on
purpose: `postinst` never calls it, so an upgrade cannot touch `fstab` or the audio hardware. The
owner runs it (`sudo tv-nook-setup-hardware`); the Proxmox host side it cannot do is in
`data/proxmox/README.md`, with the step-by-step order.

| Command | Does |
| --- | --- |
| `sudo tv-nook-setup-hardware` | Applies, as below. Safe to repeat. |
| `sudo tv-nook-setup-hardware --undo` | Takes the changes back. Also safe to repeat. |
| `tv-nook-setup-hardware --proxmox` | Prints the host's container lines and udev rule with the **detected** group ids (`getent group`), card, device and remote ids filled in. Changes nothing, needs no root. |
| `--card N`, `--device N` | Override `TV_HDMI_CARD` / `TV_HDMI_DEVICE` from `tv-nook.conf` (options beat the file, the file beats the built-in `0` and `3`). |
| `--volume PERCENT`, `--udev-source DIR` | The level for Master/PCM (default 100), and where the host shares `/run/udev` (default `/mnt/host-udev`). |
| `--host-id-offset N` | With `--proxmox`: the host id that is the container's id 0 (default 100000, Proxmox's default mapping), for a custom idmap. |

Applying does three things:

1. **`/run/udev` mount (containers only).** A marked block in `/etc/fstab` bind-mounts the folder the
   Proxmox host shares (read-only, `nofail`) onto `/run/udev`, and it is mounted now. Only that block is
   ever added or removed, and a half-written block is refused, never guessed at. On bare metal
   `/run/udev` is the real one and nothing is mounted. If the host share is not there yet it warns,
   still writes the block, and the next run mounts it.
2. **HDMI sound output.** `~/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf` of the `tv` user
   defines one output on ALSA `hw:CARD,DEVICE`, so sound does not depend on the container finding the
   card through udev. The file is rewritten when the card or device changes.
3. **Unmute and store.** `amixer` unmutes the card's `IEC958`, `Master` and `PCM` controls (and sets
   the level on the last two), then `alsactl store` keeps it across reboots. The first time, the old
   `asound.state` is copied to `/var/lib/tv-nook/hardware-setup/` so `--undo` can put it back.

Every step compares with what is there already, so the second run changes no file, mounts nothing
twice and removes nothing. Bad options, a missing `tv` user or a damaged fstab block are refused
before anything changes. Problems that only the hardware can cause (no host share yet, a sound card
that cannot be read, the user missing from the audio/video/render/input groups) are warnings: the
command finishes and says what is left. It never downloads anything and never touches the user, the
Tiles or the package files.

`DPKG_ROOT` works as in `tv-nook-install`, so `launcher/tests/test_setup_hardware.py` runs the real
script in a scratch folder with stand-ins for `mount`, `amixer`, `alsactl`, `getent` and friends,
and checks the files it leaves and the commands it issues (apply, rerun, undo, overrides, bare
metal, warnings, bad input, detected group ids). `launcher/tests/test_hardware_files.py` checks the
promises visible in the files.

### Open questions (one TODO, one place each)

* **udev mount in lxc**, the TODO in `tv-nook-setup-hardware` only: is the fstab bind mount of the host's
  share the right way to get `/run/udev` in the container, or does systemd's own tmpfs on `/run`
  get in the way.
* **hdmi unmute controls**, the TODO in `tv-nook-setup-hardware` only: which ALSA controls actually
  unmute HDMI on the target GPU.
* **remote input access**, the TODO in `data/proxmox/99-tv-nook-remote.rules.example` only: is the numeric
  group in the udev rule enough for the `tv` user to read the remote.

## Install, upgrade, remove, purge

* **Install without Brave.** `apt install ./tv-nook_*.deb` refuses before unpacking anything and says
  `tv-nook : Depends: brave-browser but it is not installable`. (`dpkg -i` unpacks but leaves the
  package unconfigured, so no script runs and nothing is created.) Add Brave's apt repository first;
  the root `README.md` shows how. The package never downloads anything.
* **Upgrade.** The static Policy, the program files and the templates are replaced. The two conffiles
  keep the owner's edits (dpkg asks only if both the owner and the package changed them). The install
  script runs again, changes nothing that is already right and rebuilds the generated Policy.
* **Remove.** `prerm` stops and disables the service. `postrm` deletes the generated Policy
  `/etc/brave/policies/managed/tv-nook.json` **and says so** (Brave is then no longer restricted),
  and removes the sudoers rule, the polkit rule and the drop-ins we wrote. The config files stay.
  Removing those rules goes beyond "delete the generated Policy" on purpose: a removed package must
  not leave behind a root-helper sudo right or a reboot right for the `tv` user (the helper it points
  at is gone). The Tiles, icons and Profiles are never touched.
* **Purge.** dpkg also deletes the conffiles, so edits to `tv-nook.conf` and `sway.conf` go; leftover
  `*.dpkg-old` style files and the empty `/etc/tv-nook` are tidied.
* **Never deleted by anything:** the `tv` user, its home, the Profiles (inside the home), the Tiles
  file and the icons in `/var/lib/tv-nook`. Nothing reverses what the hardware setup command changed
  except that command itself (`tv-nook-setup-hardware --undo`).

## Why it is built this way

* **No debhelper.** One `dpkg-deb --build` over a staged folder is short enough to read in full, runs
  anywhere `dpkg-deb` exists (WSL, an Ubuntu container, CI) and needs no extra build tools.
  Because of that the conffiles are listed by hand in `conffiles`.
* **A drop-in written at install time.** systemd reads `User=` and the TTY settings from the unit
  file, not from `tv-nook.conf`, and whether a TTY is used decides several directives. The static unit
  therefore has a safe default (`User=tv`, never root) and the install script writes the rest.
* **The helper runs last, and fails loudly.** A Tiles file the helper refuses would otherwise leave
  Brave without a Policy unnoticed on a first install; on an upgrade the old Policy stays in place.
* **The config file is sourced as shell, as root.** `tv-nook-install` and `tv-nook-setup-hardware`
  `source` `/etc/tv-nook/tv-nook.conf` and then check every value against the patterns of
  `launcher/tvnook/config.py` (a test keeps the two in step). It is a root-owned conffile, so only root
  can put code in it; the alternative, a second parser in bash, would be more code to get wrong.
* **Two self-contained scripts, with a little repeated shell.** `say`, `die`, `cleanup` and `new_temp` exist
  in both `tv-nook-install` and `tv-nook-setup-hardware` (their messages even carry different
  prefixes). A shared sourced library was considered and left out: the setup command lives in
  `/usr/sbin`, the install script in `/usr/lib/tv-nook`, and the tests run both from the repository
  against a scratch root, so one library would need three lookup rules for about thirty lines, and
  each script can be read and run on its own. Revisit if a third script appears.
* **Long scripts stay whole for now.** `tv-nook-setup-hardware` (about 540 lines), `tv-nook-install`
  (about 310), `test-package.sh` and `launcher/tests/test_icons.py` each do one job top to bottom, with
  the section headings of this README as their table of contents; splitting them would only move
  code between files that must be read together. `settings_model.py` and `launcher.py` are likewise
  kept as one file each because the GTK part is deliberately thin. Split along the existing section
  headings when one of them grows by another page.
* **`test-package.sh` builds `bash -c` strings** around the `.deb` path. It is test-only, the paths
  come from its own scratch folder; nothing outside the test reaches it.
* **Python is not byte-compiled by the package.** The files are root-owned, so the `tv` user cannot
  write `__pycache__` next to them; Python simply compiles in memory at start. Nothing is left over
  for removal to clean up.

## Testing

`test-package.sh` is the "install script run twice" seam of the spec, and a little more. It builds the
`.deb`, then uses the real `dpkg` with `--root` into a scratch folder (no chroot, no root rights, safe
on a development machine; needs dpkg 1.21.2+ for `--force-script-chrootless`). Commands that would
change the machine (`useradd`, `chown`, `loginctl`, `systemctl`, `systemd-detect-virt`, `visudo`, and
`curl`, `wget`, `apt` which must never be called) are stand-ins that only write a log. It checks:

* the package: Brave dependency, architecture, conffiles, root-owned Python, no test double;
* installing without Brave is refused and nothing is configured;
* a first install on bare metal: the user, lingering, rules, drop-in, Policy, shipped files, the Tiles
  file untouched; then **the install script run a second time changes nothing** (a listing of every
  file with its mode and hash is identical, no `useradd`/`enable`/`daemon-reload` was issued) and the
  Tiles file is byte for byte and timestamp for timestamp the same;
* an upgrade over an edited install keeps the edited conffiles, restores the static Policy, leaves the
  Tiles file;
* an existing user is not changed; a container gets seatd and its drop-in; no TTY in the config means
  no TTY lines; a bare-metal machine loses a leftover seatd drop-in; an unclear detection counts as a
  container; another `TV_USER` changes the sudoers and polkit rules; bad config values and an invalid
  sudoers rule are refused; a failing Policy helper leaves the package half-configured;
* the hardware setup command and the Proxmox examples are shipped, and installing runs none of it
  (no `mount`, `amixer`, `alsactl`, no `fstab`);
* removal and purge as described above, keeping the user, Profiles and Tiles.

If `python3-tldextract` is installed, the Policy helper stand-in runs the real Policy builder on the
scratch folder; otherwise it writes a marker file (the Tiles-to-Policy seam has its own tests).
`pytest` runs this script through `launcher/tests/test_package_install.py` and skips where bash or
dpkg is missing (plain Windows); `launcher/tests/test_package_files.py` checks the files as text and
runs everywhere. Run it in an Ubuntu container for the closest match to the real machine.

## The development install and the release

The root `install.sh` is not a second implementation of these steps: it runs `build-deb.sh --dev`
and `apt-get install` on the result, so `tv-nook-install` (through `postinst`) does the same work
as for a released package. It is the only thing that adds Brave's apt repository, after printing
what it adds and asking; the package never does (a test fails if any other file mentions the
repository). A `v<version>` tag builds the release `.deb` in CI (`.github/README.md`).

## Open question (one TODO, one place)

The TTY-in-LXC TODO, in `tv-nook-install` only: does the service need a real TTY in the unprivileged LXC?
Test with `TV_TTY="tty1"` and with `TV_TTY=""` and keep what works. A test checks it appears once.
