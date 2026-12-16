# Manual checklist: Icons

Steps 1 and 2 run anywhere, including plain Windows. Steps 3 to 11 need the real machine (the LXC
or bare metal) with Sway running as the `tv` user, internet access for steps 4 to 8, and the system
packages `python3-gi` and `gir1.2-gtk-4.0`. Adding, editing and removing Tiles can be done in the
Launcher's own dialogs (the "+ Add Tile" cell, the Menu key); the Python one-liner in step 4 is
the same thing without the window. While a Tile is saved the Launcher waits for its icon search
(at most about 10 seconds, usually well under one): that wait is expected.

1. `pytest` and `ruff check .` finish with no failures.
2. `pytest launcher/tests/test_icons.py launcher/tests/test_icons_http.py launcher/tests/test_icons_tiles.py`
   passes: picking, fallbacks, limits and the add/edit/remove hooks. (`test_icons_http.py` talks
   only to a throw-away server on `127.0.0.1`.)
3. Folders: `/var/lib/tv-nook/icons/` exists or can be created by `tv` (same owner as
   `/var/lib/tv-nook/tiles.json`); nothing is installed under `/usr/share/tv-nook/icons/` any more.
   For a dev run use `python3 -m tvnook.launcher --icons-dir ~/icons`.
4. First run (no Tiles file, empty icons folder): the grid opens at once with letter squares for
   YouTube, Netflix, Twitch and Prime Video and the keys work. Within a few seconds each Preset's
   own icon replaces its letter square, with no restart, and `ls /var/lib/tv-nook/icons` shows one
   file per Preset that has a usable icon. A Preset whose site gives none stays a letter square.
   After a restart nothing is fetched for the Tiles that have an icon (`ss -tnp` stays quiet).
   To add a Tile without the dialog:
   `python3 -c "from tvnook.tiles import TilesStore; from tvnook.icons import IconStore; from tvnook.paths import *; TilesStore(TILES_FILE, icons=IconStore(ICONS_DIR)).add('BBC', 'https://www.bbc.co.uk')"`
5. After that, restart the Launcher: the BBC Tile shows the BBC's own icon (sharp, not stretched or
   blurry) and `/var/lib/tv-nook/icons/bbc.png` (or `.ico`) exists: exactly one file per Tile.
6. Add a Tile for a site with no usable page icon but a `/favicon.ico` (for example a small
   personal site): its favicon shows. Add a Tile for an address that does not answer (for example
   `http://192.168.1.250:9`): the Tile is still saved and shows a coloured square with its first
   letter, and saving takes no longer than about 10 seconds.
7. Edit that Tile's URL to a site that has an icon: the icon changes to the new site's. Edit only
   its name: the icon stays and nothing is downloaded again.
8. Remove a Tile: its file disappears from `/var/lib/tv-nook/icons/`. Add two Tiles with the same
   name: each gets its own icon file (`name.png`, `name-2.png`).
9. Add a Tile for a local service (for example your media server, `http://192.168.1.20:8096`): its
   icon is the one the service itself serves. Icons from another host or port are never used.
10. While a Tile is being saved, `ss -tnp` or your router shows connections only to the Tile's own
    host (no CDN, no tracker). At start-up only Tiles that have no icon are fetched.
11. Corrupt an icon (`echo junk > /var/lib/tv-nook/icons/bbc.png`) and restart the Launcher: no
    crash, that Tile shows its letter square.

Open for the real screen: are the icons sharp at the 200 px square size? A site whose best icon is
only 32 px will look soft; that is the site's choice, there is nothing larger to pick.
