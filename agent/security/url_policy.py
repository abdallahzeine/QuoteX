"""Outbound URL checks (SPEC 6.6, 8.4).

``check_connection_url`` runs when a connection is saved and again before each request:
``https`` anywhere, ``http`` only when every address of the host is loopback or private
(local models), no credentials in the URL, and a malformed URL or port is a
``UrlPolicyError``, never a crash. Name resolution goes through ``resolver`` so tests
never touch the network. An IPv6 address that embeds an IPv4 one (IPv4-mapped,
IPv4-compatible or NAT64 ``64:ff9b::/96``) is judged by the IPv4 address inside it.
"""

import ipaddress
import socket
from typing import Callable, Iterable
from urllib.parse import urlsplit
from agent.security.configuration import credential_url

Resolver = Callable[[str], Iterable[str]]


class UrlPolicyError(ValueError):
    pass


def resolve_host(host: str) -> list[str]:
    """Every address ``host`` resolves to. Raises OSError when it does not resolve."""
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_IPV4_COMPATIBLE = ipaddress.ip_network("::/96")


def _embedded_ipv4(ip):
    """The IPv4 address inside an IPv4-mapped, IPv4-compatible or NAT64 address, else None.
    ``::`` and ``::1`` are IPv6's own unspecified and loopback addresses, not embeddings."""
    if ip.version != 6:
        return None
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip in _NAT64 or (ip in _IPV4_COMPATIBLE and int(ip) > 1):
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def _ip(address: str):
    """The address to judge: an embedded IPv4 address replaces the IPv6 one that holds it."""
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    return _embedded_ipv4(ip) or ip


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
    if credential_url(url):
        raise UrlPolicyError("Credentials must use the encrypted API key field, not the URL.")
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
