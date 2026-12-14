# data/polkit

| File | What it is |
| --- | --- |
| `50-tv-nook.rules` | One polkit rule: the `tv` user is allowed `org.freedesktop.login1.reboot` and `org.freedesktop.login1.power-off` and their `-multiple-sessions` and `-ignore-inhibit` variants (six actions), without a password. Every other action is left to polkit's defaults (the rule returns nothing for it). |

Why it exists: Settings > Power runs `systemctl reboot` and `systemctl poweroff` as the `tv` user.
systemd-logind asks polkit before it agrees, and with nobody to type a password the answer would be
"no". This rule is the only extra right the Launcher gets; there is no sudo rule for it.

* **Installed as** `/etc/polkit-1/rules.d/50-tv-nook.rules` (`tv-nook-install` writes it from the
  template `/usr/share/tv-nook/polkit.rules`, and package removal deletes it). Polkit
  reads `*.rules` files in that folder in name order; JavaScript rules are the format Ubuntu's polkit
  uses. Polkit picks up a new file by itself, no restart needed.
* **Why the variants are allowed too:** with another session open (for example an SSH login) logind
  asks for `...reboot-multiple-sessions` or `...power-off-multiple-sessions`, and with a program
  holding a shutdown lock for the `-ignore-inhibit` ones. Without them Power would fail exactly when
  the owner is logged in to look at the machine. They are still only reboot and power off:
  suspend, hibernate and everything else stay with polkit's defaults.
* The user name `tv` is written into the file; `tv-nook-install` swaps in the configured `TV_USER`
  (as for `data/sudoers/tv-nook`).
* `launcher/tests/test_install_files.py` reads the file and checks it names exactly those six actions,
  only the user `tv`, and only ever says yes. It cannot run polkit on plain Windows; try the real thing
  with the checklist in `docs/checklist-settings-wifi-power.md`.
