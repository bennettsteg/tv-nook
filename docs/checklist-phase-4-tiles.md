# Manual checklist: phase 4 (add, edit and remove Tiles)

Step 1 runs anywhere, including plain Windows. The rest needs the real machine (the LXC or bare
metal) with Sway running as the `tv` user, Brave, the system packages `python3-gi` and
`gir1.2-gtk-4.0`, and the installed sudoers rule and Policy helper (packaging phase). Use a keyboard
and the touchpad.

1. `pytest` and `ruff check .` pass. `launcher/tests/test_tile_editor.py` and
   `launcher/tests/test_launcher_editing.py` are the logic of everything below.
2. Start the Launcher. After the last Tile there is a "+ Add Tile" cell; the arrow keys reach it and
   stop there. Pointing at it highlights it.
3. Enter (or a tap) on "+ Add Tile" opens a dialog with Name, URL and Extra allowed domains, the
   cursor in Name. Enter in a field moves to the next one; Enter in the last field saves. Tab and the
   Save and Cancel buttons work; the touchpad can click them.
4. Try each bad URL and read the message; the dialog must stay open and the grid unchanged:
   `ftp://x.com` and `example.com` (must start with http:// or https://), `file:///etc/passwd`
   (file: not allowed), `https://user:pw@example.com` (user name or password), `https://`
   (no host name), `https://co.uk` (not a website address), an empty name.
5. These are accepted: `http://192.168.1.20:8096` (a local service by IP and port), `http://nas.lan`,
   `http://tv.local:3000`, and `https://www.example.com` with `login.example.org` as an Extra allowed
   domain. The new Tile appears at the end of the grid and is selected. `brave://policy` lists its
   domain in the allowlist, and the Tile opens as an App.
6. Two Tiles both called "Same" appear and each opens its own App.
7. Menu key, F2, or a right-click on a Tile opens a menu with Edit and Remove (right-click selects
   that Tile first and does not launch it). Arrow keys and Enter pick; Escape closes the menu. The
   hint line mentions Menu or F2.
8. Edit: the dialog is filled in. Rename a Tile you are logged in to (for example Netflix) and open
   it again: you are still logged in (same Tile id, same Profile). Changing its URL to a bad one shows
   the message and keeps the old Tile.
9. Remove: the question offers "Remove, keep logins" (already highlighted), "Remove and delete logins"
   and "Cancel". Enter at once removes the Tile; adding a Tile with the same name later brings
   the logins back. Remove another Tile with "delete logins": the Profile folder is gone from the
   browser data directory (`~/.config/tv-nook/browser/<tile id>`). Cancel and Escape change nothing.
10. Make the Policy step fail (as root, `chmod 000 /usr/lib/tv-nook/tv-nook-policy-helper`) and try
    to add, edit and remove a Tile: each shows "The browser Policy could not be applied, so the
    change was not saved" in the dialog, and the Tiles are exactly as before (restart the Launcher
    to be sure). Restore the permissions (`chmod 755`).
11. Escape closes the add/edit dialog and every menu, from any field. While a dialog is open,
    clicking or pointing at the grid behind it does nothing.
12. Break the Tiles file (`not json`) and start the Launcher: the message is shown, there is no
    "+ Add Tile" cell, and the file is unchanged. Restore it.
13. Open an App from a Tile and press Home: the Launcher comes back and none of the dialogs left a
    second window behind (`swaymsg -t get_tree` shows only the Launcher).
14. Saving does not freeze the window. Add a Tile whose address is slow or unreachable (for example
    `http://10.255.255.1`): after Save the message line shows "Saving the Tile..." and the window
    keeps redrawing, keys and clicks do nothing, and within about 10 seconds the Tile appears (with
    a letter square instead of an icon) and the keys work again. (This is the only part of the
    background worker that cannot be tested without GTK: `GLib.idle_add` hands the result back.)
