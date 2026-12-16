"""The Presets: Tiles shipped with TV Nook, copied to the user's Tiles on first run.

Each is a plain dict with the same fields as a Tile. After the copy the user owns them, and this
file is not read again once a Tiles file exists.
"""

# TODO(preset allow lists): "allow" (Extra allowed domains) only holds the sign-in domains we are
# fairly sure about. Verify each by signing in on the real machine and add what else it needs.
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
