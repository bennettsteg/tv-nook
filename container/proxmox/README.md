# container/proxmox

The Proxmox **host** side of running TV Nook in an unprivileged LXC. Only needed for a container;
on a mini PC or a virtual machine none of this applies (see `container/README.md`). The package
cannot apply any
of this (it runs inside the container, and the host config is out of its reach), so it ships two
example files and the steps below. Out of scope on purpose: applying them for you.

| File | What it is | Installed as |
| --- | --- | --- |
| `lxc.conf.example` | Lines for the container's config on the host: device lines for the GPU and the HDMI sound card, the cgroup allow rules, and the `/dev/input` and `/run/udev` mounts. | `/usr/share/tv-nook/container/proxmox/lxc.conf.example` |
| `99-tv-nook-remote.rules.example` | The host's udev rule that lets the container read the remote's receiver. | `/usr/share/tv-nook/container/proxmox/99-tv-nook-remote.rules.example` |

Both contain `@NAME@` words (`@VIDEO_GID@`, `@HDMI_CARD@` ...). Inside the container,
`tv-nook-setup-container --proxmox` prints both files with those filled in from what it finds there,
so no group id is ever copied from somebody else's machine. To fill them in by hand, the comment at
the top of each file says where every value comes from.

## Steps

Inside the container (after `apt install ./tv-nook_*.deb`, see the root `README.md`):

1. `sudo tv-nook-setup-container` for the first pass. It has no host share to mount yet, so it warns
   about `/mnt/host-udev`; that is expected. `sudo tv-nook-setup-hardware` (the HDMI sound output,
   the same on every machine) can be run now too.
2. `aplay -l` shows the HDMI sound card and device. If they are not `0` and `3`, set
   `TV_HDMI_CARD` and `TV_HDMI_DEVICE` in `/etc/tv-nook/tv-nook.conf` (or pass `--card` and
   `--device` each time).
3. Find the remote receiver's USB ids with `lsusb` **on the host** (`ID 1a2b:3c4d` means vendor
   `1a2b`, product `3c4d`) and put them in `TV_REMOTE_VENDOR_ID` and `TV_REMOTE_PRODUCT_ID`.
4. `tv-nook-setup-container --proxmox` prints the two files filled in.

On the Proxmox host:

5. Append the first part to `/etc/pve/lxc/<container id>.conf`. Check `ls /dev/dri /dev/snd` first:
   the `card0`, `renderD128` and sound numbers must exist on the host. The `devN:` lines need
   Proxmox 8.1 or newer.
6. Save the second part as `/etc/udev/rules.d/99-tv-nook-remote.rules` and run
   `udevadm control --reload && udevadm trigger --subsystem-match=input`.
7. Stop and start the container (a restart from the Proxmox page is enough).

Back inside the container:

8. `sudo tv-nook-setup-container` again: now it mounts the host's udev folder on `/run/udev`. Run
   `sudo tv-nook-setup-hardware` too if you have not (HDMI sound output and unmute). Then
   `sudo systemctl start tv-nook` or reboot.

`tv-nook-setup-container --undo` takes back the `/run/udev` mount inside the container (and
`tv-nook-setup-hardware --undo` the sound setup). The host files are yours to remove.

## How the pieces fit

* **Device lines, not folder mounts, for the GPU and sound.** An unprivileged container sees host
  files as owned by `nobody`. A `devN: path,gid=N` line makes that device node belong to a group
  the container knows, which is why the gids must be the container's own (the setup command reads
  them with `getent`).
* **The remote** is read through the shared `/dev/input` folder. Group ids inside an unprivileged
  container are the host's id minus 100000 (Proxmox's default mapping), so the udev rule gives the
  remote's event files to the host group `100000 + <container input gid>`. With a custom idmap run
  `tv-nook-setup-container --proxmox --host-id-offset N` to use another offset.
* **What is detected and what is not.** Group ids (from `getent`), the sound card and device (from
  `--card` / `--device` or the config) and the remote's ids are filled in. The device node names
  `/dev/dri/card0` and `/dev/dri/renderD128` stay as typical values, a deliberate decision: they
  are names on the host, which the container cannot see, so check them with `ls /dev/dri` there.
* **`/run/udev`.** The container does not run udev, but Sway's input library reads udev's database
  to learn which input device is a keyboard. The host shares `/run/udev` read-only at a spare
  place (`mnt/host-udev`), and `tv-nook-setup-container` bind-mounts it onto `/run/udev` from `/etc/fstab`
  (a marked block, removed by its `--undo`). It is not mounted straight onto `/run/udev` by the host
  because systemd mounts its own tmpfs on `/run` and could hide it.
* **Sound output.** Not part of the container command: `tv-nook-setup-hardware` writes a small
  PipeWire config in the `tv` user's home that defines one output on `hw:CARD,DEVICE`, so the sound
  does not depend on the machine (or container) detecting the card by udev. It then unmutes the
  card's controls with `amixer` and stores the level with `alsactl`, once; a copy of the previous
  ALSA state is kept for its `--undo`.

## Open question

Written as one TODO and nowhere else: "remote input access", in
`99-tv-nook-remote.rules.example`. "udev mount in lxc" lives in `container/tv-nook-setup-container`,
and "hdmi unmute controls" in `packaging/tv-nook-setup-hardware` (see `packaging/README.md`).
