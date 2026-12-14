# Manual checklist: hardware setup command and Proxmox host

Steps 1 and 2 run anywhere (plain Windows too). Steps 3 to 6 need a Linux shell. The rest are on
the real **unprivileged Proxmox LXC** (with the TV on HDMI) and then on bare metal. Before the
LXC steps, install the `.deb` as in `docs/checklist-packaging.md`.

## Checks that need no hardware

1. `pytest`, `ruff check . --exclude .claude` and `ruff format --check . --exclude .claude` pass.
   (`launcher/tests/test_setup_hardware.py` is skipped where there is no bash.)
2. `packaging/check-shell.sh` is clean; it finds `packaging/tv-nook-setup-hardware` by its shebang
   (run it in WSL or Docker; where shellcheck is missing, `bash -n packaging/tv-nook-setup-hardware`
   at least parses).
3. `packaging/build-deb.sh` then `dpkg-deb -c dist/tv-nook_*_all.deb` lists
   `./usr/sbin/tv-nook-setup-hardware` (mode `-rwxr-xr-x`) and two files in
   `./usr/share/tv-nook/proxmox/`. `dpkg-deb -I` shows no new `postinst` call to it.
4. `packaging/test-package.sh` still passes.

## Proxmox host and container

5. In the container, `sudo tv-nook-setup-hardware` the first time (before the host steps) prints a
   warning about `/mnt/host-udev` and finishes with `finished with 1 warning`, not an error.
6. `aplay -l` in the container (after step 8 has passed the devices in) lists the HDMI card. If it is
   not card 0 device 3, set `TV_HDMI_CARD` and `TV_HDMI_DEVICE` in `/etc/tv-nook/tv-nook.conf`.
7. On the host, `lsusb` shows the remote's receiver; put its ids in `TV_REMOTE_VENDOR_ID` and
   `TV_REMOTE_PRODUCT_ID` in the container's config. `tv-nook-setup-hardware --proxmox` (no sudo)
   prints two blocks. The gids in the `dev` lines equal `getent group video render audio` in the
   container, and no `@NAME@` is left over.
8. Do the host steps of `data/proxmox/README.md` (container config lines, udev rule, reload udev),
   then stop and start the container. On the host, `ls -l /dev/input/event*` shows the remote's
   event files with the group `100000 + <container input gid>`.
9. In the container: `ls -l /dev/dri /dev/snd /dev/input` show the nodes with the `video`,
   `render`, `audio` and `input` groups (not `nogroup`).

## The command in the container

10. `sudo tv-nook-setup-hardware` finishes with `done`. `grep -n tv-nook /etc/fstab` shows one
    block of three lines (the two comments and `/mnt/host-udev /run/udev none bind,ro,nofail 0 0`);
    `findmnt /run/udev` shows it mounted read-only, and `ls /run/udev/data | head` is not empty.
11. `cat ~tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf` names `hw:0,3` (or your card
    and device). After a reboot (or `sudo systemctl restart user@$(id -u tv).service`),
    `sudo -u tv XDG_RUNTIME_DIR=/run/user/$(id -u tv) wpctl status` lists "HDMI (TV Nook)" under
    Sinks, and the Settings Sound page shows it.
12. `amixer -c 0 scontrols` and `amixer -c 0 sget IEC958,0` show the HDMI control **on** (not
    `[off]`). `ls -l /var/lib/alsa/asound.state` is recent. Reboot: it is still on.
13. **Sound out loud.** Open a Tile with video: the TV plays sound at a sensible level. Home, then
    check nothing keeps playing.
14. **Answer the open questions** and write each answer where its TODO is (delete the TODO if it
    is settled, change the method if not):
    * udev mount in lxc: does `findmnt /run/udev` still show the mount after a container reboot, and
      does Sway see the keyboard and remote (`sudo -u tv libinput list-devices`, package
      `libinput-tools`)?
    * hdmi unmute controls: which control was it? (`amixer -c 0 scontrols` before and after.) If
      silent, narrow or extend `CONTROLS_PATTERN`.
    * remote input access: can `tv` open `/dev/input/event*` for the remote with the udev rule
      as shipped?

## Rerun, overrides and undo

15. Run `sudo tv-nook-setup-hardware` again: no error, fstab has still exactly one block (no
    second copy), `findmnt /run/udev` shows one mount, and `ls -l --time-style=full-iso` of the
    `50-tv-nook-hdmi.conf` file is unchanged.
16. `sudo tv-nook-setup-hardware --card 1 --device 7`: the file names `hw:1,7` (a card that is
    missing gives a warning and no failure). Run it plain again to go back to the config values.
17. `sudo tv-nook-setup-hardware --undo`: the fstab block is gone, `findmnt /run/udev` shows nothing,
    the PipeWire file is gone, `/var/lib/alsa/asound.state` is as it was before step 10 (the copy
    was in `/var/lib/tv-nook/hardware-setup/`, now removed). Running `--undo` again does nothing
    and does not fail. The `tv` user, its home, the Tiles and the package are untouched.
18. Apply again (`sudo tv-nook-setup-hardware`) so the machine ends up working.

## Upgrades never touch it

19. `sudo apt install ./tv-nook_<higher version>_all.deb` (build with
    `packaging/build-deb.sh --version 0.1.1`). Before and after, `md5sum /etc/fstab
    ~tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf /var/lib/alsa/asound.state` is the
    same, and `findmnt /run/udev` still shows the mount.
20. `sudo apt remove tv-nook` then `sudo apt purge tv-nook`: the fstab block and the sound output
    file are still there (only `tv-nook-setup-hardware --undo` removes them). Reinstall the package.

## Bare metal

21. `sudo tv-nook-setup-hardware` prints `bare metal: /run/udev is the real one, nothing to mount`
    and leaves `/etc/fstab` alone. The sound output and unmute still happen (steps 11 to 13).
22. `tv-nook-setup-hardware --undo` removes the sound output file and puts the old ALSA state back.

## Docs

23. In a clean container, follow the root `README.md`: the Brave repository commands (key into
    `/usr/share/keyrings`, one source line with `signed-by`, `apt update`) then
    `sudo apt install ./tv-nook_*.deb` works exactly as written, and `data/proxmox/README.md`
    steps 1 to 8 are enough to get from there to a Launcher on the TV with sound.
