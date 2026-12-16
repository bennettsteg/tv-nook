# container

Everything that only matters when TV Nook runs in a **container** (an unprivileged Proxmox LXC).
On a mini PC or a virtual machine you can ignore this folder: nothing in it is needed, and the
package installs it harmlessly. Everything outside this folder works on a full machine.

| Item | What it is | Installed as |
| --- | --- | --- |
| `tv-nook-setup-container` | The one-time container command: bind-mounts the host's udev folder on `/run/udev` (an `/etc/fstab` block), and prints the Proxmox host lines with the detected group ids (`--proxmox`). Safe to repeat, `--undo` takes it back. It does nothing on a machine that is not a container. | `/usr/sbin/tv-nook-setup-container` |
| `proxmox/` | The Proxmox **host** side: example container config lines and the host's udev rule for the remote, plus the numbered steps in order. See its README. | `/usr/share/tv-nook/container/proxmox/` |
| `checklist-container.md` | The manual checklist for the container command and the Proxmox host steps (needs the real LXC). | not installed |

The tests are `launcher/tests/test_setup_container.py` (the command, run in a scratch root) and
`launcher/tests/test_container_files.py` (the examples and the package wiring). Both share
`launcher/tests/setup_machine.py` with the full-machine setup tests.

## What is not in this folder, and why

The sound setup (`packaging/tv-nook-setup-hardware`: the HDMI output, unmute, level) is **not**
container-specific: it is the same on any machine, so it stays with the shared packaging.

A few container differences are a handful of lines inside files that every machine uses. Splitting
them out would only make the shared files harder to follow, so they stay where they are and are
listed here. Each branches on one answer, `systemd-detect-virt --container` (a virtual machine
counts as a full machine: "none"; anything unclear counts as a container):

| Where | What differs in a container |
| --- | --- |
| `packaging/tv-nook-install` (marked `CONTAINER ONLY`) | seatd instead of logind: `LIBSEAT_BACKEND=seatd`, `Wants=seatd.service` in the service drop-in, a seatd drop-in with `SEATD_VTBOUND=0`, and seatd enabled. A full machine gets `LIBSEAT_BACKEND=logind` and `PAMName=login`, and a leftover seatd drop-in is removed. |
| `packaging/tv-nook.service` | `After=... seatd.service`: ordering only, ignored where seatd is not installed. |
| `packaging/control`, `packaging/postrm` | `seatd` is a dependency; the purge removes the seatd drop-in. |
| `launcher/tvnook/container.py`, `settings_model.py` | The Settings Wi-Fi page is hidden in a container (the network belongs to the host). |
| `config/tv-nook.conf` | `TV_TTY=""` (no console) is meant for a container; a full machine keeps `tty1`. `TV_REMOTE_VENDOR_ID` and `TV_REMOTE_PRODUCT_ID` feed the Proxmox host's udev rule (and `tvnook.remote`). |

## Running it

Inside the container, in this order (the long version is `proxmox/README.md`):

1. `sudo tv-nook-setup-container`, then `tv-nook-setup-container --proxmox` to print the host lines.
2. Apply the printed lines on the Proxmox host and restart the container.
3. `sudo tv-nook-setup-container` again (it mounts `/run/udev` now), then `sudo tv-nook-setup-hardware`
   for the sound.

The fstab block it writes uses the same marker lines as before this command was split out of
`tv-nook-setup-hardware`, so a container that already has the block keeps working and never gets
a second one. Take it back with `sudo tv-nook-setup-container --undo` (the old
`tv-nook-setup-hardware --undo` no longer touches fstab).

## Open questions

Three questions are answered only on a real LXC: "udev mount in lxc" (a TODO in
`tv-nook-setup-container`), "remote input access" (a TODO in `proxmox/99-tv-nook-remote.rules.example`)
and "tty in lxc" (a TODO in `packaging/tv-nook-install`). Each is written once, in the place named.
