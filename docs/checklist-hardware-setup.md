# Manual checklist: hardware setup command (HDMI sound)

Steps 1 and 2 run anywhere (plain Windows too). The rest run on the real machine (a mini PC, a
virtual machine or a container) with the TV on HDMI, after installing the `.deb` as in
`docs/checklist-packaging.md`. In a container, do `container/checklist-container.md` first: the
devices must be passed in before the sound can work.

## Checks that need no hardware

1. `pytest`, `ruff check . --exclude .claude` and `ruff format --check . --exclude .claude` pass.
   (`launcher/tests/test_setup_hardware.py` is skipped where there is no bash.)
2. `packaging/check-shell.sh` is clean; it finds `packaging/tv-nook-setup-hardware` by its shebang
   (run it in WSL or Docker; where shellcheck is missing, `bash -n packaging/tv-nook-setup-hardware`
   at least parses). `packaging/build-deb.sh` then `dpkg-deb -c dist/tv-nook_*_all.deb` lists
   `./usr/sbin/tv-nook-setup-hardware` (mode `-rwxr-xr-x`), and `dpkg-deb -I` shows no `postinst`
   call to it. `packaging/test-package.sh` still passes.

## The command

3. `aplay -l` lists the HDMI card. If it is not card 0 device 3, set `TV_HDMI_CARD` and
   `TV_HDMI_DEVICE` in `/etc/tv-nook/tv-nook.conf`.
4. `sudo tv-nook-setup-hardware` finishes with `done` and does not touch `/etc/fstab`.
5. `cat ~tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf` names `hw:0,3` (or your card
   and device). After a reboot (or `sudo systemctl restart user@$(id -u tv).service`),
   `sudo -u tv XDG_RUNTIME_DIR=/run/user/$(id -u tv) wpctl status` lists "HDMI (TV Nook)" under
   Sinks, and the Settings Sound page shows it.
6. `amixer -c 0 scontrols` and `amixer -c 0 sget IEC958,0` show the HDMI control **on** (not
   `[off]`). `ls -l /var/lib/alsa/asound.state` is recent. Reboot: it is still on.
7. **Sound out loud.** Open a Tile with video: the TV plays sound at a sensible level. Home, then
   check nothing keeps playing.
8. **Answer the open question** and write the answer where its TODO is (in
   `packaging/tv-nook-setup-hardware`; delete the TODO if it is settled, change the method if not):
   hdmi unmute controls: which control was it? (`amixer -c 0 scontrols` before and after.) If
   silent, narrow or extend `CONTROLS_PATTERN`.

## Rerun, overrides and undo

9. Run `sudo tv-nook-setup-hardware` again: no error, and `ls -l --time-style=full-iso` of the
   `50-tv-nook-hdmi.conf` file is unchanged.
10. `sudo tv-nook-setup-hardware --card 1 --device 7`: the file names `hw:1,7` (a card that is
    missing gives a warning and no failure). Run it plain again to go back to the config values.
11. `sudo tv-nook-setup-hardware --undo`: the PipeWire file is gone and
    `/var/lib/alsa/asound.state` is as it was before step 4 (the copy was in
    `/var/lib/tv-nook/hardware-setup/`, now removed). Running `--undo` again does nothing and does
    not fail. The `tv` user, its home, the Tiles and the package are untouched. Apply again
    (`sudo tv-nook-setup-hardware`) so the machine ends up working.

## Upgrades never touch it

12. `sudo apt install ./tv-nook_<higher version>_all.deb` (build with
    `packaging/build-deb.sh --version 0.1.1`). Before and after, `md5sum
    ~tv/.config/pipewire/pipewire.conf.d/50-tv-nook-hdmi.conf /var/lib/alsa/asound.state` is the
    same.
13. `sudo apt remove tv-nook` then `sudo apt purge tv-nook`: the sound output file is still there
    (only `tv-nook-setup-hardware --undo` removes it). Reinstall the package.

## Docs

14. On a clean machine, follow the root `README.md`: the Brave repository commands (key into
    `/usr/share/keyrings`, one source line with `signed-by`, `apt update`) then
    `sudo apt install ./tv-nook_*.deb` works exactly as written, and the hardware setup above is
    enough to get from there to a Launcher on the TV with sound.
