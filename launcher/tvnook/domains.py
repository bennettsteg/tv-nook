import ipaddress
import re
from functools import cache
from urllib.parse import urlsplit

import tldextract

DEFAULT_PORTS = {"http": 80, "https": 443}
LOCAL_SUFFIXES = (".lan", ".local")
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


class DomainError(ValueError):
    pass


@cache
def _psl():
    # No download, no cache file; the private section makes foo.github.io its own site.
    return tldextract.TLDExtract(
        suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
    )


def allowlist_entry(url):
    url = url.strip()
    if not url:
        raise DomainError("The URL is empty.")
    if any(ch.isspace() for ch in url):
        raise DomainError("The URL must not contain spaces.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise DomainError(f"'{url}' is not a valid URL.") from None

    scheme = parts.scheme.lower()
    if scheme == "file":
        raise DomainError("file: URLs are not allowed. Use an http:// or https:// address.")
    if scheme not in DEFAULT_PORTS:
        raise DomainError("The URL must start with http:// or https://.")
    if "@" in parts.netloc:
        raise DomainError("URLs with a user name or password are not allowed.")
    if parts.netloc.startswith("["):
        raise DomainError(
            "IPv6 addresses are not supported. Use a hostname or an IPv4 address instead."
        )
    if not parts.hostname:
        raise DomainError("The URL has no host name.")

    return _entry_for_host(parts.hostname, port or DEFAULT_PORTS[scheme])


def allowlist_entry_for_extra(text):
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    return allowlist_entry(text)


def _entry_for_host(host, port):
    host = host.lower().rstrip(".")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise DomainError(f"'{host}' is not a valid host name.") from None

    if _is_ipv4(host):
        return f"{host}:{port}"
    if not all(LABEL.match(label) for label in host.split(".")) or len(host) > 253:
        raise DomainError(f"'{host}' is not a valid host name.")
    if "." not in host or host.endswith(LOCAL_SUFFIXES):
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
