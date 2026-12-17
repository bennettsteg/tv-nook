"""The root Policy helper (ADR-0003): one of the two privileged operations TV Nook has.

Run by `tv` through sudo (the other root helper is the update helper, ADR-0004), it takes no
arguments, reads only the fixed Tiles file and writes the one generated Policy file. It refuses
symlinks and non-regular or oversized files, re-validates every URL itself and writes atomically,
so a failure leaves the previous Policy untouched. Because it runs as root, the package lives in a
root-owned folder and the script starts Python with `-I`.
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
        _refuse_symlink(paths.tiles)  # tv owns that folder, so a link could point anywhere
        _refuse_symlink(paths.policy)
        tiles = _read_tiles(paths.tiles)
        base = json.loads(paths.base_policy.read_text(encoding="utf-8"))  # the shipped part
        policy = build_policy(tiles, base)  # base + Allowlist from the Tiles
        write_atomic(paths.policy, json.dumps(policy, indent=2) + "\n", mode=0o644)
    except (TilesError, OSError, ValueError) as error:
        raise PolicyError(str(error)) from None


def main(argv=None, *, paths=FIXED_PATHS):
    """Entry point. Returns the exit code (0 = Policy written)."""
    argv = sys.argv[1:] if argv is None else argv
    if argv:  # nothing the caller passes may steer the helper
        print("tv-nook-policy-helper takes no arguments.", file=sys.stderr)
        return 2
    try:
        rebuild_policy(paths)
    except PolicyError as error:
        print(f"tv-nook-policy-helper: {error}", file=sys.stderr)
        return 1
    return 0


def _refuse_symlink(path):
    """Raise if `path` or its folder is a symlink (an exploit as `tv` could redirect root)."""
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
    """Read a small regular file, refusing a symlink swapped in at the last moment."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)  # O_NOFOLLOW: open() itself refuses links
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise OSError(f"{path} is not a regular file.")
        data = file.read(MAX_TILES_FILE_BYTES + 1)  # one byte over the cap shows it is too big
    if len(data) > MAX_TILES_FILE_BYTES:
        raise OSError(f"{path} is larger than {MAX_TILES_FILE_BYTES} bytes.")
    return data.decode("utf-8")


if __name__ == "__main__":
    sys.exit(main())
