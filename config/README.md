# config

Files that are installed onto the machine as settings the owner may edit.

| File | What it is |
| --- | --- |
| `tv-nook.conf` | The one TV Nook configuration file: user, TTY, HDMI card and device, remote vendor and product ids, extra Brave flags. Installed as `/etc/tv-nook/tv-nook.conf`. |

## How the file is read

It is plain `KEY=value` lines, which is also valid shell. Three kinds of reader use it:

* shell scripts and the systemd service `source` it (or load it with `EnvironmentFile=`);
* Python reads it with `tvnook.config.load_config()` (`launcher/tvnook/config.py`);
* `launcher/tests/test_config.py` loads the shipped file both ways and checks they agree.

To keep the readers in agreement, a value may not contain `$`, a backtick, a quote or a backslash
inside it, and each value is checked against a pattern (for example the remote ids are four hex
digits). A bad line is refused with its line number rather than guessed at. Unknown keys are
ignored, so a newer file still loads in older code. A missing file gives the built-in defaults.

## Conffile

The file is a Debian conffile: it is installed under `/etc`, so `dpkg` keeps the owner's edits on
upgrade and asks before replacing a changed file. The packaging phase installs it to
`/etc/tv-nook/tv-nook.conf` (files under `/etc` are conffiles automatically when built with
debhelper; if the package is built by hand, list it in `DEBIAN/conffiles`). Sway's own config is a
separate file and a separate conffile.

A `.gitattributes` rule keeps `tv-nook.conf` (and shell scripts) on Unix line endings even when checked out on Windows, because a stray carriage return would end up inside every value a shell reads.
