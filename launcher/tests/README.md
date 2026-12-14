# launcher/tests

Run everything with `pytest` from the repo root (see the root README for setup).

| File | What it tests |
| --- | --- |
| `test_tiles.py` | The one seam of phase 1: Tiles file in a temporary directory -> Allowlist. Every test uses the real `add`, `edit`, `remove` and `first_run` operations and reads the saved Tiles and the Allowlist back. It covers hostname rules, Registrable domains (`bbc.co.uk`, `foo.github.io`), rejected URLs and their messages, Tile id generation and rename stability, two Tiles with the same name, and Preset copy on first run (never overwriting later). |
| `test_policy_helper.py` | The Policy helper's entry point `main()`: Tiles file + base Policy in a temporary directory -> generated Policy, read back as JSON. Covers block-all, the Allowlist and Shields entries of all Tiles (`bbc.co.uk`, `foo.github.io`, an IPv4 address and port), the Presets fallback, the fixed settings (popups, notifications, location, background mode, Brave extras, no sandbox setting), merging with the base, re-validation of hand-edited URLs, no arguments, symlink refusal and atomic writing. |
| `test_transactions.py` | Add, edit and remove with the real helper as the Policy step. The only fake is a Policy step that fails, proving the Tile is not saved and the previous Tiles file is restored. Also rename keeps the id and Profile, remove keeps the Profile unless asked, and how the Launcher's `sudo -n` step calls the helper. |
| `test_install_files.py` | The shipped sudoers rule allows exactly the helper with no arguments, and the helper script runs Python isolated. (Reads the files; sudo cannot run on Windows.) |
| `test_runner.py` | The subprocess boundary: `run()` refuses shell strings, passes shell characters through as plain text, reports a missing program as a result; `FakeRunner` records exact argument lists and plays canned answers. |
| `test_config.py` | The config file in a temporary folder -> `Config`: every setting, defaults, bad lines refused with their line number. The shipped `config/tv-nook.conf` is also read in Python and in a real shell (skipped where there is no `sh`) and the two must agree. |
| `test_browser.py` | The Browser through a `FakeRunner` with canned `ps` listings: exact launch argument list (never a sandbox flag), stale check before launch, graceful close then force-kill with exact `kill` arguments, other data directories left alone, no shell. Sleep is replaced so nothing waits. |
| `sway_tree.py` | Not a test: builds a canned `swaymsg -t get_tree` JSON (`tree(win(...), ...)`) for the three files below. |
| `test_sway.py` | Sway through a `FakeRunner` and a canned window tree: window listing (tiled, floating, nested, XWayland), exact `kill` arguments, the Launcher refused, the one-App rule (popups, non-Brave windows, removed Tiles, oldest App kept), the event subscription and the watch loop. |
| `test_home.py` | Home: only the Launcher means no action beyond the tree lookup; extra windows closed, Launcher never; force-kill only after the timeout; a lingering Brave cleaned up; pressing twice is harmless; no shell; exit codes. |
| `test_close.py` | Close: only the focused window is closed, never the Launcher, nothing focused means nothing happens; exit codes. |
| `test_tile_editor.py` | Add, edit and remove through `TileEditor` with the real root helper as the Policy step: the add form and its three fields, a clear message for each rejected URL (scheme, `file:`, credentials, no host, public suffix, spaces, empty), IP:port and `.lan`/`.local` accepted, same-name Tiles, the Edit/Remove menu, rename keeps the id and logins, Remove asks and defaults to keeping logins, Escape, and a failing Policy step leaving the Tiles file byte for byte as it was. |
| `test_launcher_editing.py` | The same on the grid through `LauncherModel`: the "+ Add Tile" cell at the end, Menu/F2/right-click menus, selection after add, edit and remove, an inert grid while a dialog is open, Escape, and the hint. |
| `test_launcher_model.py` | The Launcher's logic through key names, with a real Browser on a `FakeRunner`: arrows move the selection (edges, short last row, no Tiles), Enter/click open the right Tile with the exact launch arguments, Escape and other keys do nothing, a failed launch becomes a message, the letter-on-colour look, column count, hint text, and loading the Tiles (Presets on first run, own Tiles win later, unreadable file left untouched). No GTK. |
| `pipewire_dump.py` | Not a test: builds canned `pw-dump` JSON (`dump(sink(50, HDMI, "HDMI"), default=HDMI)`) for the sound tests. |
| `test_sound.py` | Sound through a `FakeRunner` and canned PipeWire JSON: outputs and the default marked, non-sinks skipped, odd and missing fields skipped without crashing, bad dumps, the exact `wpctl` argument lists for set-default, volume steps and mute, failures as `SoundError`. |
| `test_settings_model.py` | The Settings pages through key names with Sound on a `FakeRunner`: the menu, the Sound page's rows, arrows, volume and mute changes, choosing the default output, messages on failure, Escape and Back, click and hover. |
| `test_launcher_settings.py` | The Settings button in the Launcher: Up from the first row reaches it, Down returns to the Tile, Enter and click open Settings, the grid ignores keys while it is open, no Tiles, no button without Settings. |

The three symlink tests in `test_policy_helper.py` skip themselves on a machine that cannot create
symlinks (plain Windows without Developer Mode). Run the suite once on Linux or WSL to see them pass.

Tests describe behaviour, not structure: they do not look inside the modules, so refactoring that
changes no behaviour should fail no test. They use only `tmp_path` and run on plain Windows.
