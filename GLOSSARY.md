# TV Nook

A self-hosted, browser-only alternative to smart-TV platforms. The machine boots into the Launcher, a grid of Tiles; each Tile opens a website fullscreen as an App.

## Language

**Tile**:
A saved entry in the Launcher: a name, a URL, an icon and optional Extra allowed domains. Has a permanent Tile id.
_Avoid_: Site, shortcut, app, bookmark

**Tile id**:
The permanent, lowercase identifier of a Tile. It never changes when the Tile is renamed, so the Tile's Profile keeps its logins.
_Avoid_: Slug, profile name

**Preset**:
A Tile shipped with TV Nook as a starting point. Copied to the user's own Tiles on first run, then owned by the user.
_Avoid_: Default tile, template

**App**:
The one running fullscreen browser window opened from a Tile. At most one App exists at a time.
_Avoid_: Window, session, instance

**Launcher**:
The fullscreen grid of Tiles. It is what is on screen when no App is running.
_Avoid_: Home screen (when meaning the program), dashboard, menu

**Home**:
The state where only the Launcher is showing, and the action (key) that gets you there by closing the running App.
_Avoid_: Back, minimise, background

**Update**:
The Settings row that downloads the latest TV Nook release, installs it and restarts the session if it is newer, after an "Are you sure?" step. Done by the root update helper.
_Avoid_: Upgrade, self-update, OTA

**Setup Profile**:
The one Profile that belongs to no Tile, named `_setup` (a name no Tile id can have). Browser setup opens the browser's own settings page in it, once, to switch Widevine on for the shared browser data directory.
_Avoid_: Setup Tile, admin Profile

**Profile**:
The separate browser identity (cookies, logins) belonging to one Tile, named by its Tile id.
_Avoid_: Account, user

## Access control

**Allowlist**:
The generated list of domains the browser may navigate to. Built from all Tiles; nobody edits it by hand.
_Avoid_: Whitelist, domain list

**Extra allowed domains**:
Optional additional domains a single Tile needs for navigation, typically a login page on another domain (the `allow` field).
_Avoid_: Extra domains, exceptions

**Registrable domain**:
The part of a hostname a site owner can register, such as `netflix.com` or `bbc.co.uk`. Each Tile contributes its Registrable domain to the Allowlist.
_Avoid_: Base domain, root domain, TLD+1

**Policy**:
The browser configuration file generated from the Allowlist plus TV Nook's fixed settings (popups blocked, telemetry off).
_Avoid_: Browser config, rules
