# data

Data files the package will install on the target machine. They are not Python code.

| Folder | What it holds | Installed as |
| --- | --- | --- |
| `policy/` | The static base Policy for Brave. | `/usr/share/tv-nook/policy-base.json` |
| `icons/` | The Presets' icons (PNG) and the script that draws them. | `/usr/share/tv-nook/icons/<Tile id>.png` |
| `sudoers/` | The sudoers rule that lets the `tv` user run the Policy helper. | `/etc/sudoers.d/tv-nook` (mode 0440) |
| `polkit/` | The polkit rule that lets the `tv` user reboot and power off, and nothing else. | `/etc/polkit-1/rules.d/50-tv-nook.rules` |
| `wallpaper/` | The wallpaper Sway shows behind the Tiles. | `/usr/share/tv-nook/wallpaper.png` |

Installing is the packaging phase's job; until then nothing copies these files anywhere. Line
endings are forced to Unix by `.gitattributes`, so a Windows checkout does not break them.
