"""The Browser setup page address: where Widevine (DRM playback, e.g. Netflix) is switched on.

Brave ships with Widevine off and only a person can switch it, so Settings > Browser setup opens
this page; the base Policy allows `brave://settings` and `brave://components` for it.

It opens as an App in its own Profile `_setup`, the one Profile that belongs to no Tile, because
Widevine is stored once for the shared data directory (ADR-0002).

Open questions (need the real hardware and Netflix; each lives here only):
TODO(widevine profiles): does a Tile's Profile play DRM after Widevine is switched on in the setup
     Profile (`_setup`)? One switch should be enough (browser-wide Local State); unverified.
TODO(netflix quality): which quality does Netflix give in Brave on Linux (Widevine L3: usually
     720p at most), and do the extra flags change it?
TODO(widevine policy): can a policy switch Widevine on directly? If so, this page and its two
     Policy entries can go.
"""

# The page with the Widevine switch.
WIDEVINE_SETTINGS_URL = "brave://settings/extensions"
