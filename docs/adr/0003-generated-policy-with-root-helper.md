# Policy generated from Tiles by a no-argument root helper

Brave blocks every URL by default (`URLBlocklist: ["*"]`) and the Allowlist is generated from the Tiles' Registrable domains plus their Extra allowed domains, instead of being a hand-maintained domain list. The Policy file lives in root-owned `/etc/brave/policies/managed/`, so a small root helper rebuilds it. The helper takes no arguments, reads only the fixed `tiles.json` path, re-validates every URL itself, refuses symlinks and writes atomically; a sudoers rule lets the `tv` user run exactly that one command. The static part of the Policy ships separately and is replaced on every upgrade, so upgrades never lose the generated Allowlist.

A Tile is only saved if applying its Policy succeeded; otherwise the previous `tiles.json` is restored.
