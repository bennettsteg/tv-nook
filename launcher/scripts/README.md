# launcher/scripts

Small executable entry points that are installed on the target machine.

| File | What it is |
| --- | --- |
| `tv-nook-policy-helper` | The root Policy helper (ADR-0003). Starts `tvnook.helper.main()`; all logic is in `launcher/tvnook/helper.py`. Installed as `/usr/lib/tv-nook/tv-nook-policy-helper`, mode 0755, owned by root. The first line `#!/usr/bin/python3 -I` runs Python in isolated mode because the script runs as root. For development on a machine without root use `python -m tvnook.helper`, which uses the same fixed paths, so it is only useful on the real system. |

When these files are installed, mark them executable (the packaging phase does this).
