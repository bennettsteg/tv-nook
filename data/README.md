# data

Data files the package installs on the target machine. They are not Python code.

| Folder | What it holds | Installed as |
| --- | --- | --- |
| `policy/` | The static base Policy for Brave. | `/usr/share/tv-nook/policy-base.json` |
| `icons/` | The Presets' icons (PNG) and the script that draws them. | `/usr/share/tv-nook/icons/<Tile id>.png` |
| `sudoers/` | The sudoers rule that lets the `tv` user run the Policy helper. | Template `/usr/share/tv-nook/sudoers`; `tv-nook-install` writes `/etc/sudoers.d/tv-nook` (mode 0440) from it for the configured user |
| `polkit/` | The polkit rule that lets the `tv` user reboot and power off, and nothing else. | Template `/usr/share/tv-nook/polkit.rules`; `tv-nook-install` writes `/etc/polkit-1/rules.d/50-tv-nook.rules` from it |
| `proxmox/` | The Proxmox host side for the LXC: an example of the container config lines and the host's udev rule for the remote, with `@NAME@` placeholders. | Examples in `/usr/share/tv-nook/proxmox/`; `tv-nook-setup-hardware --proxmox` fills them in |
| `wallpaper/` | The wallpaper Sway shows behind the Tiles. | `/usr/share/tv-nook/wallpaper.png` |

`packaging/build-deb.sh` copies these files into the package; `packaging/README.md` lists where
every file of the repository ends up. Line endings are forced to Unix by `.gitattributes`, so a
Windows checkout does not break them.
