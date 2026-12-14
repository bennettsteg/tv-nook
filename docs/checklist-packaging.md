# Manual checklist: the `.deb` package

Steps 1 to 3 run on Linux, WSL or an Ubuntu container (step 1 also runs `pytest` on plain Windows,
where the package test is skipped). The rest need a real Ubuntu Server 26.04 machine: steps 4 to 17
on **bare metal** (or a VM) and steps 18 to 24 in the **unprivileged Proxmox LXC**. Hardware setup of
the LXC (the `/run/udev` mount, devices, HDMI sound) is the next ticket's separate command; until it is
done, step 21 may show a black screen, and that is not a packaging failure.

## Build and inspect

1. `pytest`, `ruff check .` and `ruff format --check .` pass. `shellcheck launcher/scripts/tv-nook-respawn
   packaging/tv-nook-install packaging/postinst packaging/prerm packaging/postrm packaging/build-deb.sh
   packaging/test-package.sh` is clean.
2. `packaging/test-package.sh` prints `... passed, 0 failed` (also run inside `ubuntu:26.04` in Docker
   with `python3-tldextract` installed, so the real Policy builder runs instead of the stand-in).
3. `packaging/build-deb.sh` prints `dist/tv-nook_<version>_all.deb`. `dpkg-deb -I` shows
   `Architecture: all` and `Depends:` starting with `brave-browser`. `dpkg-deb -c` shows the Python
   package under `/usr/lib/python3/dist-packages/tvnook` owned by `root/root`, and `dpkg-deb -I ... conffiles`
   lists the two files under `/etc/tv-nook`.

## Install (bare metal)

4. On a machine **without** Brave, `sudo apt install ./tv-nook_*.deb` refuses and names `brave-browser`.
   Nothing under `/usr/lib/tv-nook` appears. (Watch the network: nothing is downloaded by the package.)
5. Add Brave's apt repository (root `README.md`), then `sudo apt install ./tv-nook_*.deb` finishes
   without errors. It prints `bare metal: using logind`, `created user tv` (or `user tv exists`),
   `enabled lingering`, `built the browser Policy`.
6. `id tv` exists, `loginctl show-user tv | grep Linger` says `yes`, `ls -ld /var/lib/tv-nook
   /var/lib/tv-nook/icons` are owned by `tv`, and `sudo -u tv sudo -n /usr/lib/tv-nook/tv-nook-policy-helper`
   works with no password while `sudo -u tv sudo -n id` is refused.
7. `systemctl cat tv-nook` shows the unit plus the drop-in with `LIBSEAT_BACKEND=logind`, `PAMName=login`,
   `TTYPath=/dev/tty1` and `user-runtime-dir@<uid>.service`. `systemctl is-enabled tv-nook` says
   `enabled`; `systemctl is-active tv-nook` says `inactive` (it is not started by the install).
8. `/etc/brave/policies/managed/tv-nook.json` exists (the four Presets' domains in `URLAllowlist`).
   `ls /etc/sudoers.d/tv-nook /etc/polkit-1/rules.d/50-tv-nook.rules` exist; `sudo visudo -c` is happy.
9. **Boot.** `sudo reboot`. The TV goes straight to the Launcher with no login prompt, desktop or
   getty on tty1 (`systemctl status tv-nook` is `active (running)`, `getty@tty1` is not running).
10. **Wait for runtime dir.** `journalctl -u tv-nook -b` shows Sway starting after
    `user-runtime-dir@<uid>.service`; no "XDG_RUNTIME_DIR is not set" error.
11. **Restart on failure.** `sudo pkill -KILL sway`: within about 3 seconds the Launcher is back
    (`systemctl status tv-nook` shows a new start). Repeat three times in a row: it keeps coming back.
12. **PAM session.** `loginctl list-sessions` shows a session for `tv` on `seat0` while Sway runs. If
    the start fails with a PAM error, the `PAMName=login` assumption is wrong on this system: note
    the message in the issue (the unit and install script are the only places to change).

## Upgrade

13. Edit `/etc/tv-nook/tv-nook.conf` (for example `TV_BRAVE_EXTRA_FLAGS`) and add a comment line to
    `/etc/tv-nook/sway.conf`. Add a Tile in the Launcher. Build a package with a higher version
    (`packaging/build-deb.sh --version 0.1.1`) and `sudo apt install ./tv-nook_0.1.1_all.deb`:
    both edits are still there (no prompt if only you changed them), the Tile is still there,
    `/usr/share/tv-nook/policy-base.json` is the shipped one, and the Tile's site is still allowed
    in `tv-nook.json`. The output shows `user tv exists, leaving it as it is`.
14. Run `sudo /usr/lib/tv-nook/tv-nook-install` twice by hand: no errors, and `systemctl daemon-reload`
    is not needed again (nothing says it changed anything).
15. Change `TV_USER` to a second existing user, run `tv-nook-install`, and check the sudoers and polkit
    rules and `systemctl cat tv-nook` name that user. Change it back and run it again.

## Remove and purge

16. `sudo apt remove tv-nook`: it says it stopped the service and **deleted the generated browser
    Policy** (`/etc/brave/policies/managed/tv-nook.json` is gone, and a plain Brave opens any site).
    `/etc/sudoers.d/tv-nook` and the polkit rule are gone; `/etc/tv-nook/*.conf` are still there.
17. The `tv` user, `/home/tv` (with the Brave Profiles in `.config/tv-nook/browser`), `/var/lib/tv-nook`
    and its `tiles.json` are all still there. Then `sudo apt purge tv-nook`: `/etc/tv-nook` is gone (your
    edits with it) and the user, home, Profiles and Tiles file are **still** there. Install again: the
    Launcher shows your Tiles.

## In the unprivileged LXC

18. Repeat steps 4 to 8 inside the container. The install prints `container: using seatd`, and
    `systemd-detect-virt --container` prints `lxc`.
19. `systemctl cat tv-nook` shows `LIBSEAT_BACKEND=seatd`, `Wants=seatd.service` and no `PAMName`.
    `systemctl cat seatd` shows the drop-in with `SEATD_VTBOUND=0`; `systemctl is-enabled seatd` says
    `enabled`.
20. `ls -l /run/user/$(id -u tv)` exists after a container restart, with no one logged in
    (lingering). `journalctl -u tv-nook` shows Sway waiting for seatd and the runtime directory.
21. After the hardware setup command (next ticket), the Launcher appears on the HDMI screen at boot
    and the restart-on-failure test of step 11 works.
22. **Answer `TODO(tty in lxc)`** in `packaging/tv-nook-install`. Run once with `TV_TTY="tty1"` and once
    with `TV_TTY=""` (edit `/etc/tv-nook/tv-nook.conf`, run `/usr/lib/tv-nook/tv-nook-install`,
    `systemctl restart tv-nook`) and see which starts the Launcher. Write the answer in the TODO's place
    (delete the TODO if one works), and if only `""` works consider changing the shipped default.
23. Upgrade, remove and purge (steps 13 to 17) behave the same in the container.
24. With the TTY empty, `systemctl cat tv-nook` shows no `TTYPath`, `getty` or `Utmp` line.
