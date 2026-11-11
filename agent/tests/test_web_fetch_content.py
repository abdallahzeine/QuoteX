"""Streaming resource budgets, readable content and response lifetime."""

import gzip
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, override_settings

from agent.tests.web_support import ByteStream, FetchFixture
from agent.tools.web.fetch import FetchRefused, html_to_text


class HtmlTests(SimpleTestCase):
    def test_title_first_without_head_script_or_style(self):
        text = html_to_text('<html><head><title>A &amp; B</title><meta name="x" content="secret">'
                            '<style>hidden-style</style><script>hidden-script</script>head-noise</head>'
                            '<body><h1>Heading</h1><p>One <b>bold</b> &lt;two&gt;.</p>'
                            '<script>body-script</script><style>body-style</style></body></html>')
        self.assertEqual(text.splitlines()[0], "A & B")
        for hidden in ("hidden-style", "hidden-script", "head-noise", "body-script", "body-style", "secret"):
            self.assertNotIn(hidden, text)
        self.assertIn("Heading", text)
        self.assertIn("One bold <two>.", text)
        self.assertEqual(text.count("A & B"), 1)

    def test_block_boundaries_inline_spacing_entities_and_unicode(self):
        text = html_to_text('<div>  First\n <b>bold</b>   text&nbsp;&amp; ب </div>'
                            '<p>Second<br>Third</p><ul><li>Fourth</li><li>Fifth</li></ul>')
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertEqual(lines, ["First bold text & ب", "Second", "Third", "Fourth", "Fifth"])

    def test_empty_document(self):
        self.assertEqual(html_to_text(""), "")


class FetchContentTests(FetchFixture, SimpleTestCase):
    def test_text_and_json_types_preserve_content(self):
        for content_type in ("text/plain; charset=utf-8", "text/csv", "application/json", "application/ld+json"):
            with self.subTest(content_type=content_type):
                page = self.fetch(handler=lambda request: httpx.Response(200, content='{"ب": "&"}\n'.encode(),
                    headers={"content-type": content_type}))
                self.assertEqual(page.text, '{"ب": "&"}\n')
                self.assertFalse(page.truncated)

    def test_html_is_converted(self):
        page = self.fetch(handler=lambda request: httpx.Response(200, text="<p>hello &amp; ب</p>",
                             headers={"content-type": "text/html; charset=utf-8"}))
        self.assertEqual(page.text, "hello & ب")

    def test_character_limit_counts_characters_and_marks_truncation(self):
        for size, truncated in ((4, True), (5, False), (6, False)):
            with self.subTest(size=size):
                page = self.fetch(max_chars=size, handler=lambda request: httpx.Response(200, text="ب😀abc"))
                self.assertEqual(page.text, "ب😀abc"[:size])
                self.assertEqual(page.truncated, truncated)

    def test_split_multibyte_stream_decodes_without_replacement(self):
        data = "ب😀end".encode()
        stream = ByteStream([data[:1], data[1:4], data[4:]])
        page = self.fetch(handler=lambda request: httpx.Response(200, stream=stream,
                             headers={"content-type": "text/plain; charset=utf-8"}))
        self.assertEqual(page.text, "ب😀end")
        self.assertTrue(stream.closed)

    @override_settings(AGENT={"WEB": {"fetch_max_bytes": 8}})
    def test_stream_cap_with_missing_or_lying_content_length(self):
        for length in (None, "1", "8"):
            with self.subTest(length=length):
                stream = ByteStream([b"1234", b"5678", b"9", b"never-read"])
                headers = {"content-type": "text/plain"}
                if length is not None:
                    headers["content-length"] = length
                with self.assertRaises(FetchRefused):
                    self.fetch(handler=lambda request: httpx.Response(200, headers=headers, stream=stream))
                self.assertTrue(stream.closed)
                self.assertLessEqual(stream.reads, 3)

    @override_settings(AGENT={"WEB": {"fetch_max_bytes": 8}})
    def test_byte_cap_is_not_character_count(self):
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(200, content="ب".encode() * 5,
                                 headers={"content-type": "text/plain; charset=utf-8"}))

    @override_settings(AGENT={"WEB": {"fetch_max_bytes": 8}})
    def test_exact_byte_cap_allowed(self):
        page = self.fetch(handler=lambda request: httpx.Response(200, content=b"12345678",
                             headers={"content-type": "text/plain"}))
        self.assertEqual(page.text, "12345678")

    @override_settings(AGENT={"WEB": {"fetch_max_bytes": 128}})
    def test_decompressed_output_is_bounded(self):
        stream = ByteStream([gzip.compress(b"x" * 4096)])
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(200, stream=stream,
                headers={"content-type": "text/plain", "content-encoding": "gzip"}))
        self.assertTrue(stream.closed)

    def test_binary_refused_and_response_closed(self):
        for kind in ("image/png", "application/pdf", "application/octet-stream"):
            with self.subTest(kind=kind):
                stream = ByteStream([b"binary"])
                with self.assertRaises(FetchRefused):
                    self.fetch(handler=lambda request: httpx.Response(200, stream=stream,
                                         headers={"content-type": kind}))
                self.assertTrue(stream.closed)

    def test_transport_error_propagates(self):
        def broken(request):
            raise httpx.ConnectError("offline", request=request)

        with self.assertRaises(httpx.TransportError):
            self.fetch(handler=broken)

    def test_stream_failure_closes_response(self):
        stream = ByteStream([b"partial"], error=httpx.ReadError("disconnected"))
        with self.assertRaises(httpx.TransportError):
            self.fetch(handler=lambda request: httpx.Response(200, stream=stream,
                                 headers={"content-type": "text/plain"}))
        self.assertTrue(stream.closed)

    @override_settings(AGENT={"WEB": {"fetch_timeout_s": 1}})
    def test_total_budget_includes_redirects_and_streaming(self):
        now = [100.0]
        streams = []

        def tick():
            now[0] += 0.4

        def respond(request):
            tick()  # neither connection nor chunk individually exceeds the timeout
            if len(self.requests) == 1:
                stream = ByteStream([])
                streams.append(stream)
                return httpx.Response(302, headers={"location": "/final"}, stream=stream)
            stream = ByteStream([b"a", b"b", b"c"], before_chunk=tick)
            streams.append(stream)
            return httpx.Response(200, headers={"content-type": "text/plain"}, stream=stream)

        # Standard monotonic clock seam; no real waiting or implementation-private helpers.
        with patch("time.monotonic", side_effect=lambda: now[0]), patch("time.perf_counter", side_effect=lambda: now[0]):
            with self.assertRaises((FetchRefused, httpx.TimeoutException)):
                self.fetch(handler=respond)
        self.assertTrue(all(stream.closed for stream in streams))

    @override_settings(AGENT={"WEB": {"fetch_timeout_s": 1}})
    def test_total_budget_includes_resolution(self):
        now = [100.0]

        def slow_resolver(host):
            now[0] += 2
            return ["93.184.216.34"]

        with patch("time.monotonic", side_effect=lambda: now[0]), patch("time.perf_counter", side_effect=lambda: now[0]):
            with self.assertRaises((FetchRefused, httpx.TimeoutException)):
                self.fetch(resolver=slow_resolver)
        self.assertEqual(self.requests, [])
