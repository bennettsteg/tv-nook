# src/tvnook

The Python package. It holds the pure logic that turns a Tile into what the
browser may visit, and the Tiles-to-Policy path (the Policy builder, the root
helper and the Tile transactions). Nothing here touches Sway, GTK or Brave, so it
all runs on plain Windows too.

| File | What it does |
| --- | --- |
| `__init__.py` | Marks the folder as a package. |
| `domains.py` | Turns one URL into one Allowlist entry. Public hostnames give their Registrable domain (`www.bbc.co.uk` -> `bbc.co.uk`, `foo.github.io` stays `foo.github.io`). IPv4, single-label and `.lan`/`.local` hosts give the exact `host:port`. Bare IPv6, `file:`, credentials, empty hosts and non-http(s) schemes raise `DomainError` with a message for the viewer. |
| `tiles.py` | The Tiles store. Reads and writes the user's Tiles file (atomic write), validates a Tile (name, URL, Extra allowed domains), generates the permanent Tile id, copies the Presets on first run, builds the Allowlist from all Tiles, and runs add/edit/remove as transactions with the Policy step. |
| `presets.py` | The four Presets (YouTube, Netflix, Twitch, Prime Video) and the single TODO about their Extra allowed domains. |
| `atomicfile.py` | `write_atomic()`: write a temporary file next to the target, flush it, rename it over the target. Used for the Tiles file and the generated Policy. |
| `paths.py` | The fixed file locations (Tiles file, base Policy, generated Policy, helper). Plain constants, never read from config or environment. |
| `policy.py` | The Policy builder: static base Policy + Tiles -> Policy dict. Also holds the two open-question TODOs of this phase. |
| `helper.py` | The root Policy helper: its entry point `main()` and `rebuild_policy()`. |
| `apply.py` | `sudo_policy_step(run)`: the Policy step the Launcher hands to `TilesStore`; runs the helper through `sudo -n`. |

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
project's one subprocess function (list of arguments, never a shell), which is owned by the
configuration/runner ticket and wired in by the Launcher. `apply.py` never builds a shell string
and issues exactly `["sudo", "-n", "/usr/lib/tv-nook/tv-nook-policy-helper"]`.

**Root and imports.** The helper runs as root, so the package it imports must live in a
root-owned folder (the packaging phase installs it into `/usr/lib/python3/dist-packages`), and the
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
