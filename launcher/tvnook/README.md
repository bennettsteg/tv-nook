# launcher/tvnook

The Python package. It holds the pure logic that turns a Tile into what the browser may
visit (Domains, Tiles, Presets), the Tiles-to-Policy path (the Policy builder, the root helper and
the Tile transactions), the configuration reader, the subprocess boundary and the Browser. Nothing
here needs Sway, GTK or Brave to be installed (the Browser only builds and runs command lists
through the injected runner), so it all runs on plain Windows too.
The one exception is `launcher.py`, the thin GTK window, which needs GTK 4 only when it is started.

| File | What it does |
| --- | --- |
| `__init__.py` | Marks the folder as a package. |
| `domains.py` | Turns one URL into one Allowlist entry. Public hostnames give their Registrable domain (`www.bbc.co.uk` -> `bbc.co.uk`, `foo.github.io` stays `foo.github.io`). IPv4, single-label and `.lan`/`.local` hosts give the exact `host:port`. Bare IPv6, `file:`, credentials, empty hosts and non-http(s) schemes raise `DomainError` with a message for the viewer. |
| `tiles.py` | The Tiles store. Reads and writes the user's Tiles file (atomic write), validates a Tile (name, URL, Extra allowed domains), generates the permanent Tile id, copies the Presets on first run, builds the Allowlist from all Tiles, and runs add/edit/remove as transactions with the Policy step. |
| `presets.py` | The four Presets (YouTube, Netflix, Twitch, Prime Video) and the single TODO about their Extra allowed domains. |
| `atomicfile.py` | `write_atomic()`: write a temporary file next to the target, flush it, rename it over the target. Used for the Tiles file and the generated Policy. |
| `paths.py` | The fixed file locations (Tiles file, base Policy, generated Policy, helper, respawn loop). Plain constants, never read from config or environment. |
| `policy.py` | The Policy builder: static base Policy + Tiles -> Policy dict. Also holds its two open-question TODOs (`policy reload`, `brave:// blocked`). |
| `helper.py` | The root Policy helper: its entry point `main()` and `rebuild_policy()`. |
| `apply.py` | `sudo_policy_step(run)`: the Policy step the Launcher hands to `TilesStore`; runs the helper through `sudo -n`. |
| `config.py` | Reads the one configuration file (`config/tv-nook.conf`) into a `Config`: user, TTY, HDMI card and device, remote ids, extra Brave flags. |
| `runner.py` | The subprocess boundary: `run(args)` is the only way any code starts an external command. |
| `fake_runner.py` | `FakeRunner`, the stand-in for `run()` that tests inject. It lives in this package, not in `launcher/tests/`, so tests import it as `tvnook.fake_runner`, the same way as every other module; the `.deb` leaves it out. |
| `browser.py` | The Browser: builds the Brave launch command, checks for a stale browser, closes gracefully then force-kills. Holds the two open-question TODOs. |
| `sway.py` | Sway: lists windows, closes a window, enforces "at most one App" and watches for new windows, all through `swaymsg` via the runner. `python3 -m tvnook.sway` runs the watcher in the session. Holds the window-identifier TODO. |
| `remote.py` | The remote setup (`python3 -m tvnook.remote`): turns the vendor and product ids from the config file (hex) into Sway's decimal input identifier and enables the remote's inputs. |
| `home.py` | The Home command (`python3 -m tvnook.home`): closes every non-Launcher window, waits, then force-kills Brave. |
| `close.py` | The Close command (`python3 -m tvnook.close`): closes the focused window gracefully, never the Launcher. |
| `icons.py` | Tile icons: `http_fetch` (the one place that touches the network: timeout, size cap, same host only), `IconStore` (finds the largest icon on the Tile's own site, falls back to `/favicon.ico`, stores one file per Tile id, finds the icons Tiles still lack). See "Icons" below. |
| `launcher_model.py` | The Launcher's logic with no GTK: which Tile is selected, what Enter and a click launch, how a Tile without an icon looks, how many columns fit, the hint text, loading the Tiles (Presets on first run). Fully tested. |
| `background.py` | `Background`: runs one slow job (saving a Tile with its icon, a Wi-Fi connect) on a worker thread and hands the result back on the GTK main loop (`GLib.idle_add`). Without a main loop it runs the job at once, which is what every test uses. |
| `tile_editor.py` | Add Tile, Edit and Remove without GTK: the dialogs' state (`TileForm`, `ChoiceDialog`), what each key does in them, and saving through the `TilesStore` transactions. Fully tested. |
| `launcher_dialogs.py` | The GTK 4 widgets that draw those dialogs over the Launcher window. Thin; not automatically tested (see `docs/checklist-phase-4-tiles.md`). |
| `launcher.py` | The Launcher window itself (GTK 4). Thin: draws what the model says and forwards keys, clicks and pointer movement to it. Not automatically tested; see `docs/checklist-phase-3-launcher.md`. |
| `sound.py` | Sound: lists the sound outputs from the read-only `pw-dump` JSON (parsed defensively: anything missing or odd is skipped, never raised) and uses `wpctl` for the default output, volume (5% steps, capped at 100%) and mute, all through the injected runner. Raises `SoundError` with a message for the viewer. |
| `wifi.py` | Wifi: lists Wi-Fi networks and connects to one with `nmcli` (terse output parsed, one entry per network name, the connected one first). Holds the documented limitation that the password is a command line argument. Raises `WifiError`, whose message never contains the password. |
| `power.py` | Power: `systemctl reboot` and `systemctl poweroff` (no sudo; the polkit rule in `data/polkit/` allows exactly these). Raises `PowerError`. |
| `container.py` | `in_container(run)`: `systemd-detect-virt --container`. Only a clean "none" means bare metal; any other answer counts as a container. |
| `widevine.py` | The Browser setup page address (`brave://settings/extensions`) and the three open Widevine questions, one TODO each, in this one place. |
| `settings_model.py` | The Settings pages' logic with no GTK: a menu (Sound, Wi-Fi, Power, Browser setup, Back; each of the last three only when its helper is given), the Sound, Wi-Fi (with password prompt) and Power (with "Are you sure?") pages; what each key, click and hover does; the message line. `make_settings()` builds the model for this machine and hides Wi-Fi in a container. Fully tested. |
| `settings_view.py` | The GTK 4 widgets for Settings: the top bar's Settings button and the page view. Thin; hand-checked with `docs/checklist-settings-sound.md`. |

## Settings and Sound

The Settings button sits in a top bar above the grid. `LauncherModel` highlights it when Up is pressed
on the first row of Tiles (it remembers the Tile and Down goes back to it), and Enter or a click opens
Settings. While Settings is open every key goes to `SettingsModel` and the grid ignores keys, clicks and
hovers. Escape (or BackSpace) goes back one level; every page also ends in a Back row for the touchpad.
`LauncherModel` only has a button if it is given a `SettingsModel`, so tests of the grid alone are
unchanged.

Sound state is never cached: after every change the page reads `wpctl get-volume` and `pw-dump` again,
so it shows what the system really has, also when a command failed. The default output is read from the
`default` metadata object of the dump (`default.audio.sink`, else `default.configured.audio.sink`);
without it no output is marked. Volume is changed only on the default output
(`@DEFAULT_AUDIO_SINK@`); choosing an output uses its PipeWire node id, checked to be a plain integer.
Volume has no touchpad control yet (Left and Right on the Volume row, for the remote).

### Wi-Fi, Power and Browser setup

**Wi-Fi** (`wifi.py`, bare metal only). `make_settings()` asks `systemd-detect-virt --container` once
at start-up and gives the model no `Wifi` in a container (or when the answer is unclear), so the menu
has no Wi-Fi row there. The page lists `nmcli --terse --fields IN-USE,SSID,SECURITY,SIGNAL device wifi
list`: one row per network name (the strongest access point wins, hidden networks are skipped), the
connected one first. Enter on an open network connects at once; on a secured one it opens a password
prompt. While the prompt is open `typing` is true: the GTK view shows a password field that gets every
key except Escape, and hands the text to `submit_password()` on Enter. A wrong password keeps the prompt
open with nmcli's reason (never the password). "Refresh" asks `nmcli device wifi rescan` first.

The password is passed as a list argument (`nmcli ... connect <ssid> password <password>`), never
through a shell, so it cannot be read as a command. The limitation: for the second or two the command
runs, it is visible in the process list to any user on the machine. `nmcli --ask` would avoid that
but needs a terminal. NetworkManager stores the password itself (root-only file); TV Nook never writes
it down. The connect call can take up to about a minute (nmcli waits at most 45 seconds); it runs on
a background worker (`background.py`), so the window stays alive: the message line says "Connecting to
...", input is ignored until it ends, and then the result is shown.

**Power** (`power.py`). Reboot and Power off each open an "Are you sure?" page with "No, go back" as the
highlighted row, so a stray Enter does nothing; only "Yes, ..." runs `systemctl reboot` or
`systemctl poweroff`. The `tv` user may do that through the polkit rule in `data/polkit/` (installed as
`/etc/polkit-1/rules.d/50-tv-nook.rules`), which allows exactly `org.freedesktop.login1.reboot` and
`org.freedesktop.login1.power-off` plus their `-multiple-sessions` and `-ignore-inhibit` variants,
so Power also works while another session (such as SSH) is open or a program holds a shutdown lock.
Nothing else (suspend, hibernate) is allowed.

**Browser setup** (`widevine.py`, `Browser.launch_setup()`). The button opens
`brave://settings/extensions`, where the Widevine switch is, as the App in its own Profile `_setup`
(a name no Tile id can have; the **Setup Profile** of the glossary, the one Profile that belongs
to no Tile, because Widevine is stored once for the shared data directory, ADR-0002). Like any App
it closes with Home, and the one-App rule in `sway.py`
lets it live because `brave://settings` is treated as one more allowed host.

## The Tiles-to-Policy path (ADR-0003)

```
tiles.json --(helper reads, re-validates)--> Allowlist + Shields entries
policy-base.json (static, shipped) ----------^                |
                                                              v
                                     /etc/brave/policies/managed/tv-nook.json
```

**Fixed paths** (`paths.py`):

| What | Path | Owner |
| --- | --- | --- |
| Tiles file | `/var/lib/tv-nook/tiles.json` | `tv` (the Launcher edits it) |
| Static base Policy | `/usr/share/tv-nook/policy-base.json` | root; replaced on every upgrade |
| Generated Policy | `/etc/brave/policies/managed/tv-nook.json` | root; written only by the helper |
| Helper | `/usr/lib/tv-nook/tv-nook-policy-helper` | root |

The Tiles file is in `/var/lib`, not in the `tv` home directory, so its place never depends on the
configured user. The base Policy is deliberately *not* in Brave's managed folder: Brave only sees
the one merged file, so two files can never disagree about the same setting.

**The helper** (`helper.py`) takes no arguments (any argument is refused), reads nothing but the
fixed Tiles file, and ignores the environment. With no Tiles file it uses the Presets. It then:

1. refuses symlinks (the Tiles file, its folder, the generated Policy file and its folder), and
   opens the Tiles file with `O_NOFOLLOW` where the OS has it, so a link swapped in at the last
   moment is refused too; it also refuses non-regular files and files over 1 MiB;
2. re-validates every URL and Extra allowed domain itself (same rules as the Launcher; a
   hand-edited file with `file:` or credentials is refused and the old Policy stays);
3. merges the base Policy with the generated entries and writes the result atomically (mode 0644
   so the `tv` user's Brave can read it). On any error it exits non-zero and the previous Policy
   is untouched.

**Merge rule** (`policy.py`): the base Policy is the starting point; the generated entries are
*added after* the base's own entries for the two generated keys:

* `URLAllowlist`: base entries (`brave://settings`, `brave://components`, for Widevine setup) plus
  the Allowlist from all Tiles.
* `BraveShieldsEnabledForUrls`: one entry per Allowlist domain, so Shields is switched on for every
  Tile's site. `bbc.co.uk` becomes `[*.]bbc.co.uk` (the site and its subdomains); a local
  `192.168.1.20:8096` stays exact.

Everything else in the base is copied as is. `URLBlocklist: ["*"]` blocks all URLs by default; the
base also blocks popups, turns background mode off, denies notifications and location, turns off
Brave's telemetry, rewards, wallet, VPN, AI chat, news, Tor and web discovery, and disables sync,
sign-in and metrics. No setting about the sandbox is ever written, so Brave's sandbox stays on
(a test checks the generated file never mentions it).

**Transactions** (`tiles.py`): `TilesStore(path, apply_policy=..., browser_data_dir=...)`. With a
Policy step given, `add()`, `edit()` and `remove()` do: validate, save atomically, run the Policy
step, and if the step raises, put the previous Tiles file back byte for byte (or delete the file if
there was none) and raise `TilesError`. A Tile is therefore only saved if its Policy applied.
`edit()` cannot change the Tile id, so a rename keeps the Profile. `remove(id, delete_profile=False)`
keeps the Profile (the folder named by the Tile id inside Brave's data directory, ADR-0002) unless
asked; it deletes it only after the Tile is really gone, and a failed Policy step deletes nothing.

In production the Policy step is `sudo_policy_step(run)` from `apply.py`, where `run` is the
project's one subprocess function `runner.run` (list of arguments, never a shell), wired in by the
Launcher. `apply.py` never builds a shell string and issues exactly
`["sudo", "-n", "/usr/lib/tv-nook/tv-nook-policy-helper"]`.

**Root and imports.** The helper runs as root, so the package it imports must live in a
root-owned folder (the package installs it into `/usr/lib/python3/dist-packages`, owned by root,
without the test double `fake_runner.py`), and the
script starts Python with `-I`. Do not `pip install -e` into a place the `tv` user can write for
a real install.

**Policy keys** are Brave's and Chromium's policy names (`DefaultPopupsSetting`, `BraveRewardsDisabled`,
`BraveShieldsEnabledForUrls`, ...), written from memory of their documentation; `brave://policy` on
the real machine shows any name Brave does not recognise (part of the manual checklist).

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
allowed domains. The caller passes the file's location in; the fixed production path is
`TILES_FILE` in `paths.py`. With a Policy step, add/edit/remove are transactions (see above).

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

**Version bound: `>= 5`, on purpose.** `domains.py` asks for `top_domain_under_public_suffix`, which
only exists from tldextract 5.3.0 (April 2025, checked against its changelog and the installed
5.4.0); every 5.x has the same answer under the older name `registered_domain` (deprecated in
5.3, same behaviour). So `domains.py` tries the new name and falls back to the old one, which keeps
`python3-tldextract (>= 5)` in `pyproject.toml` and `packaging/control` true on an Ubuntu that ships
an older 5.x. A test removes the new property and checks `bbc.co.uk` and `foo.github.io` still work.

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

The shared data directory is `<home of the user>/.config/tv-nook/browser` (`default_data_dir(config)`;
the home comes from the system's user database, as `tv-nook-setup-hardware` reads it with `getent`,
and is `/home/<user>` only where the system does not know the user, such as in the tests on Windows);
that is what the Launcher passes to `TilesStore` as `browser_data_dir`. The fixed Tiles file path
is in `paths.py` (see the Tiles-to-Policy section above).

## Sway, Home and Close (`sway.py`, `home.py`, `close.py`)

**`Sway(run=...)`** talks to Sway only through `swaymsg` and the injected runner:

* `windows()` runs `swaymsg -t get_tree -r` and returns a `Window(id, app_id, name, focused)` for
  every application window, tiled or floating. `id` is Sway's container id. An XWayland window has
  no `app_id`, so its X11 class is used instead. If `swaymsg` fails or prints something that is not
  JSON, it raises `SwayError` rather than pretend there are no windows.
* `close(window)` runs `swaymsg [con_id=N] kill`. Despite the name, Sway's `kill` only sends the
  window a close request (a graceful close); it does not signal the process. `close()` refuses the
  Launcher (`SwayError`), so *every* close path, Home, Close and the one-App rule, is unable to close it.
* `enforce_one_app(tiles)` closes every window that is neither the Launcher nor the App of one of
  the given Tiles, and returns what it closed. If several windows look like Apps, the oldest (lowest
  container id) stays. `tiles` is the list from `TilesStore.load()`.
* `wait_for_window_event(timeout)` runs `swaymsg -t subscribe '["window"]'` **without `-m`**, which
  prints the first window event and exits. The runner only returns when a command ends, so this
  gives "watching" with no streaming support: True if an event came, False on timeout.
* `watch(load_tiles)` loops: enforce the one-App rule, wait for the next event or 5 seconds, enforce
  again. The 5-second timeout is a safety net for an event that slips between two subscriptions.
  Any window event wakes it (focus, title change...), so it does a little needless work, never less.
  Whatever starts it (a later ticket's Sway config) should restart it if it exits with an error.

The Launcher is recognised by its Sway `app_id`, `LAUNCHER_APP_ID = "tv-nook-launcher"`. The
Launcher program must use the same id (for GTK4, the application id).

**Which windows count as an App.** Brave names an app-mode window `brave-<host>__<path>-<profile>`.
We match the general prefix `brave-` followed by the hostname of a current Tile's URL, and nothing
after it (no fixed suffix, because the exact form with a custom profile directory is not verified).
The host must end where the next part starts, so a window for `ads.example.net` does not count as
the App of a Tile for `example.net`. That is the one TODO about the identifier, at the top of
`sway.py`, and `is_app_window()` is the one function to change if the real format differs.

**Home** (`home(sway, browser)`, run as `python3 -m tvnook.home`): if only the Launcher is
present, it does nothing and returns `"already home"` (it does not even look for Brave). Otherwise it
closes every non-Launcher window gracefully, polls the window list every 0.5 s for up to 3 s, then
calls `Browser.close()` whatever happened, which finds any Brave still running for the shared data
directory, asks it to quit, and force-kills it after its own timeout. It returns `"closed"` or
`"forced"` (a window refused to close, or Brave had to be killed). A frozen page therefore costs at
most about 3 s plus the Browser's 5 s before the kill.

**Close** (`close_focused(sway)`, run as `python3 -m tvnook.close`): closes the focused window with
one `swaymsg [con_id=N] kill`, and does nothing if the focused window is the Launcher or nothing is
focused. It never force-kills anything: use Home for that.

**The watcher** (`python3 -m tvnook.sway`, `main()`): runs `Sway.watch()` against the Tiles file
(`--tiles` overrides it), so a Tile added or removed while it runs counts. With no Tiles file yet
the Presets decide. An unreadable Tiles file ends the watcher with a message and exit 1 instead of
meaning "no Tiles", which would close every App; the respawn loop starts it again. Windows with
the app id `DEBUG_TERMINAL_APP_ID` (`tv-nook-debug`, the debug terminal) are never closed by the
one-App rule, just like the Launcher, and they do not count as the App. Home and Close treat the
terminal like any other non-Launcher window.

**The remote** (`python3 -m tvnook.remote`, `remote.py`): Sway's config cannot read `tv-nook.conf`
and names inputs `<vendor>:<product>:<name>` with decimal ids, so this converts the hex ids, lists
Sway's inputs and runs `swaymsg input <id> events enabled` for each match. No ids in the config
means it does nothing; a remote that is not plugged in is a message, not an error. Not asked for as a
program of its own by any ticket; kept on purpose as the one place that reads the remote's ids from
`tv-nook.conf` for the session (Sway cannot), and where a later per-device setting goes. It only
enables inputs, so it can be removed together with its `exec_always` line in `sway.conf` without
affecting anything else.

Home and Close print a message on stderr and exit 1 on a Sway, Browser or config error, and exit 0
otherwise. The key bindings are in `config/sway.conf` (see `config/README.md`).

### Open questions

Two things can only be answered on the real machine. They are written once, as two `TODO(...)`
lines at the top of `browser.py`, and nowhere else: whether SIGTERM makes Brave exit fully, and the
extra-flags default for GPU video decoding (empty for now). The Sway window identifier question is
the one TODO at the top of `sway.py`.

## Launcher (`launcher_model.py` and `launcher.py`)

The Launcher is split so that nearly everything can be tested without GTK.

`LauncherModel(tiles, browser, columns)` holds the whole behaviour:

* `selected` is the index of the selected Tile (`None` when there are no Tiles). It starts on the
  first Tile.
* `press(key)` takes a GTK key name. `Left`/`Right` move by one Tile, `Up`/`Down` by one row; the
  selection stops at the edges (no wrap-around), and `Down` from the row above a shorter last row
  lands on the last Tile. `Return` and `KP_Enter` open the selected Tile's App with
  `Browser.launch(tile id, url)`. **Every other key, Escape included, does nothing on the grid**
  (except `Menu` and `F2`, see below), so nothing harmful can happen. Home is handled by Sway, not
  by the Launcher.
* `click(index)` selects and opens a Tile (a touchpad tap arrives as a click). `hover(index)` only
  selects it. Both ignore an index that is not a Tile.
* If the Browser refuses (`BrowserError`, for example it cannot read the process list) the text goes
  to `message`, shown above the hint bar until the next key press. The Launcher never crashes on it.

Helpers in the same file: `tile_look(tile)` (a Tile with no stored icon is
drawn as its first letter on a coloured square (see "Icons" below); the colour comes from a hash of the Tile **id**, so
renaming never changes it), `columns_for_width(pixels)` (one column per 320 px, at least 2, at most
8), `HINT` (the hint bar text; it lists only keys that work, so add to it as later tickets add keys),
`load_tiles(store)` (copies the Presets on first run, then loads;
an unreadable Tiles file raises `TilesError` and is left untouched, and the window shows the
message instead of the grid).

`launcher.py` is the GTK 4 window: fullscreen, undecorated, a scrolled grid, a message line and the
hint bar. Keys are caught in the capture phase and always consumed, so GTK never moves focus on its
own; the selected cell is focused only so the scrolled grid keeps it in view. The pointer selects on
real motion (the `motion` signal, not `enter`), because a Tile scrolling under a resting pointer
would otherwise steal the selection from the keyboard. It needs the system packages `python3-gi`
and `gir1.2-gtk-4.0` (PyGObject cannot be installed with pip, so it is not in `pyproject.toml`).
Its Sway `app_id` must be `sway.LAUNCHER_APP_ID` (`tv-nook-launcher`, imported, not retyped), or Home
and the one-App rule would treat the Launcher as an extra window and close it. GTK would reject that
name as an application id (it needs a dot), so the window sets it as the program name instead
(`GLib.set_prgname`) and the application has no id; this is checked in the manual checklist.
Start it in the Sway session with `python3 -m tvnook.launcher`; `--config`, `--tiles`,
`--icons-dir` point it at other files for trying it out. `config/sway.conf`
does this through the respawn loop.
The window background is a see-through dark (`rgba(16, 21, 27, 0.6)`) so Sway's wallpaper shows
behind the Tiles; the text stays readable on it. Each cell asks `IconStore.path_for(tile)` for the
Tile's icon and draws it in the 200 px square; if there is none, or the file cannot be decoded,
it draws the letter square instead.

**Where the Tiles file lives** is `paths.TILES_FILE` (`/var/lib/tv-nook/tiles.json`), the fixed path
the root Policy helper reads. The Launcher only reads it and, on first run, copies the Presets into
it; the folder must be writable by the `tv` user (`tv-nook-install` creates it, owned by that
user, and never touches the file inside). `--tiles` overrides the path
for trying the Launcher out. First run does not run the Policy step: install and upgrade already
build the Policy from the Presets when there is no Tiles file.

### Add, edit and remove Tiles (`tile_editor.py`, `launcher_dialogs.py`)

`LauncherModel(tiles, browser, columns, editor=None)` takes an optional `TileEditor(store)`. With an
editor the grid has one more cell after the last Tile, "+ Add Tile" (`add_index`, `cell_count`);
arrows reach it like any Tile. Without one (the Tiles file could not be read) there are no editing
keys and no Add cell, so a broken Tiles file is never overwritten.

* Enter or a click on the Add cell opens the **Add Tile** dialog: name, URL, Extra allowed domains
  (separated by commas or spaces).
* `Menu` key, `F2`, or a right-click (`context(index)`) on a Tile opens a menu with **Edit** and
  **Remove**. Edit reuses the dialog filled in; it calls `TilesStore.edit`, which never changes the
  Tile id, so a rename keeps the Profile (logins). Two Tiles with the same name get ids `same` and
  `same-2` and both work.
* Remove asks **Remove, keep logins** (selected by default), **Remove and delete logins** or
  **Cancel**.
* Saving (`model.submit_form`) runs the add/edit/remove transaction with the Policy step. A rejected
  URL, an empty name or a failed Policy step keeps the dialog open with a message in `dialog.error`
  and the previous Tiles file byte for byte. URL rules are the ones in `domains.py` (http/https only,
  a real hostname, no credentials, no `file:`; IPv4 with a port and `.lan`/`.local` names are
  accepted). A file-system error while saving is shown the same way.
* `Escape` closes any dialog or menu. While a dialog is open the grid is inert (arrows move inside
  the menu, clicks and hover behind it are ignored). While the form is open (`model.typing`) the
  window passes every key except Escape on to the text fields.
* Reordering Tiles is not supported.

After a save the model reloads the Tiles from the store, bumps `revision` (the window redraws the
grid when it changes) and selects the added or edited Tile, or the neighbour of a removed one.

The dialogs are widgets laid over the Launcher window (a `Gtk.Overlay`), not extra windows: a second
toplevel would count as a second App for Sway's one-App rule.

**Wiring.** `launcher.main()` builds the one `TilesStore(TILES_FILE, apply_policy=sudo_policy_step(runner.run),
browser_data_dir=default_data_dir(config))` (the wiring the Policy ticket left open) and hands it to a
`TileEditor`. First run still copies the Presets without running the Policy step. With
`--tiles` pointing at a scratch file on a machine without the sudoers rule, saving shows the
"Policy could not be applied" error, which is the intended behaviour.

## Icons (`icons.py`)

A Tile gets its icon from its own website, Presets included: nothing is shipped with TV Nook.
`IconStore(icons_dir)` does it:

* **Fetch** (`http_fetch`, the one function that touches the network; it uses only the standard
  library's `urllib`, so there is no new dependency). It refuses any URL that is not on the Tile's
  own host, follows a redirect only if it stays on that host (http to https is fine; another host,
  another port or a `file:` URL is refused, and nothing is requested from it), waits at most
  5 seconds per operation, and reads at most 512 KiB of a page or 1 MiB of an image. A page that is
  longer is cut off (the icon links are at the top); an image that is longer is refused. All
  failures, including a server that answers with garbage, become one `FetchError`. "Same host"
  (`host_key`) means the same hostname and the same port, where 80 and 443 count as "no port".
  The whole search for one Tile also has a 10 second budget.
* **Pick**: `<link rel="icon">`, `shortcut icon`, `apple-touch-icon` and `apple-touch-icon-precomposed`
  tags of the Tile's page. The largest `sizes="WxH"` wins; a missing size counts as 0, except for
  an apple-touch icon, which counts as 180 (what iOS assumes). SVG icons are skipped: the Launcher
  cannot be sure to draw them. Icons on another host are not even requested. The best five are tried
  in order; the first one that is really an image wins.
* **Fall back**: if the page cannot be fetched or no declared icon works, `/favicon.ico` on the same
  host is tried. If that fails too, nothing is stored and the Launcher draws the **letter square**
  (first letter on a colour taken from the Tile id), so every Tile always looks right.
* **Check what was downloaded**: only PNG and ICO are kept, decided by the file's own bytes and not
  by what the site claims, and a PNG larger than 2048 x 2048 is refused. The image is later decoded
  by GTK; this keeps it away from files nobody vouched for.
* **Store**: one file per Tile id, `<icons_dir>/<Tile id>.png` or `.ico` (the default folder is
  `paths.ICONS_DIR`, `/var/lib/tv-nook/icons`, owned by the `tv` user like the Tiles file; the
  `tv-nook-install` creates it). Storing a new icon removes the other extension, so there is never
  more than one. A rename keeps the icon because the id does not change. If a refresh finds nothing,
  the old icon is deleted: it belonged to the old address.
* **Missing icons**: `fill_missing(tiles)` runs `refresh` for every Tile whose `path_for` is None
  and returns how many icons it found. The Launcher calls it once at start-up on its own worker
  thread (`LauncherWindow.load_missing_icons`, a `Background` separate from the model's, so keys
  still work meanwhile) and redraws the grid if anything came. This is how the Presets get their
  icons after first run (which itself fetches nothing), and how a Tile whose site was down when it
  was saved gets another try at the next start. Each Tile without an icon costs up to 10 seconds
  of that background search at every start while its site stays unreachable.

**Hooked into the Tiles store**: `TilesStore(path, ..., icons=IconStore(...))`. After a successful
`add()`, the new Tile's icon is fetched; after `edit()`, it is fetched again if the URL changed (or
if the Tile has no icon yet); `remove()` deletes it. This happens *after* the Tile is saved and its
Policy applied, and `refresh()` never raises because of a website or a full disk, so an icon
problem can never stop a Tile being saved (and a Tile whose Policy step failed fetches nothing).
It blocks for at most about 10 seconds, so the Launcher saves on a background worker (see
`background.py` below): the message line says "Saving the Tile...", input is ignored until it ends.

**Not done here**: an icon that exists is never refreshed (a site's new logo is not picked up
until the Tile's URL is edited), and removing a Tile while the start-up search is still running
can leave that Tile's icon file behind.
