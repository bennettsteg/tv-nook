from tvnook.tiles import allowlist_for

# TODO(policy reload): how quickly does a running Brave pick up a rewritten Policy file?
# TODO(brave:// blocked): does URLBlocklist ["*"] block brave://settings and brave://components
#   although both are in URLAllowlist?


def build_policy(tiles, base):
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
    return entry if ":" in entry else f"[*.]{entry}"
