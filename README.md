# About

TV Nook is a self-hosted, browser-only alternative to smart-TV platforms like Google TV, Fire TV and Roku OS. Install it on a mini PC and it boots straight into a clean launcher of tiles, with no desktop, no app store and no accounts. Every app is a website: add a tile and it opens fullscreen in its own Brave window, like a native app, with ad blocking and popup protection locked in by browser policy. Because everything runs through one browser, there is nothing else to install, update or secure. Built on Sway (Wayland) and a small launcher, and designed for a simple keyboard and touchpad remote. Installable as a single .deb.

If you are looking to get started with this setup I'd recommend a cheap mini pc with something like an intel N100 CPU, 8-16GBs of RAM and a small SSD since this has very low storage requirements.

After choosing your mini pc simply follow the steps detailed in the Install and Hardware setup guide below.

## Installation

My personal setup uses a Proxmox LXC Container with Ubuntu Server 26.04 LTS this works if you have an existing homelab and want to add a streaming UI for your TV.
Otherwise I'd simply recommend sticking with a standalone mini pc and again using Ubuntu Server 26.04 LTS

Installation only takes a single command, installing Brave as its own apt package along the way:

```
curl -fsSL https://github.com/bennettsteg/tv-nook/releases/latest/download/install.sh | bash -s -- --release
```

If Brave is not already available to apt, the script shows exactly what it would add (Brave's
signing key and one apt source that trusts only that key) and asks first; add `--yes` to skip the
question. Brave then gets its security updates from Brave's repository, not from TV Nook. The
package itself downloads nothing (only `install.sh --release` and the Settings Update row download, and only the `.deb`).
How the package is built and what it does on install, upgrade, removal and purge is written at
the top of `packaging/build-deb.sh`, `packaging/tv-nook-install` and `packaging/postrm`.

When it finishes, reboot (or `sudo systemctl start tv-nook`): the machine then boots straight into
the Launcher. For Netflix and other DRM sites, open **Settings > Browser setup** once and switch
Widevine on.

### Hardware Setup (ONE TIME)

The package deliberately leaves out the machine-specific steps, so an upgrade never touches the
audio hardware. For every machine that is one command, safe to repeat and able to undo itself:

```
sudo tv-nook-setup-hardware            # HDMI sound output, unmute, level
sudo tv-nook-setup-hardware --undo     # take it back
```

The HDMI card and device come from `TV_HDMI_CARD` and `TV_HDMI_DEVICE` in
`/etc/tv-nook/tv-nook.conf` (`aplay -l` shows them); `--card` and `--device` override them. The
command's header comment (`packaging/tv-nook-setup-hardware`) explains what it changes. The questions
only real hardware can answer are each one `TODO(...)` in the file that depends on it.

### Only in a container

A mini PC or a virtual machine needs nothing more. In an unprivileged Proxmox LXC the host must
also pass in the GPU, the sound card, `/dev/input` and `/run/udev`, and give the remote's receiver
the right permissions, which the package cannot do. Everything for that lives in `container/`: its
own command (`tv-nook-setup-container`, with `--proxmox` to print the host lines with the group
ids found in your container), the example lines and the numbered steps. Start with the header
comment of `container/tv-nook-setup-container`; the steps are in `container/proxmox/lxc.conf.example`.
If your remote has its own USB receiver, put its ids (from `lsusb` on the host) in
`TV_REMOTE_VENDOR_ID` and `TV_REMOTE_PRODUCT_ID` in `/etc/tv-nook/tv-nook.conf`.

## How to use

This app was created for use with alternatives to regular streaming sites. To get started with finding some sources you can visit [fmhy.net/video](https://fmhy.net/video) have fun sailing the high seas and stay safe 🏴‍☠️

#### Small Note on Sports Streaming:
Sports streams often play inside iframes hosted on other domains, which TV Nook blocks by default ("blocked by your organization"). TV Nook already allows `data:` frames, which many players use to check for sandboxing. For the rest, find the domains on a desktop browser: open the stream, press F12, go to **Network**, filter by **Doc**, and note the domains. Then add them to the Tile's **Extra allowed domains** and reopen the App.

## Updating

On the machine, open **Settings > Update**, answer the "Are you sure?" question with Yes and wait. It
downloads the latest release; if it is newer than the installed one it installs it and restarts the
screen on the new version (an open App is closed), and if not it says TV Nook is up to date. Your
Tiles, logins and edited `/etc/tv-nook` files are kept. It needs internet, and the root helper behind
it is explained in `docs/adr/0004-update-from-settings-with-a-second-root-helper.md`. Running the
install command again does the same from a terminal.


## Install from a checkout

To try your changes on a test machine (Ubuntu Server 26.04, a mini PC, a VM or an LXC), run `./install.sh`
as your normal user (it uses `sudo` where needed). It builds the `.deb` with `packaging/build-deb.sh
--dev` and installs it with apt, so it does exactly what the package does, with a `+dev<time>`
version that makes apt take your files every time. If Brave cannot be installed from the machine's
apt sources, it prints what it would add (Brave's signing key, one apt source line, `apt update`) and
asks before doing it; this script is the only place that ever adds Brave's repository, and any
answer except yes leaves the machine untouched (`--yes` answers it for you). The service is enabled but not started: start it
with `sudo systemctl start tv-nook` or reboot.

## Try the Sway session in Docker

`dev/sway-test.sh` runs the real Sway config, Launcher and Brave in a headless container and checks the
windows (Git Bash, WSL or Linux, with Docker running). Its header comment explains the options.

## Project Map

| Item | What it is |
| --- | --- |
| `launcher/` | The Python code (`launcher/tvnook`), its tests (`launcher/tests`, which describe behaviour and use only `tmp_path`) and the installed scripts (`launcher/scripts`: the two root helpers, for the Policy and for Update, and the respawn loop). |
| `config/` | Settings installed for the owner to edit (`tv-nook.conf` and the Sway session `sway.conf`, both conffiles). Their header comments explain how each is read. |
| `data/` | Static data files the package installs: the base Policy (its settings are explained in `launcher/tvnook/policy.py`), the sudoers and polkit rules and the wallpaper. |
| `container/` | Everything that only a container (an unprivileged Proxmox LXC) needs: its one-time setup command and the Proxmox host examples (with the numbered steps in `container/proxmox/lxc.conf.example`). Not needed on a mini PC or a virtual machine. |
| `packaging/` | The single `.deb`: control file, systemd service, install script, install/removal hooks, the one-time hardware (sound) setup command, the build script (its header lists where every file ends up), the package test and the ShellCheck runner. |
| `dev/` | Tools for trying changes on a development PC: `sway-test.sh` runs the real Sway config, Launcher and Brave headless in Docker and checks the windows (see "Try the Sway session in Docker"). Nothing here is part of the package. |
| `docs/` | Decisions (`adr/`: why Home closes the App, the shared browser data directory, the generated Policy with a root helper, Update from Settings with a second root helper) and agent settings (`agents/`). |
| `GLOSSARY.md` | The project vocabulary: Tile, Preset, App, Launcher, Home, Allowlist and so on. |
| `CLAUDE.md` | Pointers for AI agents working on the repo. |
| `pyproject.toml` | Package metadata, dependencies, and pytest and ruff configuration. |
| `.shellcheckrc` | ShellCheck configuration for the shell scripts. |
| `.gitignore` | Files git should not track. |
| `.gitattributes` | Keeps Unix line endings on the files that run on Linux. |
| `install.sh` | Install script: builds the `.deb` from this checkout and installs it, or with `--release` downloads the latest release (see "Installation" and "Install from a checkout"). The only thing that adds Brave's apt repository, and only after asking. |
| `.github/` | The CI workflow (`workflows/ci.yml`): ruff, ShellCheck and pytest on every push; a version tag builds the `.deb`. Its header comment explains the jobs. |
| `LICENSE` | MIT. |

## Development

Needs Python 3.10 or newer. Works on Linux and on plain Windows.

```
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # on Windows: .venv\Scripts\pip
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

On Linux, `packaging/check-shell.sh` runs ShellCheck on every shell script (run it in WSL or Docker
on Windows; `--list` shows which files it covers). CI (`.github/`) runs exactly these four commands
on every push. `packaging/test-package.sh` (also run by `pytest` where bash and dpkg exist)
installs the real `.deb` into a scratch folder. The one runtime dependency, `tldextract`, is explained
in `launcher/tvnook/domains.py`. The three symlink tests in `test_policy_helper.py` skip themselves on a
machine that cannot create symlinks (plain Windows without Developer Mode); run the suite once on Linux
or WSL to see them pass.
