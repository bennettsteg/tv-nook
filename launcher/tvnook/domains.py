"""Turns a URL into its Allowlist entry: what the browser may visit for that Tile.

A public hostname becomes its Registrable domain (www.bbc.co.uk -> bbc.co.uk, but foo.github.io
stays itself). An IPv4 address or local name (single label, `.lan`, `.local`) becomes the exact
"host:port", with port 80 or 443 when the URL has none. Bare IPv6, `file:`, credentials, non-http(s)
schemes and bare public suffixes such as `co.uk` raise DomainError. The Public Suffix List comes
from `tldextract` (packaged for Debian, works offline) with downloads and the disk cache switched
off; pure logic, so it runs on Windows too.
"""

import ipaddress
import re
from functools import cache
from urllib.parse import urlsplit

import tldextract

DEFAULT_PORTS = {"http": 80, "https": 443}  # used when the URL names no port
LOCAL_SUFFIXES = (".lan", ".local")  # names that stay exact "host:port" entries
# One DNS label: letters, digits and hyphens, not starting or ending with a hyphen.
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


class DomainError(ValueError):
    """A URL or domain that cannot be allowed. The message is meant for the viewer."""


@cache
def _psl():
    # No download, no cache file; the private section makes foo.github.io its own site.
    return tldextract.TLDExtract(
        suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
    )


def allowlist_entry(url):
    """Return the Allowlist entry for a full URL such as "https://www.bbc.co.uk/x"."""
    url = url.strip()
    if not url:
        raise DomainError("The URL is empty.")
    if any(ch.isspace() for ch in url):
        raise DomainError("The URL must not contain spaces.")
    try:
        parts = urlsplit(url)
        port = parts.port  # raises ValueError for a bad port
    except ValueError:
        raise DomainError(f"'{url}' is not a valid URL.") from None

    scheme = parts.scheme.lower()
    if scheme == "file":  # local files are never allowed
        raise DomainError("file: URLs are not allowed. Use an http:// or https:// address.")
    if scheme not in DEFAULT_PORTS:
        raise DomainError("The URL must start with http:// or https://.")
    if "@" in parts.netloc:  # user:password@host
        raise DomainError("URLs with a user name or password are not allowed.")
    if parts.netloc.startswith("["):  # a bare IPv6 address
        raise DomainError(
            "IPv6 addresses are not supported. Use a hostname or an IPv4 address instead."
        )
    if not parts.hostname:
        raise DomainError("The URL has no host name.")

    return _entry_for_host(parts.hostname, port or DEFAULT_PORTS[scheme])


def allowlist_entry_for_extra(text):
    """Allowlist entry for an Extra allowed domain: "login.example.com" or a full URL."""
    text = text.strip()
    if "://" not in text:  # a bare domain: treat it as https
        text = "https://" + text
    return allowlist_entry(text)


def _entry_for_host(host, port):
    host = host.lower().rstrip(".")  # "Example.COM." -> "example.com"
    try:
        host = host.encode("idna").decode("ascii")  # "münchen.de" -> "xn--mnchen-3ya.de"
    except UnicodeError:
        raise DomainError(f"'{host}' is not a valid host name.") from None

    if _is_ipv4(host):  # IP addresses are exact host:port entries
        return f"{host}:{port}"
    if not all(LABEL.match(label) for label in host.split(".")) or len(host) > 253:
        raise DomainError(f"'{host}' is not a valid host name.")
    if "." not in host or host.endswith(LOCAL_SUFFIXES):  # "nas", "tv.lan": exact host:port
        return f"{host}:{port}"

    registrable = _registrable_domain(_psl()(host))
    if not registrable:
        raise DomainError(
            f"'{host}' is not a website address (no known top-level domain, "
            "or it is a public suffix on its own)."
        )
    return registrable


def _registrable_domain(extracted):
    # The new name is from tldextract 5.3; the old one gives the same answer on older 5.x.
    try:
        return extracted.top_domain_under_public_suffix
    except AttributeError:
        return extracted.registered_domain


def _is_ipv4(host):
    try:
        ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return True
