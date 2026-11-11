"""Outbound URL checks (SPEC 6.6, 8.4).

``check_connection_url`` runs when a connection is saved and again before each request:
``https`` anywhere, ``http`` only when every address of the host is loopback or private
(local models), no credentials in the URL, and a malformed URL or port is a
``UrlPolicyError``, never a crash. Name resolution goes through ``resolver`` so tests
never touch the network.
"""

import ipaddress
import socket
from typing import Callable, Iterable
from urllib.parse import urlsplit

Resolver = Callable[[str], Iterable[str]]


class UrlPolicyError(ValueError):
    pass


def resolve_host(host: str) -> list[str]:
    """Every address ``host`` resolves to. Raises OSError when it does not resolve."""
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def _ip(address: str):
    return ipaddress.ip_address(address.split("%", 1)[0])


def is_local_address(address: str) -> bool:
    ip = _ip(address)
    return ip.is_loopback or (ip.is_private and not ip.is_unspecified)


def is_public_address(address: str) -> bool:
    ip = _ip(address)
    return ip.is_global and not ip.is_multicast


def _literal_ip(host: str):
    try:
        return _ip(host)
    except ValueError:
        return None


def _host_is_local(host: str, resolver: Resolver) -> bool:
    if host == "localhost" or host.endswith(".localhost"):
        return True
    if _literal_ip(host) is not None:
        return is_local_address(host)
    try:
        addresses = list(resolver(host))
    except OSError as error:
        raise UrlPolicyError(f"Could not resolve the host {host!r}.") from error
    return bool(addresses) and all(is_local_address(address) for address in addresses)


def _parse(url: str):
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError for a malformed or out-of-range port
    except ValueError as error:
        raise UrlPolicyError(f"The URL is malformed: {error}.") from error
    return parts


def check_connection_url(url: str, *, resolver: Resolver = resolve_host) -> str:
    """Return the stripped URL, or raise UrlPolicyError saying what is wrong."""
    url = (url or "").strip()
    if not url:
        raise UrlPolicyError("Enter a base URL.")
    parts = _parse(url)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise UrlPolicyError("The URL must start with https:// (or http:// for a local server).")
    host = (parts.hostname or "").lower()
    if not host or any(char.isspace() for char in parts.netloc):
        raise UrlPolicyError("The URL has no valid host.")
    if parts.username is not None or parts.password is not None:
        raise UrlPolicyError("The URL must not contain credentials; use the API key field.")
    if scheme == "http" and not _host_is_local(host, resolver):
        raise UrlPolicyError("Use https for this host; http is allowed only for local addresses.")
    return url
