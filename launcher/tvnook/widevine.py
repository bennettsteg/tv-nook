"""Browser setup: the page where Widevine is switched on, for Netflix-type playback.

Netflix and similar sites play protected (DRM) video only if the browser's Widevine
component is on. Brave ships with it off, and it is a setting only a person can switch
(Settings > Browser setup opens the page; Browser.launch_setup() opens it). The page needs
to be reachable although the Policy blocks everything else: the base Policy allows
`brave://settings` and `brave://components` (data/policy/policy-base.json).

OPEN QUESTIONS (the only ones for Browser setup; all need the real hardware and Netflix)
----------------------------------------------------------------------------------------
TODO(widevine profiles): does a Tile's Profile play DRM content after Widevine was
     switched on in the setup Profile (`_setup`), or must it be switched on again for
     each Profile? (Brave keeps the Widevine switch in the browser-wide Local State, so
     one switch is expected to be enough; unverified.)
TODO(netflix quality): which quality does Netflix give in Brave on Linux (Widevine
     L3 normally means at most 720p), and does it change with the extra flags?
TODO(widevine policy): can a policy or a preference switch Widevine on directly, so no
     settings page is needed? If so, this page and the two Policy entries for
     `brave://settings` and `brave://components` can go. Related and also open: whether
     the blanket URLBlocklist really lets those two pages through (see policy.py).
"""

# The page with the Widevine switch.
WIDEVINE_SETTINGS_URL = "brave://settings/extensions"
