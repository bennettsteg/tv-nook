TV Nook is a self-hosted, browser-only alternative to smart-TV platforms like Google TV, Fire TV and Roku OS. Install it on a mini PC and it boots straight into a clean home screen of tiles, with no desktop, no app store and no accounts. Every app is a website: add a tile and it opens fullscreen in its own Brave window, like a native app, with ad blocking and popup protection locked in by browser policy. Because everything runs through one browser, there is nothing else to install, update or secure. Built on Sway (Wayland) and a small launcher, and designed for a simple keyboard and touchpad remote. Installable as a single .deb.

## Layout

Every folder has a README that explains each file in it.

| Item | What it is |
| --- | --- |
| `launcher/` | The Python code (`launcher/tvnook`), its tests (`launcher/tests`) and the installed entry-point scripts (`launcher/scripts`). |
| `config/` | Settings installed for the owner to edit (`tv-nook.conf` and the Sway session `sway.conf`, both conffiles). |
| `data/` | Static data files the package installs: the base Policy, the sudoers rule, the wallpaper, the Presets' icons and the Proxmox host examples (`data/proxmox/`). |
| `packaging/` | The single `.deb`: control file, systemd service, install script, install/removal hooks, the one-time hardware setup command, the build script and the package test. |
| `docs/` | Decisions (`adr/`), agent settings (`agents/`) and manual checklists. |
| `GLOSSARY.md` | The project vocabulary: Tile, Preset, App, Launcher, Home, Allowlist and so on. |
| `CLAUDE.md` | Pointers for AI agents working on the repo. |
| `pyproject.toml` | Package metadata, dependencies, and pytest and ruff configuration. |
| `.shellcheckrc` | ShellCheck configuration for the shell scripts. |
| `.gitignore` | Files git should not track. |
| `.gitattributes` | Keeps Unix line endings on the files that run on Linux. |
| `install.sh` | Development install script (empty placeholder until the development install script ticket). |
| `LICENSE` | MIT. |

## Install

On Ubuntu Server 26.04 LTS (bare metal or an unprivileged Proxmox LXC). The package depends on
Brave and never downloads anything, so add Brave's own apt repository first. This is what the
commands do (check <https://brave.com/linux/> for the current form): download Brave's signing key
into `/usr/share/keyrings`, add one apt source that trusts only that key, and refresh the package
list.

```
sudo curl -fsSLo /usr/share/keyrings/brave-browser-archive-keyring.gpg \
  https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main" \
  | sudo tee /etc/apt/sources.list.d/brave-browser-release.list
sudo apt update
sudo apt install ./tv-nook_<version>_all.deb
```

Without Brave, `apt install` stops and says `tv-nook` depends on `brave-browser`. What you trust
is only that one key (used for that one source) and the `brave-browser` package it signs; TV Nook
itself downloads nothing. Everything about the package, including how to build it
(`packaging/build-deb.sh`), is in `packaging/README.md`.

## Hardware setup (one time)

The package deliberately leaves out the machine-specific steps, so an upgrade never touches
`fstab` or the audio hardware. They are one command, safe to repeat and able to undo itself:

```
sudo tv-nook-setup-hardware            # /run/udev mount (containers), HDMI sound output, unmute
sudo tv-nook-setup-hardware --undo     # take it back
tv-nook-setup-hardware --proxmox       # print the Proxmox host lines, with this container's group ids
```

The HDMI card and device come from `TV_HDMI_CARD` and `TV_HDMI_DEVICE` in
`/etc/tv-nook/tv-nook.conf` (`aplay -l` shows them); `--card` and `--device` override them.

In an unprivileged Proxmox LXC the host must also pass in the GPU, the sound card, `/dev/input` and
`/run/udev`, and give the remote's receiver the right permissions. The package cannot do that. The
ready-to-use example lines (container config and udev rule) and the numbered steps, in order, are in
`data/proxmox/README.md`; the command above prints them with the group ids found in your container
instead of ones copied from another machine. The open hardware questions are listed in
`packaging/README.md`, and the manual checklist is `docs/checklist-hardware-setup.md`.

## Development

Needs Python 3.10 or newer. Works on Linux and on plain Windows.

```
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # on Windows: .venv\Scripts\pip
.venv/bin/pytest
.venv/bin/ruff check .
```

On Linux, `shellcheck $(git ls-files '*.sh') launcher/scripts/tv-nook-respawn packaging/tv-nook-install
packaging/postinst packaging/prerm packaging/postrm` checks the shell scripts (run it in WSL or
Docker on Windows). `packaging/test-package.sh` (also run by `pytest` where bash and dpkg exist)
installs the real `.deb` into a scratch folder. The one runtime dependency, `tldextract`, is explained in `launcher/tvnook/README.md`.
