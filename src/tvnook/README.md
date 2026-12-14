# src/tvnook

The Python package. It holds the pure logic that turns a Tile into what the browser may
visit (Domains, Tiles, Presets), the configuration reader, the subprocess boundary and the
Browser, and the Launcher. Nothing here needs Sway, GTK or Brave to be installed (the Browser only
builds and runs command lists through the injected runner), so it all runs on plain Windows too.
The one exception is `launcher.py`, the thin GTK window, which needs GTK 4 only when it is started.

| File | What it does |
| --- | --- |
| `__init__.py` | Marks the folder as a package. |
| `domains.py` | Turns one URL into one Allowlist entry. Public hostnames give their Registrable domain (`www.bbc.co.uk` -> `bbc.co.uk`, `foo.github.io` stays `foo.github.io`). IPv4, single-label and `.lan`/`.local` hosts give the exact `host:port`. Bare IPv6, `file:`, credentials, empty hosts and non-http(s) schemes raise `DomainError` with a message for the viewer. |
| `tiles.py` | The Tiles store. Reads and writes the user's Tiles file (atomic write), validates a Tile (name, URL, Extra allowed domains), generates the permanent Tile id, copies the Presets on first run, and builds the Allowlist from all Tiles. |
| `presets.py` | The four Presets (YouTube, Netflix, Twitch, Prime Video) and the single TODO about their Extra allowed domains. |

| `config.py` | Reads the one configuration file (`config/tv-nook.conf`) into a `Config`: user, TTY, HDMI card and device, remote ids, extra Brave flags. |
| `runner.py` | The subprocess boundary: `run(args)` is the only way any code starts an external command. |
| `fake_runner.py` | `FakeRunner`, the stand-in for `run()` that tests inject. |
| `browser.py` | The Browser: builds the Brave launch command, checks for a stale browser, closes gracefully then force-kills. Holds the two open-question TODOs. |
| `launcher_model.py` | The Launcher's logic with no GTK: which Tile is selected, what Enter and a click launch, how a Tile without an icon looks, how many columns fit, the hint text, loading the Tiles (Presets on first run). Fully tested. |
| `launcher.py` | The Launcher window itself (GTK 4). Thin: draws what the model says and forwards keys, clicks and pointer movement to it. Not automatically tested; see `docs/checklist-phase-3-launcher.md`. |

## How the pieces fit

`TilesStore(path)` is the only entry point other code needs:

* `first_run()` copies the Presets into the Tiles file **only if there is no file**. After that the
  Tiles belong to the user and no later call overwrites them, so package upgrades cannot reset them.
* `load()` never writes. With no file yet it returns the Presets (the root helper from a later
  phase needs a read-only view). A file it cannot understand raises `TilesError` and is left alone.
* `add()`, `edit()`, `remove()` validate first and save second, so a rejected change saves nothing.
* `allowlist()` returns the Allowlist for all Tiles: each Tile's URL plus its Extra allowed
  domains, no duplicates, in Tile order.

The Tiles file is `{"tiles": [{"id", "name", "url", "allow"}, ...]}`. `allow` is the Extra
allowed domains. Where the file lives (the fixed `tiles.json` path) is decided by the caller and
passed in; that choice belongs to the configuration phase.

### Tile ids

The id is the name lowercased with everything except letters and digits turned into single
hyphens (`Prime Video!` -> `prime-video`). Accents are folded (`Cafe`), and a name with no usable
characters becomes `tile`. If the id is taken, a number is appended: `netflix`, `netflix-2`,
`netflix-3`. The id is set once when the Tile is added and `edit()` cannot change it, so renaming a
Tile keeps its Profile (and logins). The id is a plain `[a-z0-9-]` string because it later becomes
a browser profile directory name; a Tiles file with any other id is refused as unreadable.

### What `host:port` means

For local hosts the Allowlist entry is the exact host and port from the URL, or the scheme's
default (80 for http, 443 for https) when the URL has none. `http://nas` is `nas:80`. If a local
service redirects from http to https, add the https address under Extra allowed domains
(`https://nas`).

### Hosts that are rejected on purpose

Besides the forms the ticket lists, two more are refused with a message: a hostname with no known
top-level domain (`foo.example.notatld`; only `.lan`/`.local`/single-label names are treated as
local), and a bare public suffix (`https://co.uk`, `https://github.io`), because allowing it would
allow every site under it.

## The one dependency: tldextract (Public Suffix List)

**Why we need a Public Suffix List.** To allow `bbc.co.uk` and not all of `.co.uk`, the code must
know that `co.uk` is a "public suffix". Nobody can work that out from the text of a hostname; it is
a maintained list. The list also has a *private section* (`github.io`, `blogspot.com`, ...), which
is what makes `foo.github.io` its own site instead of letting one Tile allow all of GitHub Pages.

**Source chosen: the `tldextract` Python package.** It is packaged for Debian and Ubuntu as
`python3-tldextract` (so the future `.deb` can simply depend on it, no vendored copy), it is
current and maintained, it also installs from PyPI on Windows for development, and it ships a
snapshot of the list inside the package, so it works offline.

How we use it (`domains.py`): the download of newer lists is switched off
(`suffix_list_urls=()`), the on-disk cache is switched off (`cache_dir=None`), and the private
section is switched on (`include_psl_private_domains=True`). So it never touches the network or
the disk at runtime; the list is as fresh as the installed package, and updating the list means
updating `python3-tldextract`.

**Alternatives we rejected.** `publicsuffix2` is also packaged in Debian but its last release
(2019) carries a seven-year-old list. Debian's data-only `publicsuffix` package is fresh, but
Windows has no equivalent file, so the tests could not run there, and we would have to write and
maintain our own parser. `tldextract` pulls in `idna`, `requests`, `requests-file` and `filelock`;
all are packaged in Debian, and since downloads are disabled the networking ones are never used.

## The subprocess boundary (`runner.py`)

`run(args, timeout=None, background=False)` takes a **list** of arguments and returns
`Result(returncode, stdout, stderr)`. A string, a non-list or a non-string argument raises
`TypeError` before anything starts, and there is no shell anywhere, so text such as `a; rm -rf /`
is just one more argument. A missing program is a `Result` with code 127 and a timeout is code 124,
so callers handle failures in one way. `background=True` starts the command on its own and returns at
once; that is how an App is launched. All Sway, Browser and Settings code uses only this function.

`FakeRunner` has the same `run()`. Tests call `fake.answer(args, stdout=...)` to prepare a reply for
an exact argument list (several answers for one command play in order, the last repeats), run the
code, and assert on `fake.calls`, the list of every argument list issued. Commands with no prepared
answer succeed with empty output.

## The Browser (`browser.py`)

`Browser(config, data_dir, run=..., sleep=..., close_timeout=5.0, poll_interval=0.5)`:

* `launch_command(tile_id, url)` returns exactly
  `brave-browser --ozone-platform=wayland --user-data-dir=<data dir> --profile-directory=<Tile id>
  --app=<url>` followed by the configured extra flags. The Tile id must be a plain slug and the URL
  must be http or https. Any extra flag mentioning `sandbox` is refused: the sandbox is always on.
  The `--app=<url>` form is used (not a bare URL) so a URL can never be read as an option.
* `launch(tile_id, url)` first calls `close()` (the stale check), then starts Brave in the
  background. A lingering browser would otherwise swallow the new App.
* `close()` returns `"not running"`, `"graceful"` or `"forced"`. It lists processes with
  `ps -eo pid=,args=` and takes every process whose arguments contain exactly
  `--user-data-dir=<data dir>` (Brave's helper processes carry the same flag; a similar directory
  such as `<data dir>-backup` does not match). It sends `kill -TERM` to the main process only (the
  one without `--type=`), polls the listing every `poll_interval` for `close_timeout` seconds, then
  runs `kill -KILL` on every process left for that directory. If only helper processes remain, it
  goes straight to the force-kill. If a force-kill fails and a process is still listed, it raises
  `BrowserError`, and `launch()` does not start a new App.
* If `ps` itself fails the Browser raises rather than guess whether Brave is running.

The shared data directory is `/home/<user>/.config/tv-nook/browser` (`default_data_dir(config)`);
the fixed Tiles file path is chosen elsewhere (ticket for the Policy helper).

### Open questions

Two things can only be answered on the real machine. They are written once, as two `TODO(...)`
lines at the top of `browser.py`, and nowhere else: whether SIGTERM makes Brave exit fully, and the
extra-flags default for GPU video decoding (empty for now).

## Launcher (`launcher_model.py` and `launcher.py`)

The Launcher is split so that nearly everything can be tested without GTK.

`LauncherModel(tiles, browser, columns)` holds the whole behaviour:

* `selected` is the index of the selected Tile (`None` when there are no Tiles). It starts on the
  first Tile.
* `press(key)` takes a GTK key name. `Left`/`Right` move by one Tile, `Up`/`Down` by one row; the
  selection stops at the edges (no wrap-around), and `Down` from the row above a shorter last row
  lands on the last Tile. `Return` and `KP_Enter` open the selected Tile's App with
  `Browser.launch(tile id, url)`. **Every other key, Escape included, does nothing**, so nothing
  harmful can happen on the grid. Home is handled by Sway, not by the Launcher.
* `click(index)` selects and opens a Tile (a touchpad tap arrives as a click). `hover(index)` only
  selects it. Both ignore an index that is not a Tile.
* If the Browser refuses (`BrowserError`, for example it cannot read the process list) the text goes
  to `message`, shown above the hint bar until the next key press. The Launcher never crashes on it.

Helpers in the same file: `tile_look(tile)` (a Tile has no icon until the Icons ticket, so it is
drawn as its first letter on a coloured square; the colour comes from a hash of the Tile **id**, so
renaming never changes it), `columns_for_width(pixels)` (one column per 320 px, at least 2, at most
8), `HINT` (the hint bar text; it lists only keys that work, so add to it as later tickets add keys),
`default_tiles_path(config)` and `load_tiles(store)` (copies the Presets on first run, then loads;
an unreadable Tiles file raises `TilesError` and is left untouched, and the window shows the
message instead of the grid).

`launcher.py` is the GTK 4 window: fullscreen, undecorated, a scrolled grid, a message line and the
hint bar. Keys are caught in the capture phase and always consumed, so GTK never moves focus on its
own; the selected cell is focused only so the scrolled grid keeps it in view. The pointer selects on
real motion (the `motion` signal, not `enter`), because a Tile scrolling under a resting pointer
would otherwise steal the selection from the keyboard. It needs the system packages `python3-gi`
and `gir1.2-gtk-4.0` (PyGObject cannot be installed with pip, so it is not in `pyproject.toml`).
Start it in the Sway session with `python3 -m tvnook.launcher`; `--config` and `--tiles` point it
at other files for trying it out.

**Where the Tiles file lives** is `/home/<user>/.config/tv-nook/tiles.json`
(`default_tiles_path`), next to the shared browser data directory. The Policy helper ticket owns the
fixed path the root helper reads; keep the two the same.

Not built here (later tickets): the "+ Add Tile" cell, the Settings button, the Edit/Remove menu,
real icons, the wallpaper.
