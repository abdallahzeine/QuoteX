"""Network-free phase 4 fixtures at HTTPX's public transport/stream boundary."""

from contextlib import ExitStack
from unittest.mock import patch

import httpx


def block_network(testcase):
    for name in ("getaddrinfo", "create_connection"):
        guard = patch(f"socket.{name}", side_effect=AssertionError("real network forbidden"))
        guard.start()
        testcase.addCleanup(guard.stop)


def isolate_future_phases(testcase):
    """Keep the real phase-4 selector; replace only memory, skills and compaction."""
    from agent.tests.support import CompactionSpy, StaticMemoryStore, replace_function
    replace_function(testcase, "agent.skills.registry", "skill_index", lambda *a, **kw: "")
    replace_function(testcase, "agent.memory.store", "get_store", lambda: StaticMemoryStore())
    replace_function(testcase, "agent.runtime.compaction", "compact", CompactionSpy())


class ByteStream(httpx.SyncByteStream):
    def __init__(self, chunks, *, before_chunk=None, error=None):
        self.chunks = chunks
        self.before_chunk = before_chunk
        self.error = error
        self.closed = False
        self.reads = 0

    def __iter__(self):
        for chunk in self.chunks:
            self.reads += 1
            if self.before_chunk:
                self.before_chunk()
            yield chunk
        if self.error:
            raise self.error

    def close(self):
        self.closed = True


class FetchFixture:
    def setUp(self):
        super().setUp()
        self.requests = []
        self.resolutions = []
        self.addresses = {"example.org": ["93.184.216.34"], "other.org": ["8.8.8.8"]}
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        # A mistakenly created ordinary HTTP client must fail locally, including proxies.
        self.stack.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("real DNS forbidden")))
        self.stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("real network forbidden")))

    def resolver(self, host):
        self.resolutions.append(host)
        return self.addresses.get(host, [host])

    def transport(self, handler):
        def record(request):
            self.requests.append(request)
            return handler(request)
        return httpx.MockTransport(record)

    def fetch(self, url="https://example.org/page", *, handler=None, max_chars=12000, resolver=None):
        from agent.tools.web.fetch import fetch_page
        handler = handler or (lambda request: httpx.Response(200, text="hello"))
        return fetch_page(url, max_chars=max_chars, resolver=resolver or self.resolver,
                          transport=self.transport(handler))

    def assert_pinned(self, request, address, host):
        self.assertEqual(request.url.host, address)
        self.assertEqual(request.headers["host"], host)
        if request.url.scheme == "https":
            sni = request.extensions.get("sni_hostname")
            if isinstance(sni, bytes):
                sni = sni.decode("ascii")
            self.assertEqual(sni, host.split(":")[0] if not host.startswith("[") else address)
