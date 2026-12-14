# tests

Run everything with `pytest` from the repo root (see the root README for setup).

| File | What it tests |
| --- | --- |
| `test_tiles.py` | The one seam of phase 1: Tiles file in a temporary directory -> Allowlist. Every test uses the real `add`, `edit`, `remove` and `first_run` operations and reads the saved Tiles and the Allowlist back. It covers hostname rules, Registrable domains (`bbc.co.uk`, `foo.github.io`), rejected URLs and their messages, Tile id generation and rename stability, two Tiles with the same name, and Preset copy on first run (never overwriting later). |

| `test_runner.py` | The subprocess boundary: `run()` refuses shell strings, passes shell characters through as plain text, reports a missing program as a result; `FakeRunner` records exact argument lists and plays canned answers. |
| `test_config.py` | The config file in a temporary folder -> `Config`: every setting, defaults, bad lines refused with their line number. The shipped `config/tv-nook.conf` is also read in Python and in a real shell (skipped where there is no `sh`) and the two must agree. |
| `test_browser.py` | The Browser through a `FakeRunner` with canned `ps` listings: exact launch argument list (never a sandbox flag), stale check before launch, graceful close then force-kill with exact `kill` arguments, other data directories left alone, no shell. Sleep is replaced so nothing waits. |

| `sway_tree.py` | Not a test: builds a canned `swaymsg -t get_tree` JSON (`tree(win(...), ...)`) for the three files below. |
| `test_sway.py` | Sway through a `FakeRunner` and a canned window tree: window listing (tiled, floating, nested, XWayland), exact `kill` arguments, the Launcher refused, the one-App rule (popups, non-Brave windows, removed Tiles, oldest App kept), the event subscription and the watch loop. |
| `test_home.py` | Home: only the Launcher means no action beyond the tree lookup; extra windows closed, Launcher never; force-kill only after the timeout; a lingering Brave cleaned up; pressing twice is harmless; no shell; exit codes. |
| `test_close.py` | Close: only the focused window is closed, never the Launcher, nothing focused means nothing happens; exit codes. |

Tests describe behaviour, not structure: they do not look inside the modules, so refactoring that
changes no behaviour should fail no test. They use only `tmp_path` and run on plain Windows.
