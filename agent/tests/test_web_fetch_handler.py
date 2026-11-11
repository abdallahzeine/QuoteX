"""Public web_fetch handler: argument defaults and model-readable results."""

from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, override_settings

from agent.tests.support import tool_context
from agent.tools.web.fetch import FetchedPage, FetchRefused, WEB_FETCH


class FetchHandlerTests(SimpleTestCase):
    def test_result_contract_and_default(self):
        page = FetchedPage("https://example.org", "https://other.org", 200, "text/plain", "hello", False)
        with patch("agent.tools.web.fetch.fetch_page", return_value=page) as fetch:
            result = WEB_FETCH.handler(tool_context(), {"url": page.url})
        fetch.assert_called_once_with(page.url, max_chars=12000)
        self.assertFalse(result.is_error)
        self.assertEqual(result.content, {"url": page.url, "final_url": page.final_url,
                         "content_type": "text/plain", "text": "hello", "truncated": False})
        self.assertEqual(result.summary, "Fetched https://other.org (5 characters)")
        self.assertEqual(result.refs, ())

    @override_settings(AGENT={"WEB": {"fetch_max_chars": 800}})
    def test_configured_default_and_explicit_override(self):
        page = FetchedPage("https://example.org", "https://example.org", 200, "text/plain", "x", True)
        with patch("agent.tools.web.fetch.fetch_page", return_value=page) as fetch:
            self.assertTrue(WEB_FETCH.handler(tool_context(), {"url": page.url}).content["truncated"])
            fetch.assert_called_with(page.url, max_chars=800)
            WEB_FETCH.handler(tool_context(), {"url": page.url, "max_chars": 500})
            fetch.assert_called_with(page.url, max_chars=500)

    def test_expected_failures_are_model_readable(self):
        for error in (FetchRefused("Private address refused"), httpx.ConnectError("Connection unavailable"),
                      httpx.ReadTimeout("Timed out")):
            with self.subTest(error=type(error).__name__), patch("agent.tools.web.fetch.fetch_page", side_effect=error):
                result = WEB_FETCH.handler(tool_context(), {"url": "https://example.org"})
                self.assertTrue(result.is_error)
                self.assertTrue(result.content["error"])
                self.assertTrue(result.summary)
                self.assertEqual(result.refs, ())
