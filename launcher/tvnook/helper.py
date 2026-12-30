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

MAX_TILES_FILE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Paths:
    tiles: Path
    base_policy: Path
    policy: Path


FIXED_PATHS = Paths(
    tiles=Path(fixed.TILES_FILE),
    base_policy=Path(fixed.BASE_POLICY_FILE),
    policy=Path(fixed.GENERATED_POLICY_FILE),
)


class PolicyError(Exception):
    pass


def rebuild_policy(paths=FIXED_PATHS):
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
    for candidate in (path, path.parent):
        if candidate.is_symlink():
            raise OSError(f"{candidate} is a symlink; refusing to use it.")


def _read_tiles(path):
    try:
        text = _read_regular_file(path)
    except FileNotFoundError:
        return [dict(tile) for tile in PRESETS]
    return parse_tiles(text, path)


def _read_regular_file(path):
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
