# tests

Run everything with `pytest` from the repo root (see the root README for setup).

| File | What it tests |
| --- | --- |
| `test_tiles.py` | The one seam of phase 1: Tiles file in a temporary directory -> Allowlist. Every test uses the real `add`, `edit`, `remove` and `first_run` operations and reads the saved Tiles and the Allowlist back. It covers hostname rules, Registrable domains (`bbc.co.uk`, `foo.github.io`), rejected URLs and their messages, Tile id generation and rename stability, two Tiles with the same name, and Preset copy on first run (never overwriting later). |

| `test_runner.py` | The subprocess boundary: `run()` refuses shell strings, passes shell characters through as plain text, reports a missing program as a result; `FakeRunner` records exact argument lists and plays canned answers. |
| `test_config.py` | The config file in a temporary folder -> `Config`: every setting, defaults, bad lines refused with their line number. The shipped `config/tv-nook.conf` is also read in Python and in a real shell (skipped where there is no `sh`) and the two must agree. |
| `test_browser.py` | The Browser through a `FakeRunner` with canned `ps` listings: exact launch argument list (never a sandbox flag), stale check before launch, graceful close then force-kill with exact `kill` arguments, other data directories left alone, no shell. Sleep is replaced so nothing waits. |
| `test_launcher_model.py` | The Launcher's logic through key names, with a real Browser on a `FakeRunner`: arrows move the selection (edges, short last row, no Tiles), Enter/click open the right Tile with the exact launch arguments, Escape and other keys do nothing, a failed launch becomes a message, the letter-on-colour look, column count, hint text, and loading the Tiles (Presets on first run, own Tiles win later, unreadable file left untouched). No GTK. |

Tests describe behaviour, not structure: they do not look inside the modules, so refactoring that
changes no behaviour should fail no test. They use only `tmp_path` and run on plain Windows.
