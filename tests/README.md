# tests

Run everything with `pytest` from the repo root (see the root README for setup).

| File | What it tests |
| --- | --- |
| `test_tiles.py` | The one seam of phase 1: Tiles file in a temporary directory -> Allowlist. Every test uses the real `add`, `edit`, `remove` and `first_run` operations and reads the saved Tiles and the Allowlist back. It covers hostname rules, Registrable domains (`bbc.co.uk`, `foo.github.io`), rejected URLs and their messages, Tile id generation and rename stability, two Tiles with the same name, and Preset copy on first run (never overwriting later). |

Tests describe behaviour, not structure: they do not look inside the modules, so refactoring that
changes no behaviour should fail no test. They use only `tmp_path` and run on plain Windows.
