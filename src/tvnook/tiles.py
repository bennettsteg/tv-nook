"""The Tiles store: reads and writes the user's Tiles file.

A Tile is a dict: {"id", "name", "url", "allow"}. "allow" holds the Extra allowed
domains. The file looks like {"tiles": [Tile, Tile, ...]}.

The store never overwrites a Tiles file it did not write itself in this call:
first_run() copies the Presets only when there is no file, and a file that
cannot be understood raises TilesError instead of being replaced.
"""

import copy
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from tvnook.domains import DomainError, allowlist_entry, allowlist_entry_for_extra
from tvnook.presets import PRESETS

MAX_NAME_LENGTH = 60
MAX_ID_LENGTH = 40
# What a Tile id may look like when we read it back from disk. The id becomes a
# browser Profile directory name later, so keep it to plain safe characters.
ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class TilesError(ValueError):
    """Something is wrong with a Tile or with the Tiles file. The message is for the viewer."""


class TilesStore:
    def __init__(self, path):
        self.path = Path(path)

    # --- reading -----------------------------------------------------------

    def load(self):
        """Return the Tiles. With no Tiles file yet, that is the Presets."""
        if not self.path.exists():
            return copy.deepcopy(PRESETS)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if not _check_file_shape(data):
            raise TilesError(f"The Tiles file {self.path} cannot be read. It was left untouched.")
        return data["tiles"]

    def allowlist(self):
        """The Allowlist: every domain the browser may visit, built from all Tiles."""
        entries = []
        for tile in self.load():
            try:
                entries.append(allowlist_entry(tile["url"]))
                entries.extend(allowlist_entry_for_extra(d) for d in tile["allow"])
            except DomainError as error:
                raise TilesError(f"Tile '{tile['name']}': {error}") from None
        return list(dict.fromkeys(entries))  # drop duplicates, keep order

    # --- writing -----------------------------------------------------------

    def first_run(self):
        """Copy the Presets into the user's Tiles file, only if there is none."""
        if not self.path.exists():
            self._save(copy.deepcopy(PRESETS))

    def add(self, name, url, allow=()):
        """Validate and add a Tile; returns it (with its new, permanent id)."""
        tiles = self.load()
        tile = {
            "id": _unique_id(name, {t["id"] for t in tiles}),
            "name": _clean_name(name),
            "url": _clean_url(url),
            "allow": _clean_allow(allow),
        }
        self._save([*tiles, tile])
        return tile

    def edit(self, tile_id, name=None, url=None, allow=None):
        """Change a Tile's name, URL or Extra allowed domains. Its id never changes."""
        tiles = self.load()
        tile = _find(tiles, tile_id)
        changes = {}
        if name is not None:
            changes["name"] = _clean_name(name)
        if url is not None:
            changes["url"] = _clean_url(url)
        if allow is not None:
            changes["allow"] = _clean_allow(allow)
        tile.update(changes)  # only reached when every change validated
        self._save(tiles)
        return tile

    def remove(self, tile_id):
        tiles = self.load()
        tiles.remove(_find(tiles, tile_id))
        self._save(tiles)

    def _save(self, tiles):
        """Write the Tiles file atomically: a crash leaves the old file, never half a file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".tiles-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as temp:
                json.dump({"tiles": tiles}, temp, indent=2, ensure_ascii=False)
                temp.write("\n")
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_name, self.path)
        except BaseException:
            os.unlink(temp_name)
            raise


# --- helpers ---------------------------------------------------------------


def _find(tiles, tile_id):
    for tile in tiles:
        if tile["id"] == tile_id:
            return tile
    raise TilesError(f"There is no Tile with id '{tile_id}'.")


def _check_file_shape(data):
    """True if `data` (parsed from the Tiles file) looks like {"tiles": [valid Tiles]}.

    Plain checks, not `assert`, so they still run under `python -O`.
    """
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
    if any(unicodedata.category(ch).startswith("C") for ch in name):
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
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:MAX_ID_LENGTH].strip("-") or "tile"


def _unique_id(name, taken):
    base = _slug(name)
    candidate, number = base, 1
    while candidate in taken:
        number += 1
        candidate = f"{base}-{number}"
    return candidate
