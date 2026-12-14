"""Tile icons: find the icon on the Tile's own website and store one per Tile id.

The rules, in plain words (the folder README repeats them):

* Only the Tile's own page is fetched, and only images from the same host (and port).
* Every request has a timeout and a size cap, and the whole search has a time budget.
* The largest `apple-touch-icon` or `rel=icon` image wins. If none works, the site's
  `/favicon.ico` is tried. If that fails too, nothing is stored and the Launcher draws a
  coloured square with the Tile's first letter, so every Tile always looks right.
* One icon is stored per Tile id. Presets that still point at their own site use the
  icon shipped with TV Nook instead (no fetch at all).

Nothing here ever raises because of a website: a bad icon must never stop a Tile being saved.
"""

import http.client
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

from tvnook.atomicfile import write_atomic
from tvnook.presets import PRESETS
from tvnook.tiles import ID_PATTERN

PAGE_TIMEOUT = 5  # seconds one request may take
TOTAL_BUDGET = 10  # seconds the whole search for one Tile's icon may take
MAX_PAGE_BYTES = 512 * 1024  # a page is cut off here; the icon links are in its first bytes
MAX_ICON_BYTES = 1024 * 1024  # an image bigger than this is refused
MAX_TRIES = 5  # how many declared icons are downloaded before giving up on the page
MAX_PIXELS = 2048  # a PNG larger than this (in either direction) is refused
APPLE_TOUCH_DEFAULT_SIZE = 180  # what iOS assumes when apple-touch-icon has no `sizes`
USER_AGENT = "TV-Nook-Icon-Fetcher"


class FetchError(Exception):
    """A page or image could not be fetched (network error, timeout, wrong host, ...)."""


class Fetched(NamedTuple):
    url: str  # the final URL, after any redirects
    content_type: str
    body: bytes
    truncated: bool = False  # True if the body was cut off at the size cap


# --- the real network fetch ----------------------------------------------------------


def host_key(url):
    """What "the same host" means: the lowercase hostname, plus the port unless it is the
    scheme's usual one. So http -> https on the same site matches, another port does not."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        return ""
    return f"{host}:{port}" if port not in (None, 80, 443) else host


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only if it stays on the same host (and only to http or https)."""

    def __init__(self, host):
        self._host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        scheme = urllib.parse.urlsplit(newurl).scheme
        if scheme not in ("http", "https") or host_key(newurl) != self._host:
            raise FetchError(f"redirect to another host refused: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_fetch(url, *, host, timeout, max_bytes):
    """GET `url` (http or https) and return a Fetched.

    Refuses a `url` or a redirect that is not on `host` (see host_key), waits at most
    `timeout` seconds per network operation, and reads at most `max_bytes` (`truncated`
    says whether there was more). Raises FetchError for every failure, with a short reason.
    """
    if urllib.parse.urlsplit(url).scheme not in ("http", "https") or host_key(url) != host:
        raise FetchError(f"not on the Tile's own host: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(_SameHostRedirects(host))
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            content_type = response.headers.get("Content-Type", "")
            final_url = response.geturl()
    except FetchError:
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as error:
        # covers timeouts, HTTP error statuses and a server that sends garbage
        raise FetchError(str(error)) from None
    return Fetched(final_url, content_type, body[:max_bytes], len(body) > max_bytes)


# --- reading a page --------------------------------------------------------------------


class _LinkParser(HTMLParser):
    """Collects the <link> tags of a page."""

    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "link":
            self.links.append(dict(attrs))


def _declared_size(link, is_apple):
    numbers = [int(n) for n in re.findall(r"(\d+)x\d+", (link.get("sizes") or "").lower())]
    if numbers:
        return max(numbers)
    return APPLE_TOUCH_DEFAULT_SIZE if is_apple else 0


def find_icon_urls(html, page_url):
    """The icon URLs a page declares, best first: largest declared size, then page order.

    `sizes` is read as "WxH"; a missing size counts as 0, except `apple-touch-icon`, which
    counts as 180 like iOS does. SVG icons are left out (the Launcher cannot be sure to draw them).
    """
    parser = _LinkParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - HTMLParser on hostile markup: keep what was found so far
        pass
    found = []
    for link in parser.links:
        rels = set((link.get("rel") or "").lower().split())
        href = (link.get("href") or "").strip()
        is_apple = bool(rels & {"apple-touch-icon", "apple-touch-icon-precomposed"})
        if not href or not (is_apple or "icon" in rels):
            continue
        url = urllib.parse.urljoin(page_url, href)
        if "svg" in (link.get("type") or "").lower() or urllib.parse.urlsplit(url).path.endswith(
            ".svg"
        ):
            continue
        found.append((_declared_size(link, is_apple), url))
    found.sort(key=lambda item: -item[0])  # stable: equal sizes keep page order
    return [url for _size, url in found]


# --- checking an image -----------------------------------------------------------------


def image_kind(body):
    """ "png" or "ico" if `body` really is such an image of a sane size, else None.

    Only these two are accepted, and they are checked by their bytes, not by what the site
    claims. The image is later decoded by GTK, so refusing anything else (and absurd
    dimensions) keeps the decoder away from files we cannot vouch for.
    """
    if body[:8] == b"\x89PNG\r\n\x1a\n" and body[12:16] == b"IHDR" and len(body) >= 24:
        width, height = struct.unpack(">II", body[16:24])
        if 0 < width <= MAX_PIXELS and 0 < height <= MAX_PIXELS:
            return "png"
        return None
    if body[:4] == b"\x00\x00\x01\x00" and len(body) >= 22:
        count = struct.unpack("<H", body[4:6])[0]
        if 0 < count <= 32 and len(body) >= 6 + 16 * count:
            return "ico"
    return None


# --- the store -----------------------------------------------------------------------


class IconStore:
    """One icon file per Tile id, in `icons_dir`. `bundled_dir` holds the Presets' icons.

    `fetch` is http_fetch in production; tests pass a fake with the same signature.
    """

    def __init__(self, icons_dir, bundled_dir=None, fetch=http_fetch, clock=time.monotonic):
        self.icons_dir = Path(icons_dir)
        self.bundled_dir = None if bundled_dir is None else Path(bundled_dir)
        self._fetch = fetch
        self._clock = clock

    def refresh(self, tile):
        """Look for the Tile's icon on its website and store it. Returns the stored path.

        Returns None (and leaves no icon for this Tile id, so the Launcher draws the letter
        square) if nothing usable was found. Never raises because of the website or a
        full disk: a Tile is saved either way.
        """
        try:
            found = self._find(tile)
            if found is None:
                self.remove(tile["id"])
                return None
            kind, body = found
            return self._store(tile["id"], kind, body)
        except OSError:
            return None

    def path_for(self, tile):
        """The icon file the Launcher shows for `tile`, or None for the letter square."""
        tile_id = tile["id"]
        if not ID_PATTERN.match(tile_id):
            return None
        for kind in ("png", "ico"):
            stored = self.icons_dir / f"{tile_id}.{kind}"
            if stored.is_file():
                return stored
        if self.bundled_dir is not None and self._is_untouched_preset(tile):
            bundled = self.bundled_dir / f"{tile_id}.png"
            if bundled.is_file():
                return bundled
        return None

    def remove(self, tile_id):
        """Delete the stored icon of a Tile id (a removed Tile, or one with no icon any more)."""
        if not ID_PATTERN.match(tile_id):
            return
        for kind in ("png", "ico"):
            try:
                (self.icons_dir / f"{tile_id}.{kind}").unlink(missing_ok=True)
            except OSError:
                pass

    # --- internals

    @staticmethod
    def _is_untouched_preset(tile):
        return any(p["id"] == tile["id"] and p["url"] == tile["url"] for p in PRESETS)

    def _store(self, tile_id, kind, body):
        path = self.icons_dir / f"{tile_id}.{kind}"
        write_atomic(path, body)
        other = "ico" if kind == "png" else "png"
        (self.icons_dir / f"{tile_id}.{other}").unlink(missing_ok=True)  # one icon per id
        return path

    def _find(self, tile):
        """The (kind, bytes) of the best icon on the Tile's own site, or None."""
        host = host_key(tile["url"])
        deadline = self._clock() + TOTAL_BUDGET

        def get(url, max_bytes):
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise FetchError("out of time")
            return self._fetch(
                url, host=host, timeout=min(PAGE_TIMEOUT, remaining), max_bytes=max_bytes
            )

        candidates, base = [], tile["url"]
        try:
            page = get(tile["url"], MAX_PAGE_BYTES)
        except FetchError:
            page = None
        if page is not None and host_key(page.url) == host:
            base = page.url
            if not page.content_type or "html" in page.content_type.lower():
                html = page.body.decode("utf-8", "replace")
                candidates = [u for u in find_icon_urls(html, base) if host_key(u) == host]
        parts = urllib.parse.urlsplit(base)
        favicon = f"{parts.scheme}://{parts.netloc}/favicon.ico"
        candidates = candidates[:MAX_TRIES]
        if favicon not in candidates:
            candidates.append(favicon)

        for url in candidates:
            try:
                image = get(url, MAX_ICON_BYTES)
            except FetchError:
                continue
            kind = None if image.truncated else image_kind(image.body)
            if kind:
                return kind, image.body
        return None
