# Manual checklist: Sway window control, Home and Close

Steps 1 and 2 run anywhere, including plain Windows. The rest need the real machine (LXC or bare
metal) with Sway running as the `tv` user and Brave installed. Run the Python snippets as `tv`
from a terminal inside the Sway session (the debug terminal key), with `PYTHONPATH=launcher`.

1. `pytest` and `ruff check .` finish with no failures.
2. `grep -n TODO launcher/tvnook/sway.py` shows exactly one hit (the window identifier).
3. Start the Launcher (or, until it exists, any window with `app_id` `tv-nook-launcher`, e.g.
   `foot --app-id tv-nook-launcher`). Open an App with `Browser(...).launch(...)` (see the phase 2
   checklist). Run `swaymsg -t get_tree | grep -E '"(app_id|id)"'`.
4. **Answer the TODO:** what is the App's `app_id`? Does it start with `brave-` followed by the
   Tile's hostname? If not, edit `is_app_window()` in `launcher/tvnook/sway.py` and its tests, and write
   the real format in the TODO. Do the same for the Browser setup window (Settings > Browser setup):
   its `app_id` must start with `brave-settings`, or the watcher closes it at once (the one-App rule
   treats `brave://settings` as the host `settings`).
5. With the App open, in a Python prompt run
   `from tvnook.sway import Sway; from tvnook.tiles import TilesStore; Sway().enforce_one_app(TilesStore("<tiles.json>").load())`:
   it returns `[]` and the App stays open. Open any other window (`foot`): the next call closes it.
6. Run `Sway().watch(lambda: TilesStore("<tiles.json>").load())` in one terminal, and open a
   window from another (`foot`): it disappears within a few seconds. Check it needs no `-m` mode:
   `swaymsg -t subscribe '["window"]'` prints one event and exits when a window opens.
7. **Home:** with an App open and playing sound, press the Home key (or run
   `python3 -m tvnook.home`): the Launcher is shown, the sound stops, and
   `ps -eo pid=,args= | grep user-data-dir` shows no Brave. Press it again: nothing happens.
8. **Home force-kill:** open `chrome://hang` in an App, press Home: the App is gone within about
   10 seconds. (This also answers the graceful-close TODO in `launcher/tvnook/browser.py`.)
9. **Close:** with an App open, run `python3 -m tvnook.close` (or its key): the App window closes.
   With only the Launcher showing, run it again: the Launcher stays.
10. Open an App, then a second window from inside it (a link with `target=_blank`, if one gets
    through the Policy): the second window is closed by the watcher and the App stays.
