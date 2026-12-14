"""Domains: turn a URL into what the browser may visit (its Allowlist entry).

Three kinds of host, three outcomes:

* public hostname   -> its Registrable domain, e.g. www.bbc.co.uk -> bbc.co.uk
* IPv4 address, single-label name, .lan/.local name -> the exact "host:port"
* anything else (bare IPv6, file:, credentials, empty host...) -> DomainError

Pure logic: no files, no network, no Linux-only calls (so it runs on Windows).
"""

import ipaddress
import re
from functools import cache
from urllib.parse import urlsplit

import tldextract

DEFAULT_PORTS = {"http": 80, "https": 443}
LOCAL_SUFFIXES = (".lan", ".local")
# One DNS label: letters, digits and hyphens, not starting or ending with a hyphen.
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


class DomainError(ValueError):
    """A URL or domain that cannot be allowed. The message is meant for the viewer."""


@cache
def _psl():
    # suffix_list_urls=()  -> never download the Public Suffix List; use the copy
    #                         that ships inside tldextract.
    # cache_dir=None       -> never write a cache file.
    # include_psl_private_domains -> also use the PSL private section, so that
    #                         foo.github.io is a site of its own.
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
    """Allowlist entry for an Extra allowed domain: "login.example.com" or a full URL."""
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    return allowlist_entry(text)


def _entry_for_host(host, port):
    host = host.lower().rstrip(".")
    try:
        host = host.encode("idna").decode("ascii")  # "münchen.de" -> "xn--mnchen-3ya.de"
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
    # top_domain_under_public_suffix is new in tldextract 5.3; registered_domain is the same
    # answer under its old name, so an older 5.x (what Ubuntu may ship) keeps working.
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
