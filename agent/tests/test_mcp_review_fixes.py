"""Regression checks for phase 7 review findings 6 onward."""
import time
from unittest import mock
from django.test import TestCase, override_settings
from agent.mcp.hub import McpError
from agent.tests.mcp_support import FakeSessionFactory, make_mcp_server, new_hub


class CancellationTests(TestCase):
    def test_cancel_interrupts_a_waiting_call(self):
        factory = FakeSessionFactory().hang("slow", hang_s=2)
        hub = new_hub(self, factory)
        server = make_mcp_server()
        started = time.monotonic()
        with self.assertRaisesRegex(McpError, "cancel"):
            hub.call_tool(server, "slow", {}, 10,
                          cancelled=lambda: time.monotonic() - started > .2)
        self.assertLess(time.monotonic() - started, 1)
        self.assertTrue(factory.cancelled.wait(1))

    @override_settings(AGENT={"MCP": {"test_max_s": .2}})
    def test_refresh_has_an_overall_deadline(self):
        hub = new_hub(self, FakeSessionFactory(open_delay=2))
        started = time.monotonic()
        result = hub.refresh(make_mcp_server(timeout_s=3600))
        self.assertFalse(result.ok)
        self.assertLess(time.monotonic() - started, 1)
