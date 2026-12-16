# Manual checklist: Wi-Fi, Power and Browser setup

Steps 1 and 2 run anywhere, including plain Windows. The rest need the real machine with Sway
running as the `tv` user and the Launcher started (`python3 -m tvnook.launcher`). Wi-Fi steps (5 to
12) need **bare metal** with a Wi-Fi adapter and NetworkManager; step 4 needs the **LXC**. The Power
steps need the polkit rule installed (step 13) and the Browser setup steps need Brave installed.

1. `pytest` and `ruff check .` finish with no failures.
2. `pytest launcher/tests/test_wifi.py launcher/tests/test_power.py launcher/tests/test_container.py launcher/tests/test_browser_setup.py launcher/tests/test_settings_wifi.py launcher/tests/test_settings_power_setup.py launcher/tests/test_install_files.py`
   passes: these are the exact `nmcli`, `systemctl` and Brave argument lists and the polkit file.

## Wi-Fi

3. On bare metal: `systemd-detect-virt --container` prints `none` and exits with 1. Open Settings:
   the menu is Sound, Wi-Fi, Power, Browser setup, Back.
4. In the LXC: `systemd-detect-virt --container` prints `lxc` and exits with 0. Open Settings: there is
   **no** Wi-Fi row.
5. Open Wi-Fi. Compare the rows with `nmcli device wifi list`: the connected network first and marked
   "Connected", each name once, signal strength close to nmcli's.
6. A network whose name contains a colon or a space shows its full name.
7. Enter on a secured network: a "Connect to ..." page with a password field (dots, the eye icon shows
   the text). Type the password with the keyboard, press Enter: "Connected to ..." and the list shows
   the network as Connected. `nmcli connection show` lists it.
8. Try a wrong password: nmcli's reason is shown, the prompt stays open, and the wrong password is
   **not** in the message. Escape returns to the list with the highlight on that network.
9. Enter on an open network connects at once (try a guest network); Enter on the connected network
   does nothing. While it connects the message line shows "Connecting to ..." and the window stays
   alive (the pointer still moves, nothing is selected by it); keys and clicks are ignored until the
   result appears.
10. "Refresh" lists again (a new network appears within a few scans); pressing it twice quickly does
    not crash, even if nmcli refuses the second scan.
11. With Wi-Fi switched off (`nmcli radio wifi off`): the page shows a message and Back still works.
    Switch it on again.
12. While a connect runs, run `ps aux | grep nmcli` in another shell and confirm the known limitation:
    the password is visible there for the moment the command runs (see the Wi-Fi section of
    the docstring of `launcher/tvnook/wifi.py`). Check it is **not** in the Launcher's output or in the journal.

## Power

13. Install the rule: copy `data/polkit/50-tv-nook.rules` to `/etc/polkit-1/rules.d/` (mode 0644).
    Check the polkit version understands it: `pkaction --version`, and watch
    `journalctl -u polkit -f` while testing.
14. Open Power. Enter on Reboot: an "Are you sure?" page with **No, go back** highlighted. Enter again
    returns to Power and nothing happens. Escape does the same.
15. Reboot, Down, Enter on "Yes, reboot": the machine reboots and comes back to the Launcher.
16. Power off the same way: confirmation first, then the machine switches off.
17. Confirm the rule is narrow: as `tv` from another shell, `systemctl suspend` and
    `systemctl hibernate` still ask for authentication or are refused (they must not succeed silently).
18. With a second user logged in (an SSH session) and then with `systemd-inhibit --what=shutdown sleep 600`
    running, Reboot still works (the rule also allows the `-multiple-sessions` and `-ignore-inhibit`
    actions, see `data/polkit/50-tv-nook.rules`). `systemctl suspend` is still refused.

## Browser setup

19. Press "Browser setup": a fullscreen Brave window opens on the browser settings, Extensions page,
    with a Widevine switch. Sway's one-App watcher does **not** close it (the window's `app_id` is
    checked with `swaymsg -t get_tree | grep app_id`; if it is not `brave-settings__extensions-_setup`
    or similar starting `brave-settings`, fix `is_app_window()` in `sway.py`).
20. Switch Widevine on. If Brave offers to restart, close the window with Home and press the button
    again to check the switch stayed on. Press Home: the Launcher is back and Settings is still showing.
21. If the page is blank or "blocked by your administrator", the Policy's blanket block also blocks the
    browser's own pages (the open question in `launcher/tvnook/policy.py`); note it there.

## Open for the real machine

Each is one TODO in `launcher/tvnook/widevine.py`; write the answer there when found:

- Does a Tile's Profile (open Netflix, which has its own Profile) play DRM content after Widevine was
  switched on in the `_setup` Profile, or must it be switched on again per Profile?
- Which quality does Netflix give in Brave on this machine?
- Can a policy or preference switch Widevine on directly, so the button is not needed?

Also unverified: the `nmcli --wait 45` connect timeout feels right on a slow network; and the Wi-Fi
page shows "Connecting to ..." and ignores keys while it connects (a spinner is not shown).
