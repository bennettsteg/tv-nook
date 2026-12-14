# data/sudoers

| File | What it is |
| --- | --- |
| `tv-nook` | One sudoers rule: the `tv` user may run `/usr/lib/tv-nook/tv-nook-policy-helper` as root, without a password, and with **no arguments** (the trailing `""`). Nothing else is allowed. |

The user name `tv` is written into the file. The package ships it as the template
`/usr/share/tv-nook/sudoers`; `tv-nook-install` replaces `tv` with `TV_USER` from the configuration
file, checks the result with `visudo -c` (a broken sudoers file would lock sudo for everyone) and
only then installs it as `/etc/sudoers.d/tv-nook`, mode 0440.
Check a changed rule with `visudo -c -f data/sudoers/tv-nook` on Linux.
