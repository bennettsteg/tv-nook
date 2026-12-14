# launcher

All of TV Nook's own code: the Python package, its tests and the entry-point scripts that get installed.

| Folder | What it holds |
| --- | --- |
| `tvnook/` | The Python package: Domains, the Tiles store, the Presets, the config reader, the subprocess boundary, the Browser, Sway, the remote setup, Home, Close, the Tile icons and the Launcher. See its README. |
| `tests/` | pytest tests for the package and the shipped data files. See its README. |
| `scripts/` | Executable entry points the package installs: the root Policy helper and the respawn loop. See its README. |

The `.deb` is built from this folder and the others by `packaging/` (`packaging/README.md` says where
each file is installed). The Python package goes into the root-owned `/usr/lib/python3/dist-packages/tvnook`.
