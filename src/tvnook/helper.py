"""The root Policy helper (ADR-0003).

Run by the `tv` user through sudo as the one privileged operation TV Nook has.
It takes NO arguments and no input: it reads only the fixed Tiles file, builds
the Policy from it and writes the one generated Policy file. Anything that could
be steered by the caller (arguments, environment, other paths) is ignored or refused.
"""

import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from tvnook import paths as fixed
from tvnook.atomicfile import write_atomic
from tvnook.policy import build_policy
from tvnook.presets import PRESETS
from tvnook.tiles import TilesError, parse_tiles

# A real Tiles file is a few KB. Refuse anything silly instead of reading it all as root.
MAX_TILES_FILE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Paths:
    """The three files the helper touches. The real ones are fixed in `tvnook.paths`."""

    tiles: Path
    base_policy: Path
    policy: Path


FIXED_PATHS = Paths(
    tiles=Path(fixed.TILES_FILE),
    base_policy=Path(fixed.BASE_POLICY_FILE),
    policy=Path(fixed.GENERATED_POLICY_FILE),
)


class PolicyError(Exception):
    """The Policy could not be rebuilt. The message says why; the old Policy is untouched."""


def rebuild_policy(paths=FIXED_PATHS):
    """Read the Tiles, build the Policy and write it atomically. Raises PolicyError."""
    try:
        _refuse_symlink(paths.tiles)
        _refuse_symlink(paths.policy)
        tiles = _read_tiles(paths.tiles)
        base = json.loads(paths.base_policy.read_text(encoding="utf-8"))
        policy = build_policy(tiles, base)
        write_atomic(paths.policy, json.dumps(policy, indent=2) + "\n", mode=0o644)
    except (TilesError, OSError, ValueError) as error:
        raise PolicyError(str(error)) from None


def main(argv=None, *, paths=FIXED_PATHS):
    """Entry point. Returns the exit code (0 = Policy written)."""
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print("tv-nook-policy-helper takes no arguments.", file=sys.stderr)
        return 2
    try:
        rebuild_policy(paths)
    except PolicyError as error:
        print(f"tv-nook-policy-helper: {error}", file=sys.stderr)
        return 1
    return 0


def _refuse_symlink(path):
    """Raise if `path` or the folder it lives in is a symlink.

    The Tiles folder belongs to the `tv` user, so without this a web exploit that
    ran as `tv` could point the file at something else and have root read it.
    """
    for candidate in (path, path.parent):
        if candidate.is_symlink():
            raise OSError(f"{candidate} is a symlink; refusing to use it.")


def _read_tiles(path):
    """The Tiles from the Tiles file, or the Presets if there is no file yet."""
    try:
        text = _read_regular_file(path)
    except FileNotFoundError:
        return [dict(tile) for tile in PRESETS]
    return parse_tiles(text, path)


def _read_regular_file(path):
    """Read a small regular file. Where the OS supports it, a symlink swapped in at the
    last moment is refused by the open() itself (O_NOFOLLOW), not just by the check before."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise OSError(f"{path} is not a regular file.")
        data = file.read(MAX_TILES_FILE_BYTES + 1)
    if len(data) > MAX_TILES_FILE_BYTES:
        raise OSError(f"{path} is larger than {MAX_TILES_FILE_BYTES} bytes.")
    return data.decode("utf-8")


if __name__ == "__main__":
    sys.exit(main())
