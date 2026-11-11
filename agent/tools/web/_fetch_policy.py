"""Fetch URL validation and operation budgets, independent of the HTTP transport."""
import ipaddress
import math
import queue
import threading
import time
from urllib.parse import urlsplit

import httpx
from agent.security.url_policy import is_public_address


_DNS_SLOTS = threading.BoundedSemaphore(4)


class FetchRefused(Exception):
    """A model-readable refusal under the public-page fetch policy."""


def positive(value, name, *, integer=True, zero=False):
    valid_type = type(value) is int if integer else type(value) in (int, float)
    if not valid_type or not math.isfinite(value) or value < (0 if zero else 1e-300):
        raise FetchRefused(f"Invalid {name} limit.")
    return value


class Budget:
    def __init__(self, seconds):
        self.deadline = time.monotonic() + positive(seconds, "timeout", integer=False)

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise FetchRefused("Page fetch exceeded the total time limit.")
        return left

    def resolve(self, resolver, host):
        # System DNS has no timeout API. One daemon job, with a bounded wait; never retry.
        if not _DNS_SLOTS.acquire(timeout=self.remaining()):
            raise FetchRefused("DNS resolver capacity exceeded; try later.")
        result = queue.Queue(maxsize=1)

        def work():
            try:
                result.put((list(resolver(host)), None))
            except Exception as error:
                result.put((None, error))
            finally:
                _DNS_SLOTS.release()

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception as error:
            _DNS_SLOTS.release()
            raise FetchRefused("Could not start DNS resolution; try later.") from error
        try:
            addresses, error = result.get(timeout=self.remaining())
        except queue.Empty as error:
            raise FetchRefused("DNS resolution exceeded the total time limit.") from error
        self.remaining()
        if error:
            if isinstance(error, (OSError, ValueError)):
                raise FetchRefused("Could not resolve the page host.") from error
            raise error
        return addresses


def destination(url, resolver, budget):
    try:
        if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError("Invalid URL characters")
        parts = urlsplit(url)
        port = parts.port
        if parts.scheme not in ("http", "https") or not parts.hostname or port == 0:
            raise ValueError("Invalid scheme, host or port")
        if parts.username is not None or parts.password is not None or "\\" in url:
            raise ValueError("Credentials or backslashes are forbidden")
        original = httpx.URL(url)
        host = original.host
        if "%" in host:
            raise ValueError("Scoped addresses are forbidden")
        try:
            ipaddress.ip_address(host)
            addresses = [host]
        except ValueError:
            addresses = budget.resolve(resolver, host)
        if not addresses or not all(is_public_address(address) for address in addresses):
            raise ValueError("Host must resolve only to public addresses")
        budget.remaining()
        return original.copy_with(host=addresses[0]), original.netloc.decode("ascii"), host
    except (ValueError, httpx.InvalidURL) as error:
        raise FetchRefused("Page URL refused: use a valid public HTTP(S) URL without credentials.") from error
