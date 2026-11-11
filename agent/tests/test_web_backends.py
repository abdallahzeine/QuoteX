"""HTTP contracts verified with Context7 official Brave, SearXNG, HTTPX and DDGS docs.

Sources: api-dashboard.search.brave.com/app/documentation/web-search/get-started,
docs.searxng.org/dev/search_api.html, github.com/deedy5/ddgs and encode/httpx.
Only supplied clients / the external ddgs package boundary are replaced.
"""

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from django.test import SimpleTestCase

from agent.tests.web_support import block_network
from agent.tools.web.backends.brave import BraveBackend, ENDPOINT
from agent.tools.web.backends.searxng import SearxngBackend
from agent.tools.web.search import SearchError, SearchHit


class HttpBackendTests(SimpleTestCase):
    def setUp(self):
        block_network(self)

    def http_client(self, handler):
        client = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
        self.addCleanup(client.close)
        return client

    def test_brave_request_mapping_and_cap(self):
        requests = []

        def respond(request):
            requests.append(request)
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url).split("?")[0], ENDPOINT)
            self.assertEqual(request.url.params["q"], "a & ب")
            self.assertEqual(request.url.params["count"], "2")
            self.assertEqual(request.headers["X-Subscription-Token"], "fixture-secret")
            self.assertNotIn("fixture-secret", str(request.url))
            return httpx.Response(200, json={"web": {"results": [
                {"title": str(i), "url": f"https://example.org/{i}", "description": "body"}
                for i in range(4)]}})

        backend = BraveBackend("fixture-secret", http_client=self.http_client(respond))
        self.assertEqual(backend.search("a & ب", 2), [SearchHit(str(i), f"https://example.org/{i}", "body")
                                                     for i in range(2)])
        self.assertEqual(len(requests), 1)

    def test_searxng_local_url_request_mapping_and_cap(self):
        def respond(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url).split("?")[0], "http://127.0.0.1:8080/instance/search")
            self.assertEqual(request.url.params["q"], "a & ب")
            self.assertEqual(request.url.params["format"], "json")
            return httpx.Response(200, json={"results": [
                {"title": str(i), "url": f"https://example.org/{i}", "content": "body"}
                for i in range(4)]})

        backend = SearxngBackend("http://127.0.0.1:8080/instance/", http_client=self.http_client(respond))
        self.assertEqual(backend.search("a & ب", 2), [SearchHit(str(i), f"https://example.org/{i}", "body")
                                                     for i in range(2)])

    def test_empty_results(self):
        for kind, payload in (("brave", {"web": {"results": []}}), ("searxng", {"results": []})):
            with self.subTest(kind=kind):
                client = self.http_client(lambda request: httpx.Response(200, json=payload))
                backend = BraveBackend("fixture-secret", http_client=client) if kind == "brave" else (
                    SearxngBackend("http://127.0.0.1", http_client=client))
                self.assertEqual(backend.search("query", 2), [])

    def test_brave_refused_key_is_actionable_and_safe(self):
        for status in (401, 403):
            with self.subTest(status=status):
                client = self.http_client(lambda request: httpx.Response(status, text="fixture-secret"))
                backend = BraveBackend("fixture-secret", http_client=client)
                with self.assertRaises(SearchError) as caught:
                    backend.search("query", 2)
                message = str(caught.exception).lower()
                self.assertIn("key", message)
                self.assertNotIn("fixture-secret", message)

    def test_searxng_disabled_json_is_actionable(self):
        backend = SearxngBackend("http://127.0.0.1", http_client=self.http_client(
            lambda request: httpx.Response(403, text="Forbidden")))
        with self.assertRaises(SearchError) as caught:
            backend.search("query", 2)
        self.assertIn("json", str(caught.exception).lower())

    def test_bad_responses_are_search_errors(self):
        for kind in ("brave", "searxng"):
            for status, content in ((500, b"upstream error"), (200, b"not json"),
                                    (200, b"null"), (200, b'{"results":42,"web":{"results":42}}')):
                with self.subTest(kind=kind, status=status, content=content):
                    client = self.http_client(lambda request: httpx.Response(status, content=content))
                    backend = BraveBackend("fixture-secret", http_client=client) if kind == "brave" else (
                        SearxngBackend("http://127.0.0.1", http_client=client))
                    with self.assertRaises(SearchError) as caught:
                        backend.search("query", 2)
                    self.assertTrue(str(caught.exception))
                    self.assertNotIn("fixture-secret", str(caught.exception))

    def test_transport_errors_do_not_echo_key(self):
        def broken(request):
            raise httpx.ConnectError("connection failed fixture-secret", request=request)

        backend = BraveBackend("fixture-secret", http_client=self.http_client(broken))
        with self.assertRaises(SearchError) as caught:
            backend.search("query", 2)
        self.assertNotIn("fixture-secret", str(caught.exception))
        self.assertTrue(str(caught.exception))

    def test_searxng_transport_failure(self):
        def broken(request):
            raise httpx.ReadTimeout("unavailable", request=request)

        backend = SearxngBackend("http://127.0.0.1", http_client=self.http_client(broken))
        with self.assertRaises(SearchError):
            backend.search("query", 2)

    def test_searxng_rejects_invalid_connection_urls_before_io(self):
        from agent.security.url_policy import UrlPolicyError
        client = self.http_client(lambda request: self.fail("invalid connection URL reached I/O"))
        for url in ("ftp://127.0.0.1", "https://user:fixture-secret@example.org", "https://example.org:bad"):
            with self.subTest(url=url), self.assertRaises((UrlPolicyError, SearchError)):
                backend = SearxngBackend(url, http_client=client)
                backend.search("query", 2)


class DuckDuckGoTests(SimpleTestCase):
    def setUp(self):
        block_network(self)

    def dependency(self):
        factory = MagicMock()
        factory.return_value.__enter__.return_value = factory.return_value
        from ddgs.exceptions import DDGSException
        patcher = patch.dict(sys.modules, {"ddgs": SimpleNamespace(DDGS=factory),
                                          "ddgs.exceptions": SimpleNamespace(DDGSException=DDGSException)})
        patcher.start()
        self.addCleanup(patcher.stop)
        from agent.tools.web.backends import duckduckgo
        self.backend_class = duckduckgo.DuckDuckGoBackend
        # Also replace an already-imported binding to the same external package API.
        if hasattr(duckduckgo, "DDGS"):
            binding = patch.object(duckduckgo, "DDGS", factory)
            binding.start()
            self.addCleanup(binding.stop)
        return factory

    def test_mapping_request_and_cap_at_external_boundary(self):
        factory = self.dependency()
        factory.return_value.text.return_value = [
            {"title": str(i), "href": f"https://example.org/{i}", "body": "snippet"} for i in range(4)]
        backend = self.backend_class(timeout_s=3)
        self.assertEqual(backend.search("query", 2), [SearchHit(str(i), f"https://example.org/{i}", "snippet")
                                                    for i in range(2)])
        call = factory.return_value.text.call_args
        self.assertEqual(call.kwargs["max_results"], 2)
        self.assertEqual(call.args[0] if call.args else call.kwargs["query"], "query")

    def test_dependency_failure_becomes_search_error(self):
        factory = self.dependency()
        factory.return_value.text.side_effect = RuntimeError("upstream unavailable")
        with self.assertRaises(SearchError) as caught:
            self.backend_class().search("query", 2)
        self.assertTrue(str(caught.exception))
