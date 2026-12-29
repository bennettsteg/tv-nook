"""Builds the browser Policy: the shipped base Policy plus the parts that depend on the Tiles.

It adds the Allowlist after the base's own `URLAllowlist` entries and one ad-blocking Shields entry
per allowed domain (`bbc.co.uk` -> `[*.]bbc.co.uk`, a local `host:port` stays exact). The base
(data/policy/policy-base.json, which cannot hold comments) blocks every URL by default, allows
`data:` (stream players load a small `data:` iframe to detect sandboxing and show "Remove sandbox
attributes" when it is blocked; tested in Brave: `data:` frames load only with this entry), blocks
popups, notifications and location, turns off Brave's extras and telemetry, and never touches the
sandbox. Pure logic with no files or root, so it runs on Windows too.
"""

# Open questions (they need the real Brave to answer; each lives here only):
# TODO(policy reload): how quickly does a running Brave pick up a rewritten Policy file?
#   Check brave://policy after adding a Tile while an App is open.
# TODO(brave:// blocked): does URLBlocklist ["*"] also block brave://settings and
#   brave://components although they are in URLAllowlist (needed for Widevine setup)?
#   Not answered yet, and the Docker test (dev/) could not: Brave 159 there opened a `brave://`
#   address from the command line as a New Tab page with the Policy and also with no Policy at all
#   (an `https://` address opened fine), so the Policy was ruled out as the reason the window
#   vanished (that was the one-App watcher: see SETUP_APP_ID in widevine.py).

from tvnook.tiles import allowlist_for


def build_policy(tiles, base):
    """Return the Policy (a dict) for `tiles`, merged onto the static `base` Policy.

    Entries the base already lists are kept, the generated ones follow. Raises TilesError
    if a Tile's URL or Extra allowed domain is not allowed.
    """
    allowlist = allowlist_for(tiles)  # validates every URL again
    generated = {
        "URLAllowlist": allowlist,
        "BraveShieldsEnabledForUrls": [_shields_pattern(entry) for entry in allowlist],
    }
    policy = dict(base)
    for key, entries in generated.items():
        policy[key] = list(
            dict.fromkeys([*base.get(key, []), *entries])
        )  # base first, no duplicates
    return policy


def _shields_pattern(entry):
    """Allowlist entry -> Brave content-setting pattern.

    "bbc.co.uk"         -> "[*.]bbc.co.uk"   (the site and all its subdomains)
    "192.168.1.20:8096" -> "192.168.1.20:8096" (an exact host and port)
    """
    return entry if ":" in entry else f"[*.]{entry}"
