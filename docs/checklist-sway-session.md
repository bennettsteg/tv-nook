# Manual checklist: the Sway session

Steps 1 to 3 run anywhere, including plain Windows. The rest need a development or nested Sway
session (`sway --config config/sway.conf` inside another Wayland session) or the real machine,
as the `tv` user, with Brave, `foot` and WirePlumber (`wpctl`) installed. For a nested session,
copy `launcher/scripts/tv-nook-respawn` to `/usr/lib/tv-nook/tv-nook-respawn` and
`data/wallpaper/wallpaper.png` to `/usr/share/tv-nook/wallpaper.png`, and install the package
(or set `PYTHONPATH=launcher`) so `python3 -m tvnook.launcher` works.

1. `pytest`, `ruff check .` and `ruff format --check .` finish with no failures. In WSL or
   Docker, `shellcheck launcher/scripts/tv-nook-respawn` is clean.
2. `grep -n "TODO(" config/sway.conf` shows exactly two hits: `shortcut inhibition` and
   `remote keycodes`.
3. `sway --validate --config config/sway.conf` (`sway -C -c ...`) prints no error. If your Sway
   is too old for `--validate`, start Sway with the file and confirm no red error bar appears.
4. **Fullscreen and cursor.** The Launcher fills the screen with no border or bar. Open `foot`
   with `Super+Return`: it is fullscreen too. Open an App: it also fills the screen, with no blue
   frame and no title bar on any side. Press Home: the Launcher is back with no frame and no
   title bar either. (`swaymsg -t get_tree | grep -E '"app_id"|"fullscreen_mode"|"border"'`
   should show `"border": "none"` for every window, and `"fullscreen_mode": 1` for the App.
   `dev/sway-test.sh` runs this whole step in Docker without the real machine.)
   Leave the mouse alone for 3 seconds: the pointer disappears; move it: it comes back.
5. **Launcher background.** The Launcher's background is the same flat dark colour after boot and
   after opening an App and pressing Home (no bluer shade the second time). The wallpaper is
   behind the Launcher, so it is only seen where no Launcher is open.
6. **Respawn.** Find the Launcher with `pgrep -f tvnook.launcher` and `kill -9` it. Within about
   2 seconds the Launcher is back. Do the same with the watcher (`pgrep -f tvnook.sway`).
7. **Home.** Open an App. Press `XF86HomePage` (or `Super+Escape`): the Launcher is shown and the
   App's audio stops. Press it again on the Launcher: nothing happens. In an App, focus a text
   field, type, and press the plain `Home` and `End` keys: they move the cursor and do not leave
   the App.
8. **Close.** Open an App, press `Super+q`: the App closes. On the Launcher press `Super+q`: the
   Launcher stays.
9. **Alt+Left.** In an App, follow a link on the site, then press `Alt+Left`: the browser goes back.
   (Nothing binds it; this is the check that the unbound key reaches Brave. If it does not, bind it
   to a Back action or fix the inhibitor setting of `TODO(shortcut inhibition)`, step 12.)
10. **Volume.** Play a video. `XF86AudioRaiseVolume`, `XF86AudioLowerVolume` and `XF86AudioMute`
    change the volume and mute it, in an App and on the Launcher (`wpctl get-volume @DEFAULT_AUDIO_SINK@`).
11. **Debug terminal.** `Super+Return` opens a terminal that stays open for longer than 10
    seconds (the watcher leaves it alone). Home closes it.
12. **Shortcuts inhibitor.** Open a page that asks to capture the keyboard (for example a remote
    desktop or game page that requests keyboard lock). Press Home: the Launcher still appears.
    **Answer `TODO(shortcut inhibition)`** in `config/sway.conf`: delete it if Home always worked;
    otherwise try the extra `for_window` rule it names.
13. **One-App watcher.** With an App open, open `foot --app-id other`: it is closed within a few
    seconds and the App stays.
14. **Remote.** Set `TV_REMOTE_VENDOR_ID` and `TV_REMOTE_PRODUCT_ID` (from `lsusb`) in
    `/etc/tv-nook/tv-nook.conf`, then `swaymsg reload`. `python3 -m tvnook.remote` prints nothing and
    `swaymsg -t get_inputs | grep '"identifier"'` shows the remote with `<vendor>:<product>` in
    decimal. Unplug it: the program prints "the remote was not found" and exits 0.
15. **Answer `TODO(remote keycodes)`.** In the debug terminal run `wev` (or
    `libinput debug-events --show-keycodes`) and press every extra key on the Rii X8. Write down which
    key names it sends. If Home, Menu, Close or volume send something other than the names bound in
    `config/sway.conf`, bind the real names and delete the TODO.
16. **Shortcuts inhibitor line accepted.** `swaymsg -t get_config | grep shortcuts_inhibitor` shows
    the line and Sway reported no error for it on start (a typo or an old Sway would show one).
