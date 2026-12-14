"""The Presets: Tiles shipped with TV Nook, copied to the user's Tiles on first run.

Each Preset is a plain dict with the same fields a Tile has. After the copy the
user owns them (they can edit or delete them); this file is never read again
once the user has a Tiles file.
"""

# TODO(preset allow lists): the "allow" lists (Extra allowed domains) below only hold the
# sign-in domains we are fairly sure about. Verify each one on the real machine
# by signing in, and add whatever else the sign-in flow navigates to. This is
# the one place this open question lives.
PRESETS = [
    {
        "id": "youtube",
        "name": "YouTube",
        "url": "https://www.youtube.com",
        # Sign-in goes through accounts.google.com.
        "allow": ["google.com"],
    },
    {
        "id": "netflix",
        "name": "Netflix",
        "url": "https://www.netflix.com",
        "allow": [],
    },
    {
        "id": "twitch",
        "name": "Twitch",
        "url": "https://www.twitch.tv",
        "allow": [],
    },
    {
        "id": "prime-video",
        "name": "Prime Video",
        "url": "https://www.primevideo.com",
        # Sign-in goes through amazon.com.
        "allow": ["amazon.com"],
    },
]
