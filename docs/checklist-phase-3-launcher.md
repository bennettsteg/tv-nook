# Manual checklist: phase 3 (Launcher grid)

Steps 1 and 2 run anywhere, including plain Windows. Steps 3 to 13 need the real machine (the LXC
or bare metal) with Sway running as the `tv` user, Brave installed, and the system packages
`python3-gi` and `gir1.2-gtk-4.0`.

1. `pytest` and `ruff check .` finish with no failures (`pip install -e ".[dev]"` first).
2. `pytest launcher/tests/test_launcher_model.py` passes: this is the selection and launch logic.
3. As `tv`, inside the Sway session, start `python3 -m tvnook.launcher`. With no Tiles file yet it
   opens fullscreen with no border, title bar or bar of any kind.
4. `/var/lib/tv-nook/tiles.json` now exists (writable by `tv`; if the folder is missing, create it
   as root and `chown tv` it, or start with `--tiles ~/tiles.json`) and holds the four Presets; the grid shows YouTube,
   Netflix, Twitch and Prime Video, each a coloured square with its first letter and its name
   underneath, readable from the sofa distance.
5. The bottom line shows the hint (`Arrow keys: move  Enter: open  Click: open`, followed by
   `Menu or F2: edit or remove` once Tile editing is installed) and nothing else claims a key that
   does nothing.
6. The first Tile starts highlighted. Right, Left, Down and Up move the highlight; it stops at the
   edges and never wraps. With a last row shorter than the others, Down lands on its last Tile.
7. Press Enter on Netflix: it opens as a fullscreen Brave App. (Leave it with the Home key once the
   Sway ticket has landed; until then close it from a debug terminal.)
8. Click a Tile with the touchpad (tap or press): that Tile's App opens. Moving the pointer over a
   Tile highlights it without opening it.
9. Press Escape, Home, Backspace, Tab and letters on the grid: nothing happens, the Launcher stays,
   nothing launches.
10. Edit the Tiles file to add enough Tiles for three or more rows (or shrink the window by using a
    small screen): moving the highlight keeps it on screen (the grid scrolls).
11. Stop Brave from being launchable (for example `sudo mv /usr/bin/brave-browser /tmp/`) and press
    Enter: no crash, and a message appears above the hint bar and disappears on the next key. Put
    the file back.
12. Break the Tiles file (replace it with `not json`) and start the Launcher: it shows a message that
    the file cannot be read instead of a grid, and the file is unchanged. Restore it.

13. With the Launcher showing, `swaymsg -t get_tree | grep app_id` lists `"tv-nook-launcher"` for it.
    If it shows something else, the Home command would close the Launcher: fix the name in
    `launcher.py` before going on.

Open for the real screen: do 6 columns at 1920 px and the 200 px squares look right from the sofa?
Adjust `CELL_WIDTH` in `launcher_model.py` and the sizes in the CSS in `launcher.py` if not.
