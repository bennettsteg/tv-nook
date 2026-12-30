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
from tvnook.tiles import ID_PATTERN

PAGE_TIMEOUT = 5
TOTAL_BUDGET = 10
MAX_PAGE_BYTES = 512 * 1024
MAX_ICON_BYTES = 1024 * 1024
MAX_TRIES = 5
MAX_PIXELS = 2048
APPLE_TOUCH_DEFAULT_SIZE = 180
USER_AGENT = "TV-Nook-Icon-Fetcher"
ICON_KINDS = ("png", "ico")


class FetchError(Exception):
    pass


class Fetched(NamedTuple):
    url: str
    content_type: str
    body: bytes
    truncated: bool = False


def host_key(url):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        return ""
    return f"{host}:{port}" if port not in (None, 80, 443) else host


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, host):
        self._host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        scheme = urllib.parse.urlsplit(newurl).scheme
        if scheme not in ("http", "https") or host_key(newurl) != self._host:
            raise FetchError(f"redirect to another host refused: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_fetch(url, *, host, timeout, max_bytes):
    if urllib.parse.urlsplit(url).scheme not in ("http", "https") or host_key(url) != host:
        raise FetchError(f"not on the Tile's own host: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(_SameHostRedirects(host))
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            content_type = response.headers.get("Content-Type", "")
            final_url = response.geturl()
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as error:
        raise FetchError(str(error)) from None
    return Fetched(final_url, content_type, body[:max_bytes], len(body) > max_bytes)


class _LinkParser(HTMLParser):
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
    parser = _LinkParser()
    try:
        parser.feed(html)
        parser.close()
    except AssertionError:  # html.parser on Python 3.10 asserts on some hostile markup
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
    found.sort(key=lambda item: -item[0])
    return [url for _size, url in found]


def image_kind(body):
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


class IconStore:
    def __init__(self, icons_dir, fetch=http_fetch, clock=time.monotonic):
        self.icons_dir = Path(icons_dir)
        self._fetch = fetch
        self._clock = clock

    def refresh(self, tile):
        try:
            found = self._find(tile)
            if found is None:
                self.remove(tile["id"])
                return None
            kind, body = found
            return self._store(tile["id"], kind, body)
        except OSError:
            return None

    def fill_missing(self, tiles):
        found = 0
        for tile in tiles:
            if self.path_for(tile) is None and self.refresh(tile) is not None:
                found += 1
        return found

    def path_for(self, tile):
        return next((stored for stored in self._paths(tile["id"]) if stored.is_file()), None)

    def remove(self, tile_id):
        for stored in self._paths(tile_id):
            try:
                stored.unlink(missing_ok=True)
            except OSError:
                pass

    def _paths(self, tile_id):
        if not ID_PATTERN.match(tile_id):
            return []
        return [self.icons_dir / f"{tile_id}.{kind}" for kind in ICON_KINDS]

    def _store(self, tile_id, kind, body):
        path = self.icons_dir / f"{tile_id}.{kind}"
        write_atomic(path, body)
        for other in self._paths(tile_id):
            if other != path:
                other.unlink(missing_ok=True)
        return path

    def _find(self, tile):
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
