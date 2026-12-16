# docs

| Item | What it holds |
| --- | --- |
| `adr/` | Architecture decision records: choices that are costly to reverse. |
| `agents/` | Settings for the AI agent skills used on this repo (issue tracker, labels, domain docs). |
| `checklist-phase-1.md` | The short manual checklist for phase 1 (Tiles, Domains and Presets). |
| `checklist-phase-2-browser.md` | The short manual checklist for the configuration and Browser phase (config file, runner, launch and close an App). |
| `checklist-policy.md` | The short manual checklist for the Policy helper and Tile transactions. |
| `checklist-sway-home-close.md` | The short manual checklist for Sway window control and the Home and Close commands. |
| `checklist-icons.md` | The short manual checklist for Tile icons (fetch from the site, fallbacks, one icon per Tile, missing icons found at start-up, shown in the Launcher). |
| `checklist-settings-sound.md` | The short manual checklist for the Settings button and the Sound page (outputs, default, volume, mute, PipeWire not running). |
| `checklist-settings-wifi-power.md` | The short manual checklist for the Wi-Fi page (bare metal), Power with "Are you sure?" and the polkit rule, the Browser setup button and the open Widevine questions. |
| `checklist-hardware-setup.md` | The short manual checklist for the hardware setup command (HDMI sound, unmute, rerun and undo), the same on every machine. The container checklist is `container/checklist-container.md`. |
| `checklist-packaging.md` | The short manual checklist for the `.deb` (build, install on bare metal and in the LXC, the service at boot, restart on failure, upgrade, removal and purge, the TTY-in-LXC question). |
| `checklist-dev-install-ci.md` | The short manual checklist for the development install script (`install.sh`: asks before adding Brave's apt repository, builds and installs the package, same result as the release package) and CI (ruff, ShellCheck, pytest on every push; a tag builds the `.deb`). |
| `checklist-sway-session.md` | The short manual checklist for the Sway session (fullscreen, cursor, wallpaper, hotkeys, respawn, shortcuts inhibitor, watcher, remote). |
| `checklist-phase-4-tiles.md` | The short manual checklist for adding, editing and removing Tiles in the Launcher. |
| `checklist-phase-3-launcher.md` | The short manual checklist for the Launcher grid (fullscreen, arrows, Enter, click, Escape, hint bar, first-run Presets). |
