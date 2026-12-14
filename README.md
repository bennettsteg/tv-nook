TV Nook is a self-hosted, browser-only alternative to smart-TV platforms like Google TV, Fire TV and Roku OS. Install it on a mini PC and it boots straight into a clean home screen of tiles, with no desktop, no app store and no accounts. Every app is a website: add a tile and it opens fullscreen in its own Brave window, like a native app, with ad blocking and popup protection locked in by browser policy. Because everything runs through one browser, there is nothing else to install, update or secure. Built on Sway (Wayland) and a small launcher, and designed for a simple keyboard and touchpad remote. Installable as a single .deb.

## Layout

Every folder has a README that explains each file in it.

| Item | What it is |
| --- | --- |
| `launcher/` | The Python code (`launcher/tvnook`), its tests (`launcher/tests`) and the installed entry-point scripts (`launcher/scripts`). |
| `config/` | Settings installed for the owner to edit (`tv-nook.conf` and the Sway session `sway.conf`, both conffiles). |
| `data/` | Static data files the package installs: the base Policy, the sudoers rule, the wallpaper and the Presets' icons. |
| `docs/` | Decisions (`adr/`), agent settings (`agents/`) and manual checklists. |
| `GLOSSARY.md` | The project vocabulary: Tile, Preset, App, Launcher, Home, Allowlist and so on. |
| `CLAUDE.md` | Pointers for AI agents working on the repo. |
| `pyproject.toml` | Package metadata, dependencies, and pytest and ruff configuration. |
| `.shellcheckrc` | ShellCheck configuration for the shell scripts that arrive in later phases. |
| `.gitignore` | Files git should not track. |
| `.gitattributes` | Keeps Unix line endings on the files that run on Linux. |
| `install.sh` | Development install script (empty placeholder until the packaging phase). |
| `LICENSE` | MIT. |

## Development

Needs Python 3.10 or newer. Works on Linux and on plain Windows.

```
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # on Windows: .venv\Scripts\pip
.venv/bin/pytest
.venv/bin/ruff check .
```

On Linux, `shellcheck $(git ls-files '*.sh')` checks the shell scripts (run it in WSL or Docker on
Windows). The one runtime dependency, `tldextract`, is explained in `launcher/tvnook/README.md`.
