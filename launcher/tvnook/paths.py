"""The fixed file locations on the installed system.

These are plain strings, not read from any config file or environment variable:
the root Policy helper must not let its caller choose where it reads or writes
(ADR-0003). The helper's tests do not touch these; they pass temporary paths.
"""

# The user's Tiles. Owned by the `tv` user, so the Launcher can edit it; the root
# helper reads it but never trusts it (it re-validates every URL and refuses symlinks).
TILES_FILE = "/var/lib/tv-nook/tiles.json"

# The icons found on the Tiles' websites, one file per Tile id. Owned by `tv` like the Tiles file.
ICONS_DIR = "/var/lib/tv-nook/icons"

# The icons shipped with TV Nook for the Presets (installed from data/icons/).
BUNDLED_ICONS_DIR = "/usr/share/tv-nook/icons"

# The static base Policy: shipped by the package, replaced on every upgrade, root-owned.
# Deliberately NOT inside Brave's managed folder, so Brave never reads it on its own.
BASE_POLICY_FILE = "/usr/share/tv-nook/policy-base.json"

# The Policy Brave actually reads: base + Allowlist + Shields. Written only by the helper.
GENERATED_POLICY_FILE = "/etc/brave/policies/managed/tv-nook.json"

# The one command the sudoers rule lets the `tv` user run (see data/sudoers/tv-nook).
HELPER_FILE = "/usr/lib/tv-nook/tv-nook-policy-helper"

# The loop that restarts the Launcher and the one-App watcher if they end (see the Sway config).
RESPAWN_FILE = "/usr/lib/tv-nook/tv-nook-respawn"
