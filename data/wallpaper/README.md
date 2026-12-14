# data/wallpaper

| File | What it is |
| --- | --- |
| `wallpaper.png` | The picture Sway shows behind the Tiles: a dark blue gradient, 960 x 540 (Sway scales it to fill the screen, which a smooth gradient survives well). Installed as `/usr/share/tv-nook/wallpaper.png`; `config/sway.conf` points at that path. |

It was generated from two colours with a few lines of Python and is original to this project, so
it is covered by the repo's MIT licence. To use your own picture, change the `output * bg` line in
`/etc/tv-nook/sway.conf` instead of replacing this file, because a package upgrade replaces it.

`.gitattributes` marks it `binary` so Git never rewrites its bytes (the `data/**` rule would
otherwise treat it as text and change its line endings).
