"""Fetch SSRF and redirect contracts, asserting actual outgoing connection targets."""

import httpx
from django.test import SimpleTestCase, override_settings

from agent.tests.web_support import ByteStream, FetchFixture
from agent.tools.web.fetch import FetchRefused


class FetchSecurityTests(FetchFixture, SimpleTestCase):
    def test_public_https_is_pinned_and_preserves_origin(self):
        page = self.fetch("https://example.org:8443/path?q=a")
        self.assertEqual((page.url, page.final_url), ("https://example.org:8443/path?q=a",) * 2)
        self.assertEqual((page.status, page.text, page.truncated), (200, "hello", False))
        self.assertEqual(len(self.requests), 1)
        self.assert_pinned(self.requests[0], "93.184.216.34", "example.org:8443")
        self.assertEqual(self.requests[0].url.port, 8443)
        self.assertEqual(self.requests[0].url.raw_path, b"/path?q=a")

    def test_public_http_allowed(self):
        self.fetch("http://example.org/page")
        self.assert_pinned(self.requests[0], "93.184.216.34", "example.org")

    def test_ipv6_public_address_and_nondefault_port(self):
        self.addresses["example.org"] = ["2606:4700:4700::1111"]
        self.fetch("https://example.org:8443/page")
        self.assert_pinned(self.requests[0], "2606:4700:4700::1111", "example.org:8443")

    def test_public_literal_ipv6(self):
        self.fetch("http://[2606:4700:4700::1111]:8080/page")
        self.assertEqual(self.requests[0].url.host, "2606:4700:4700::1111")
        self.assertEqual(self.requests[0].headers["host"], "[2606:4700:4700::1111]:8080")

    def test_public_embedded_ipv4_is_allowed(self):
        for address in ("::ffff:8.8.8.8", "64:ff9b::808:808"):
            with self.subTest(address=address):
                self.addresses["example.org"] = [address]
                self.fetch()
                self.assert_pinned(self.requests[-1], address, "example.org")

    def test_dns_rebinding_never_connects_using_hostname(self):
        calls = []

        def changing_dns(host):
            calls.append(host)
            return ["93.184.216.34"] if len(calls) == 1 else ["127.0.0.1"]

        self.fetch(resolver=changing_dns)
        self.assertEqual(len(self.requests), 1)
        self.assert_pinned(self.requests[0], "93.184.216.34", "example.org")

    def test_nonpublic_dns_answers_refused_before_any_send(self):
        addresses = ["127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.0.1", "169.254.169.254",
                     "0.0.0.0", "224.0.0.1", "240.0.0.1", "192.0.2.1", "::", "::1", "fc00::1",
                     "fe80::1", "ff02::1", "2001:db8::1", "::ffff:127.0.0.1", "::192.168.1.1",
                     "64:ff9b::a00:1"]
        for address in addresses:
            with self.subTest(address=address):
                self.addresses["example.org"] = [address]
                with self.assertRaises(FetchRefused):
                    self.fetch()
                self.assertEqual(self.requests, [])

    def test_mixed_public_private_dns_refused_in_either_order(self):
        for addresses in (["8.8.8.8", "127.0.0.1"], ["127.0.0.1", "8.8.8.8"]):
            self.addresses["example.org"] = addresses
            with self.assertRaises(FetchRefused):
                self.fetch()
        self.assertEqual(self.requests, [])

    def test_bad_urls_never_send(self):
        for url in ("file:///etc/passwd", "ftp://example.org", "//example.org/path", "https:///path",
                    "https://user:pass@example.org", "https://example.org:bad", "https://example.org:65536",
                    "https://[broken", "https://bad host/page", "http://127.0.0.1", "http://[::1]",
                    "http://2130706433", "http://0177.0.0.1", "http://0x7f000001"):
            with self.subTest(url=url), self.assertRaises(FetchRefused):
                self.fetch(url)
        self.assertEqual(self.requests, [])

    def test_empty_dns_and_resolution_failure_are_refusals(self):
        self.addresses["example.org"] = []
        with self.assertRaises(FetchRefused):
            self.fetch()

        def broken(host):
            raise OSError("DNS unavailable")

        with self.assertRaises(FetchRefused):
            self.fetch(resolver=broken)
        self.assertEqual(self.requests, [])


class RedirectTests(FetchFixture, SimpleTestCase):
    def test_default_allows_five_redirects_then_success(self):
        def respond(request):
            if len(self.requests) <= 5:
                return httpx.Response(302, headers={"location": f"/hop{len(self.requests)}"})
            return httpx.Response(200, text="done")

        self.assertEqual(self.fetch(handler=respond).text, "done")
        self.assertEqual(len(self.requests), 6)

    def test_relative_then_cross_host_redirects_rechecked_and_pinned(self):
        streams = [ByteStream([]), ByteStream([])]

        def respond(request):
            if len(self.requests) == 1:
                return httpx.Response(302, headers={"location": "/second"}, stream=streams[0])
            if len(self.requests) == 2:
                return httpx.Response(307, headers={"location": "https://other.org/final"}, stream=streams[1])
            return httpx.Response(200, text="final")

        page = self.fetch(handler=respond)
        self.assertEqual((page.url, page.final_url, page.text),
                         ("https://example.org/page", "https://other.org/final", "final"))
        self.assertEqual(len(self.requests), 3)
        for request, address, host in zip(self.requests, ["93.184.216.34"] * 2 + ["8.8.8.8"],
                                          ["example.org"] * 2 + ["other.org"]):
            self.assert_pinned(request, address, host)
        self.assertTrue(all(stream.closed for stream in streams))

    def test_redirect_private_host_refused_before_second_send(self):
        self.addresses["other.org"] = ["127.0.0.1"]
        stream = ByteStream([])
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(302, headers={
                "location": "http://other.org/admin"}, stream=stream))
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(stream.closed)

    def test_same_host_redirect_rechecks_changed_dns(self):
        def respond(request):
            self.addresses["example.org"] = ["127.0.0.1"]
            return httpx.Response(302, headers={"location": "/admin"})

        with self.assertRaises(FetchRefused):
            self.fetch(handler=respond)
        self.assertEqual(len(self.requests), 1)

    @override_settings(AGENT={"WEB": {"fetch_max_redirects": 2}})
    def test_redirect_limit_bounds_unique_chain(self):
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(302, headers={
                "location": f"/hop{len(self.requests)}"}))
        self.assertLessEqual(len(self.requests), 3)

    def test_redirect_loop_is_bounded(self):
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(302, headers={"location": "/page"}))
        self.assertLessEqual(len(self.requests), 6)

    def test_redirect_bad_scheme_is_refused(self):
        with self.assertRaises(FetchRefused):
            self.fetch(handler=lambda request: httpx.Response(302, headers={"location": "file:///secret"}))
        self.assertEqual(len(self.requests), 1)
