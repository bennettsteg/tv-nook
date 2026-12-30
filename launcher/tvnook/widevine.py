# TODO(widevine profiles): does a Tile's Profile play DRM after Widevine is switched on in _setup?
# TODO(netflix quality): which quality does Netflix get in Brave on Linux?
# TODO(brave:// address): does the real machine open brave://settings/extensions from the CLI?
# TODO(widevine policy): can a policy switch Widevine on directly, making this page unnecessary?
WIDEVINE_SETTINGS_URL = "brave://settings/extensions"

# The setup window's own Wayland app id (Brave's `--class`). Brave names the window of a `brave://`
# page just "brave-browser", the same as any stray browser window, so the one-App watcher closed
# it within a second (seen on the real machine). A Tile's App needs none: its id has the host in it.
SETUP_APP_ID = "tv-nook-setup"
