"""The Tiles store: reads and writes the user's Tiles file (`{"tiles": [...]}`).

A Tile is a dict with "id", "name", "url" and "allow" (Extra allowed domains). The id is the name
slugified (`netflix`, `netflix-2`) and never changes, so a rename keeps the Profile. add, edit and
remove save the file and then run the Policy step, restoring the previous file byte for byte if it
fails. The store never overwrites a file it can't understand (TilesError), and first_run() copies
the Presets only if no file exists.
"""

import copy
import json
import re
import shutil
import unicodedata
from pathlib import Path

from tvnook.atomicfile import write_atomic
from tvnook.domains import DomainError, allowlist_entry, allowlist_entry_for_extra
from tvnook.presets import PRESETS

MAX_NAME_LENGTH = 60
MAX_ID_LENGTH = 40
# A Tile id read back from disk: plain safe characters, because it becomes a Profile folder name.
ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class TilesError(ValueError):
    """Something is wrong with a Tile or with the Tiles file. The message is for the viewer."""


class TilesStore:
    """The user's Tiles.

    `apply_policy` (optional) rebuilds the browser Policy; with it, add, edit and remove are
    transactions that put the previous file back if it fails. `browser_data_dir` (optional) is
    only needed to delete a Profile. `icons` (optional) is an IconStore that add() and edit()
    ask for the Tile's icon (slow: call from a worker thread) and remove() asks to delete it.
    """

    def __init__(self, path, apply_policy=None, browser_data_dir=None, icons=None):
        self.path = Path(path)
        self._apply_policy = apply_policy
        self._icons = icons
        self._browser_data_dir = None if browser_data_dir is None else Path(browser_data_dir)

    # --- reading -----------------------------------------------------------

    def load(self):
        """Return the Tiles. With no Tiles file yet, that is the Presets."""
        if not self.path.exists():
            return copy.deepcopy(PRESETS)
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            text = None  # parse_tiles turns this into a clear error
        return parse_tiles(text, self.path)

    def allowlist(self):
        """The Allowlist: every domain the browser may visit, built from all Tiles."""
        return allowlist_for(self.load())

    # --- writing -----------------------------------------------------------

    def first_run(self):
        """Copy the Presets into the user's Tiles file, only if there is none."""
        if not self.path.exists():
            self._save(copy.deepcopy(PRESETS))

    def add(self, name, url, allow=()):
        """Validate and add a Tile; returns it (with its new, permanent id)."""
        tiles = self.load()
        tile = {
            "id": _unique_id(name, {t["id"] for t in tiles}),  # permanent: it names the Profile
            "name": _clean_name(name),
            "url": _clean_url(url),
            "allow": _clean_allow(allow),
        }
        self._commit([*tiles, tile])  # save, then apply the Policy
        if self._icons is not None:  # only after the Tile is safely saved
            self._icons.refresh(tile)
        return tile

    def edit(self, tile_id, name=None, url=None, allow=None):
        """Change a Tile's name, URL or Extra allowed domains. Its id never changes."""
        tiles = self.load()
        tile = _find(tiles, tile_id)
        old_url = tile["url"]
        changes = {}
        if name is not None:
            changes["name"] = _clean_name(name)
        if url is not None:
            changes["url"] = _clean_url(url)
        if allow is not None:
            changes["allow"] = _clean_allow(allow)
        tile.update(changes)  # only reached when every change validated
        self._commit(tiles)
        # A new address means a new site, so fetch its icon; a rename keeps the icon it has.
        if self._icons is not None and (
            tile["url"] != old_url or self._icons.path_for(tile) is None
        ):
            self._icons.refresh(tile)
        return tile

    def remove(self, tile_id, delete_profile=False):
        """Remove a Tile. Its Profile (logins) is kept unless `delete_profile` is True."""
        tiles = self.load()
        tiles.remove(_find(tiles, tile_id))
        if delete_profile and self._browser_data_dir is None:  # fail before changing anything
            raise TilesError("Cannot delete the Profile: the browser data directory is unknown.")
        self._commit(tiles)
        if self._icons is not None:
            self._icons.remove(tile_id)
        if delete_profile:  # only after the Tile is really gone
            self._delete_profile(tile_id)

    def _commit(self, tiles):
        """Save `tiles`, apply the Policy, and undo the save if the Policy step fails."""
        previous = self.path.read_bytes() if self.path.exists() else None  # for the undo
        self._save(tiles)
        if self._apply_policy is None:
            return
        try:
            self._apply_policy()
        except Exception as error:
            self._restore(previous)
            raise TilesError(
                f"The browser Policy could not be applied, so the change was not saved ({error})."
            ) from error

    def _restore(self, previous):
        """Put the Tiles file back as it was (or remove it if there was none)."""
        if previous is None:
            self.path.unlink(missing_ok=True)
        else:
            write_atomic(self.path, previous)

    def _delete_profile(self, tile_id):
        # tile_id is a plain [a-z0-9-] id, so this only names a folder inside the data directory.
        profile = self._browser_data_dir / tile_id
        if profile.is_symlink():
            profile.unlink()  # remove the link itself, never what it points to
        elif profile.is_dir():
            shutil.rmtree(profile)

    def _save(self, tiles):
        """Write the Tiles file atomically (a crash leaves the old file)."""
        text = json.dumps({"tiles": tiles}, indent=2, ensure_ascii=False) + "\n"
        write_atomic(self.path, text)


# --- reading helpers (also used by the root Policy helper) -------------------


def parse_tiles(text, source="the Tiles file"):
    """Turn the text of a Tiles file into a list of Tiles, or raise TilesError."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        data = None
    if not _check_file_shape(data):
        raise TilesError(f"The Tiles file {source} cannot be read. It was left untouched.")
    return data["tiles"]


def allowlist_for(tiles):
    """The Allowlist for a list of Tiles: each URL plus its Extra allowed domains.

    Every URL is validated again, so a hand-edited file can't sneak past. Raises TilesError.
    """
    entries = []
    for tile in tiles:
        try:
            entries.append(allowlist_entry(tile["url"]))
            entries.extend(allowlist_entry_for_extra(d) for d in tile["allow"])
        except DomainError as error:
            raise TilesError(f"Tile '{tile['name']}': {error}") from None
    return list(dict.fromkeys(entries))  # drop duplicates, keep order


# --- helpers ---------------------------------------------------------------


def _find(tiles, tile_id):
    for tile in tiles:
        if tile["id"] == tile_id:
            return tile
    raise TilesError(f"There is no Tile with id '{tile_id}'.")


def _check_file_shape(data):
    """True if `data` looks like {"tiles": [valid Tiles]} (plain checks, so they run under -O)."""
    if not isinstance(data, dict) or not isinstance(data.get("tiles"), list):
        return False
    seen = set()
    for tile in data["tiles"]:
        if not isinstance(tile, dict):
            return False
        tile_id = tile.get("id")
        if not isinstance(tile_id, str) or not ID_PATTERN.match(tile_id) or tile_id in seen:
            return False
        seen.add(tile_id)
        if not isinstance(tile.get("name"), str) or not isinstance(tile.get("url"), str):
            return False
        allow = tile.get("allow")
        if not isinstance(allow, list) or not all(isinstance(d, str) for d in allow):
            return False
    return True


def _clean_name(name):
    name = name.strip()
    if not name:
        raise TilesError("The name is empty.")
    if len(name) > MAX_NAME_LENGTH:
        raise TilesError(f"The name is longer than {MAX_NAME_LENGTH} characters.")
    if any(unicodedata.category(ch).startswith("C") for ch in name):  # control characters
        raise TilesError("The name contains control characters.")
    return name


def _clean_url(url):
    url = url.strip()
    try:
        allowlist_entry(url)  # only to validate it; the Tile keeps the URL as typed
    except DomainError as error:
        raise TilesError(f"URL: {error}") from None
    return url


def _clean_allow(allow):
    cleaned = []
    for domain in allow:
        domain = domain.strip()
        if not domain:
            continue
        try:
            allowlist_entry_for_extra(domain)
        except DomainError as error:
            raise TilesError(f"Extra allowed domains: {error}") from None
        cleaned.append(domain)
    return cleaned


def _slug(name):
    """Lowercase letters, digits and single hyphens: "Prime Video!" -> "prime-video"."""
    ascii_name = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    )  # drop accents
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:MAX_ID_LENGTH].strip("-") or "tile"


def _unique_id(name, taken):
    base = _slug(name)
    candidate, number = base, 1
    while candidate in taken:  # "movies", "movies-2", "movies-3"...
        number += 1
        candidate = f"{base}-{number}"
    return candidate
