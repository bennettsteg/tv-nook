# launcher/scripts

Small executable entry points that are installed on the target machine.

| File | What it is |
| --- | --- |
| `tv-nook-policy-helper` | The root Policy helper (ADR-0003). Starts `tvnook.helper.main()`; all logic is in `launcher/tvnook/helper.py`. Installed as `/usr/lib/tv-nook/tv-nook-policy-helper`, mode 0755, owned by root. The first line `#!/usr/bin/python3 -I` runs Python in isolated mode because the script runs as root. For development on a machine without root use `python -m tvnook.helper`, which uses the same fixed paths, so it is only useful on the real system. |
| `tv-nook-respawn` | `tv-nook-respawn COMMAND [ARG...]` runs the command and starts it again whenever it ends, after `TV_NOOK_RESPAWN_DELAY` seconds (default 1; the pause stops a program that fails at once from being restarted hundreds of times a second). The Sway config starts the Launcher and the one-App watcher through it. Installed as `/usr/lib/tv-nook/tv-nook-respawn`, mode 0755. A bash script, so ShellCheck covers it. |

`packaging/build-deb.sh` installs both with mode 0755, owned by root (the `.deb` records the
owner; the `tv` user cannot change them).
