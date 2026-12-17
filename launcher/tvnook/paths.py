"""The fixed file locations on the installed system.

Plain strings, not read from config or environment: the root Policy helper must not let its
caller choose where it reads or writes (ADR-0003). The Tiles file and icons live in /var/lib, not
the `tv` home, so their place never depends on the configured user.
"""

# The user's Tiles: owned by `tv` so the Launcher can edit it; the root helper never trusts it.
TILES_FILE = "/var/lib/tv-nook/tiles.json"

# The icons found on the Tiles' websites, one file per Tile id (owned by `tv`).
ICONS_DIR = "/var/lib/tv-nook/icons"

# The static base Policy: shipped, replaced on every upgrade, kept out of Brave's managed folder.
BASE_POLICY_FILE = "/usr/share/tv-nook/policy-base.json"

# The Policy Brave actually reads (base + Allowlist + Shields); only the helper writes it.
GENERATED_POLICY_FILE = "/etc/brave/policies/managed/tv-nook.json"

# The Policy helper, one of the two commands the sudoers rule lets `tv` run (data/sudoers/tv-nook).
HELPER_FILE = "/usr/lib/tv-nook/tv-nook-policy-helper"

# The loop that restarts the Launcher and the one-App watcher if they end.
RESPAWN_FILE = "/usr/lib/tv-nook/tv-nook-respawn"

# The second command the sudoers rule lets `tv` run: downloads the latest release and installs it
# (ADR-0004). Like the Policy helper it takes no arguments.
UPDATE_FILE = "/usr/lib/tv-nook/tv-nook-update"
