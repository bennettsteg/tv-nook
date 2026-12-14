"""The Policy builder: static base Policy + Tiles -> the Policy Brave will read.

The shipped base Policy holds everything that never changes (block all URLs,
popups off, telemetry off ...). This module adds the two parts that depend on
the user's Tiles:

* URLAllowlist              - the Allowlist: the domains the browser may visit.
* BraveShieldsEnabledForUrls - one Shields entry per Allowlist domain, so ad
                               blocking is switched on for every Tile's site.

Pure logic: no files, no root, so it runs on Windows too.
"""

# Open questions for this phase. They live here and nowhere else; each needs the
# real Brave on the real machine to answer.
#
# TODO(policy reload): How quickly does a running Brave pick up a rewritten Policy
#   file: immediately, after a few seconds, or only after a restart? Matters
#   because a Tile is saved as soon as the helper succeeds. Check with
#   brave://policy after adding a Tile while an App is open.
# TODO(brave:// blocked): Does URLBlocklist ["*"] also block brave://settings and
#   brave://components even though they are in URLAllowlist (the base Policy lists
#   them for Widevine setup)? (Whether a policy can enable Widevine directly is a
#   separate question; it lives in widevine.py with the other Browser setup ones.)

from tvnook.tiles import allowlist_for


def build_policy(tiles, base):
    """Return the Policy (a dict) for `tiles`, merged onto the static `base` Policy.

    List values the base already has (e.g. the browser's own settings pages in
    URLAllowlist) are kept and the generated entries are added after them.
    Raises TilesError if a Tile's URL or Extra allowed domain is not allowed.
    """
    allowlist = allowlist_for(tiles)
    generated = {
        "URLAllowlist": allowlist,
        "BraveShieldsEnabledForUrls": [_shields_pattern(entry) for entry in allowlist],
    }
    policy = dict(base)
    for key, entries in generated.items():
        policy[key] = list(dict.fromkeys([*base.get(key, []), *entries]))
    return policy


def _shields_pattern(entry):
    """Allowlist entry -> Brave content-setting pattern.

    "bbc.co.uk"         -> "[*.]bbc.co.uk"   (the site and all its subdomains)
    "192.168.1.20:8096" -> "192.168.1.20:8096" (an exact host and port)
    """
    return entry if ":" in entry else f"[*.]{entry}"
