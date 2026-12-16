# Manual checklist: container setup command and Proxmox host

Only for a container (an unprivileged Proxmox LXC). On a mini PC or a virtual machine skip this
file: the sound setup is in `docs/checklist-hardware-setup.md`. Steps 1 to 4 run anywhere; the rest
need the real **unprivileged Proxmox LXC** with the TV on HDMI. Before them, install the `.deb` as
in `docs/checklist-packaging.md`.

## Checks that need no hardware

1. `pytest`, `ruff check . --exclude .claude` and `ruff format --check . --exclude .claude` pass.
   (`launcher/tests/test_setup_container.py` is skipped where there is no bash.)
2. `packaging/check-shell.sh` is clean; it finds `container/tv-nook-setup-container` by its shebang
   (run it in WSL or Docker; where shellcheck is missing, `bash -n container/tv-nook-setup-container`
   at least parses).
3. `packaging/build-deb.sh` then `dpkg-deb -c dist/tv-nook_*_all.deb` lists
   `./usr/sbin/tv-nook-setup-container` (mode `-rwxr-xr-x`) and two files in
   `./usr/share/tv-nook/container/proxmox/`. `dpkg-deb -I` shows no new `postinst` call to it.
4. `packaging/test-package.sh` still passes.

## Proxmox host and container

5. In the container, `sudo tv-nook-setup-container` the first time (before the host steps) prints a
   warning about `/mnt/host-udev` and finishes with `finished with 1 warning`, not an error.
6. `aplay -l` in the container (after step 8 has passed the devices in) lists the HDMI card. If it is
   not card 0 device 3, set `TV_HDMI_CARD` and `TV_HDMI_DEVICE` in `/etc/tv-nook/tv-nook.conf`.
7. On the host, `lsusb` shows the remote's receiver; put its ids in `TV_REMOTE_VENDOR_ID` and
   `TV_REMOTE_PRODUCT_ID` in the container's config. `tv-nook-setup-container --proxmox` (no sudo)
   prints two blocks. The gids in the `dev` lines equal `getent group video render audio` in the
   container, and no `@NAME@` is left over.
8. Do the host steps from the comment at the top of `container/proxmox/lxc.conf.example` (container config lines, udev rule, reload
   udev), then stop and start the container. On the host, `ls -l /dev/input/event*` shows the
   remote's event files with the group `100000 + <container input gid>`.
9. In the container: `ls -l /dev/dri /dev/snd /dev/input` show the nodes with the `video`,
   `render`, `audio` and `input` groups (not `nogroup`).

## The command in the container

10. `sudo tv-nook-setup-container` finishes with `done`. `grep -n tv-nook /etc/fstab` shows one
    block of three lines (the two comments and `/mnt/host-udev /run/udev none bind,ro,nofail 0 0`);
    `findmnt /run/udev` shows it mounted read-only, and `ls /run/udev/data | head` is not empty.
11. **Answer the open questions** and write each answer where its TODO is (delete the TODO if it
    is settled, change the method if not):
    * udev mount in lxc: does `findmnt /run/udev` still show the mount after a container reboot, and
      does Sway see the keyboard and remote (`sudo -u tv libinput list-devices`, package
      `libinput-tools`)?
    * remote input access: can `tv` open `/dev/input/event*` for the remote with the udev rule
      as shipped?
    * tty in lxc: does the service need a real TTY (`TV_TTY="tty1"` or `""` in
      `/etc/tv-nook/tv-nook.conf`, then `sudo /usr/lib/tv-nook/tv-nook-install`)?

## Rerun and undo

12. Run `sudo tv-nook-setup-container` again: no error, fstab has still exactly one block (no
    second copy) and `findmnt /run/udev` shows one mount.
13. A container that was set up before this command existed (its fstab block was written by
    `tv-nook-setup-hardware`): running `sudo tv-nook-setup-container` says the fstab already has the
    mount and adds nothing.
14. `sudo tv-nook-setup-container --undo`: the fstab block is gone and `findmnt /run/udev` shows
    nothing. Running `--undo` again does nothing and does not fail. The `tv` user, its home, the
    Tiles and the package are untouched. Apply again so the machine ends up working.

## Upgrades never touch it

15. `sudo apt install ./tv-nook_<higher version>_all.deb` (build with
    `packaging/build-deb.sh --version 0.1.1`). Before and after, `md5sum /etc/fstab` is the same and
    `findmnt /run/udev` still shows the mount.
16. `sudo apt remove tv-nook` then `sudo apt purge tv-nook`: the fstab block is still there (only
    `tv-nook-setup-container --undo` removes it). Reinstall the package.

## Not a container

17. On a mini PC or a virtual machine, `sudo tv-nook-setup-container` prints
    `this is not a container ... nothing to do` and leaves `/etc/fstab` alone.

## Docs

18. In a clean container, follow the root `README.md` and then the numbered steps 1 to 8 in the comment at
    the top of `container/proxmox/lxc.conf.example`: they are enough to get from there to a Launcher on the TV with sound.
