# data/icons

The icons shipped for the four Presets, one 256 x 256 PNG per Preset, named by Tile id.

| File | What it is |
| --- | --- |
| `youtube.png`, `netflix.png`, `twitch.png`, `prime-video.png` | The Preset icons: a rounded square in the service's brand colour with a simple symbol (play button, N, speech bubble, play button with smile). Installed as `/usr/share/tv-nook/icons/<Tile id>.png`. |
| `make_icons.py` | Draws the four PNGs with only the Python standard library (`python data/icons/make_icons.py`). A development tool: not installed. |

These are simple stand-ins in each brand's colour, **not** the official logos: those are trademarks
and cannot be copied into an MIT repository. To use real artwork, replace the PNG files (any PNG up
to 2048 x 2048 works, a square 256 x 256 is best). The Launcher uses a bundled icon only while the
Tile still points at the Preset's own address and has no icon fetched from its site (see
`IconStore.path_for` in `launcher/tvnook/icons.py`). `.gitattributes` marks `*.png` as binary so
a Windows checkout never alters them.
