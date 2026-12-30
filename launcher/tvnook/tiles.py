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
ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class TilesError(ValueError):
    pass


class TilesStore:
    def __init__(self, path, apply_policy=None, browser_data_dir=None, icons=None):
        self.path = Path(path)
        self._apply_policy = apply_policy
        self._icons = icons
        self._browser_data_dir = None if browser_data_dir is None else Path(browser_data_dir)

    def load(self):
        if not self.path.exists():
            return copy.deepcopy(PRESETS)
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            text = None
        return parse_tiles(text, self.path)

    def allowlist(self):
        return allowlist_for(self.load())

    def first_run(self):
        if not self.path.exists():
            self._save(copy.deepcopy(PRESETS))

    def add(self, name, url, allow=()):
        tiles = self.load()
        tile = {
            "id": _unique_id(name, {t["id"] for t in tiles}),
            "name": _clean_name(name),
            "url": _clean_url(url),
            "allow": _clean_allow(allow),
        }
        self._commit([*tiles, tile])
        if self._icons is not None:
            self._icons.refresh(tile)
        return tile

    def edit(self, tile_id, name=None, url=None, allow=None):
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
        tile.update(changes)
        self._commit(tiles)
        if self._icons is not None and (
            tile["url"] != old_url or self._icons.path_for(tile) is None
        ):
            self._icons.refresh(tile)
        return tile

    def remove(self, tile_id, delete_profile=False):
        tiles = self.load()
        tiles.remove(_find(tiles, tile_id))
        if delete_profile and self._browser_data_dir is None:
            raise TilesError("Cannot delete the Profile: the browser data directory is unknown.")
        self._commit(tiles)
        if self._icons is not None:
            self._icons.remove(tile_id)
        if delete_profile:
            self._delete_profile(tile_id)

    def _commit(self, tiles):
        previous = self.path.read_bytes() if self.path.exists() else None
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
        if previous is None:
            self.path.unlink(missing_ok=True)
        else:
            write_atomic(self.path, previous)

    def _delete_profile(self, tile_id):
        profile = self._browser_data_dir / tile_id
        if profile.is_symlink():
            profile.unlink()
        elif profile.is_dir():
            shutil.rmtree(profile)

    def _save(self, tiles):
        text = json.dumps({"tiles": tiles}, indent=2, ensure_ascii=False) + "\n"
        write_atomic(self.path, text)


def parse_tiles(text, source="the Tiles file"):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        data = None
    if not _check_file_shape(data):
        raise TilesError(f"The Tiles file {source} cannot be read. It was left untouched.")
    return data["tiles"]


def allowlist_for(tiles):
    entries = []
    for tile in tiles:
        try:
            entries.append(allowlist_entry(tile["url"]))
            entries.extend(allowlist_entry_for_extra(d) for d in tile["allow"])
        except DomainError as error:
            raise TilesError(f"Tile '{tile['name']}': {error}") from None
    return list(dict.fromkeys(entries))


def _find(tiles, tile_id):
    for tile in tiles:
        if tile["id"] == tile_id:
            return tile
    raise TilesError(f"There is no Tile with id '{tile_id}'.")


def _check_file_shape(data):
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
        allowlist_entry(url)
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
