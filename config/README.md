# config

Files that are installed onto the machine as settings the owner may edit.

| File | What it is |
| --- | --- |
| `tv-nook.conf` | The one TV Nook configuration file: user, TTY, HDMI card and device, remote vendor and product ids, extra Brave flags. Installed as `/etc/tv-nook/tv-nook.conf`. |
| `sway.conf` | The Sway session: forced fullscreen, hidden idle cursor, wallpaper, the hotkeys, the shortcuts-inhibitor switch, and what starts with the session (Launcher, one-App watcher, remote setup). Installed as `/etc/tv-nook/sway.conf`; the service starts Sway with `sway --config /etc/tv-nook/sway.conf`. |

## How the file is read

It is plain `KEY=value` lines, which is also valid shell. Three kinds of reader use it:

* shell scripts `source` it. The package's install script (`packaging/tv-nook-install`) does, and
  writes the service's `User=` and TTY settings from `TV_USER` and `TV_TTY` into a systemd drop-in,
  because systemd cannot read a file while it starts a unit. So after editing those two values run
  `sudo /usr/lib/tv-nook/tv-nook-install` (safe to repeat);
* Python reads it with `tvnook.config.load_config()` (`launcher/tvnook/config.py`);
* `launcher/tests/test_config.py` loads the shipped file both ways and checks they agree.

To keep the readers in agreement, a value may not contain `$`, a backtick, a quote or a backslash
inside it, and each value is checked against a pattern (for example the remote ids are four hex
digits). A bad line is refused with its line number rather than guessed at. Unknown keys are
ignored, so a newer file still loads in older code. A missing file gives the built-in defaults.

## Conffile

The file is a Debian conffile: it is installed under `/etc`, so `dpkg` keeps the owner's edits on
upgrade and asks before replacing a changed file. The package installs it to
`/etc/tv-nook/tv-nook.conf`. The package is built by hand (no debhelper), so both files are listed
in `packaging/conffiles`; a test checks that list. `sway.conf` is a separate file and a separate
conffile. Purging the package removes both files, edits included; plain removal keeps them.

A `.gitattributes` rule keeps `tv-nook.conf` (and shell scripts) on Unix line endings even when checked out on Windows, because a stray carriage return would end up inside every value a shell reads.

## Why the Sway config lives here

`sway.conf` is a setting the owner may tune (a different wallpaper, other keys once the remote's
real keycodes are known), and it is installed under `/etc` so it is a conffile and dpkg keeps those
edits across upgrades. That is what `config/` is for. The wallpaper picture it points at is
shipped data, not a setting, so it lives in `data/wallpaper/`; the respawn loop it starts is an
executable and lives in `launcher/scripts/`.

## sway.conf

Read top to bottom: windows and cursor, the shortcuts inhibitor, the hotkeys, the wallpaper, what
starts with the session, and the open questions.

* **Fullscreen.** Two `for_window` rules (one for Wayland `app_id`, one for X11 `class`) make every
  window fullscreen, so there are no borders or bars. This includes the debug terminal, on purpose:
  it covers the screen like everything else, and Home closes it.
* **Cursor.** `seat * hide_cursor 3000` hides the pointer after 3 seconds of no movement.
* **Shortcuts inhibitor.** `seat * shortcuts_inhibitor disable` stops a web page from asking Sway
  to hand it every key, so the hotkeys below work whatever has focus.
* **Hotkeys.**

  | Key | Does |
  | --- | --- |
  | `XF86HomePage`, `Super+Escape` | Home: `python3 -m tvnook.home`. The command is one `set $home_cmd` line, so the two keys cannot drift apart. Plain `Home` is deliberately not used because it breaks Home/End in text fields. |
  | `Super+q` | Close: `python3 -m tvnook.close` (the focused window only, never the Launcher). |
  | `Alt+Left` | Back inside an App. **Not bound on purpose**: with the inhibitor off an unbound key goes straight to Brave, which already treats it as Back. |
  | `XF86AudioRaiseVolume`, `XF86AudioLowerVolume`, `XF86AudioMute` | `wpctl` on the default sound output (volume capped at 100 percent). |
  | `Super+Return` | Debug terminal: `foot --app-id tv-nook-debug`. The one-App watcher leaves that app id alone; Home still closes it. |

  Sway has no name `Super` for a modifier, so the config writes `Mod4` (the Super key) through
  `set $super Mod4`. Sway cannot bind two key combinations in one `bindsym`, so Home is two
  adjacent lines that share one command.
* **Wallpaper.** `output * bg /usr/share/tv-nook/wallpaper.png fill #10151b`; the colour shows if
  the picture is missing. The Launcher window is semi-transparent so the picture is behind the Tiles.
* **Session.** The Launcher and the one-App watcher (`python3 -m tvnook.sway`) both start through
  `/usr/lib/tv-nook/tv-nook-respawn`, which restarts them whenever they end.
  `exec_always python3 -m tvnook.remote` looks the remote up by the vendor and product ids in
  `tv-nook.conf` (Sway names inputs `<vendor>:<product>:<name>` in decimal and cannot read
  `tv-nook.conf`, so a small program does it).
* **Dependencies the config assumes.** `foot` (the debug terminal) and `wpctl` (from WirePlumber).
  Both are dependencies of the package (`packaging/control`).

### Open questions

Two things only the real hardware can answer. Each is one `TODO(...)` at the bottom of
`sway.conf` and nowhere else: `TODO(shortcut inhibition)` (does disabling the inhibitor keep Home
working in a Brave app window, and does the unbound Alt+Left still reach Brave as Back) and `TODO(remote keycodes)` (what the Rii X8 sends for its extra
keys). `launcher/tests/test_sway_config.py` checks there are exactly these two.
