# src/tvnook

The Python package. Phase 1 holds the pure logic that turns a Tile into what the
browser may visit. Nothing here touches Sway, GTK or Brave, so it all runs on
plain Windows too.

| File | What it does |
| --- | --- |
| `__init__.py` | Marks the folder as a package. |
| `domains.py` | Turns one URL into one Allowlist entry. Public hostnames give their Registrable domain (`www.bbc.co.uk` -> `bbc.co.uk`, `foo.github.io` stays `foo.github.io`). IPv4, single-label and `.lan`/`.local` hosts give the exact `host:port`. Bare IPv6, `file:`, credentials, empty hosts and non-http(s) schemes raise `DomainError` with a message for the viewer. |
| `tiles.py` | The Tiles store. Reads and writes the user's Tiles file (atomic write), validates a Tile (name, URL, Extra allowed domains), generates the permanent Tile id, copies the Presets on first run, and builds the Allowlist from all Tiles. |
| `presets.py` | The four Presets (YouTube, Netflix, Twitch, Prime Video) and the single TODO about their Extra allowed domains. |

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
