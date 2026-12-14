# share/sudoers

| File | What it is |
| --- | --- |
| `tv-nook` | One sudoers rule: the `tv` user may run `/usr/lib/tv-nook/tv-nook-policy-helper` as root, without a password, and with **no arguments** (the trailing `""`). Nothing else is allowed. |

The user name `tv` is written into the file. If the configuration file (a separate ticket) lets the
owner choose another user, the packaging phase has to generate this file from that setting.
Check a changed rule with `visudo -c -f share/sudoers/tv-nook` on Linux.
