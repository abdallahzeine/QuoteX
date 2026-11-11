"""The real stdio path: the hub starts ``mcp_fixture_server.py`` through the SDK transport.

A local child process, no network, so this is deterministic tier. Every call carries a
timeout (30 s) so a hang fails the test instead of blocking the run, the fixture server ends
itself after 180 s, and every test closes its hub, which must end the child
(``test_closing_ends_the_child_process`` proves it). Written against mcp 2.x (the fixture
uses ``mcp.server.mcpserver.MCPServer``).
"""

import logging
import os
import sys
import time
from unittest import mock

from django.test import TestCase

from agent.mcp.adapter import server_tools
from agent.mcp.hub import McpError
from agent.models import McpServer
from agent.security import crypto
from agent.tests.mcp_support import (FIXTURE_TOOL_NAMES, new_hub, patch_hub, process_alive,
                                     stdio_server, wait_until)
from agent.tests.support import tool_context

CALL_TIMEOUT = 30
SENTINEL = "must-not-reach-the-child"


class StdioCase(TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"QX_SENTINEL_SECRET": SENTINEL,
                                               "API_KEY": "sk-not-for-children"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = stdio_server("fixture", env={"QX_FIXTURE_VALUE": "visible-to-the-child"})
        self.hub = new_hub(self)  # the default factory: the SDK's stdio transport
        patch_hub(self, self.hub)

    def call(self, name, args=None, timeout=CALL_TIMEOUT):
        return self.hub.call_tool(self.server, name, args or {}, timeout)

    def text(self, name, args=None) -> str:
        result = self.call(name, args)
        self.assertFalse(result.is_error, result)
        return result.parts[0]["text"]

    def reloaded(self) -> McpServer:
        return McpServer.objects.get(pk=self.server.pk)


class StdioHubTests(StdioCase):
    def test_a_test_lists_the_servers_tools_and_caches_them(self):
        result = self.hub.refresh(self.server)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.tool_count, len(FIXTURE_TOOL_NAMES))
        row = self.reloaded()
        self.assertEqual(row.status, "ok")
        cached = {item["name"]: item for item in row.tools_cache}
        self.assertEqual(set(cached), FIXTURE_TOOL_NAMES)
        self.assertEqual(cached["echo"]["description"], "Return the text unchanged.")
        schema = cached["echo"]["input_schema"]
        self.assertEqual(schema["properties"]["text"]["type"], "string")
        self.assertEqual(schema["required"], ["text"])

    def test_list_tools_returns_tool_infos(self):
        names = {tool.name for tool in self.hub.list_tools(self.server)}
        self.assertEqual(names, FIXTURE_TOOL_NAMES)

    def test_a_tool_call_returns_its_text_parts(self):
        result = self.call("echo", {"text": "hello"})
        self.assertFalse(result.is_error)
        self.assertEqual([(part["type"], part["text"]) for part in result.parts],
                         [("text", "hello")])

    def test_arguments_reach_the_tool_typed(self):
        self.assertEqual(self.text("add", {"a": 2, "b": 40}), "42")

    def test_a_failing_tool_is_an_error_result_with_its_message(self):
        result = self.call("fail", {"message": "disk on fire"})
        self.assertTrue(result.is_error)
        self.assertIn("disk on fire", result.parts[0]["text"])

    def test_an_image_part_is_returned_as_an_image_part(self):
        result = self.call("picture")
        self.assertFalse(result.is_error)
        self.assertEqual([part["type"] for part in result.parts], ["image"])

    def test_the_session_is_reused(self):
        first = self.text("pid")
        self.assertEqual(self.text("pid"), first)

    def test_a_call_that_takes_too_long_raises_and_the_server_stays_usable(self):
        started = time.monotonic()
        with self.assertRaises(McpError):
            self.call("slow", {"seconds": 60}, timeout=1)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(self.text("echo", {"text": "still here"}), "still here")

    def test_a_missing_program_is_a_failed_test_naming_it(self):
        ghost = stdio_server("ghost", command="qx-no-such-program-anywhere")
        result = self.hub.refresh(ghost)
        self.assertFalse(result.ok)
        self.assertIn("qx-no-such-program-anywhere", result.error)
        self.assertEqual(McpServer.objects.get(pk=ghost.pk).status, "error")

    def test_a_program_that_is_not_an_mcp_server_is_a_failed_test(self):
        sdk_log = logging.getLogger("mcp.client.stdio")  # it logs the unparsable line
        self.addCleanup(sdk_log.setLevel, sdk_log.level)
        sdk_log.setLevel(logging.CRITICAL)
        broken = stdio_server("broken", command=sys.executable, timeout_s=20,
                              args=["-c", "print('hello, not json-rpc')"])
        result = self.hub.refresh(broken)
        self.assertFalse(result.ok)
        self.assertTrue(result.error)
        self.assertEqual(McpServer.objects.get(pk=broken.pk).status, "error")


class StdioEnvironmentTests(StdioCase):
    def test_the_server_gets_its_own_variables(self):
        self.assertEqual(self.text("getenv", {"name": "QX_FIXTURE_VALUE"}), "visible-to-the-child")

    def test_the_encryption_key_and_the_process_environment_stay_out_of_the_child(self):
        self.assertIn(crypto.KEY_ENV, os.environ)  # it is in this process, so it could leak
        for name in (crypto.KEY_ENV, "QX_SENTINEL_SECRET", "API_KEY"):
            with self.subTest(name):
                self.assertEqual(self.text("getenv", {"name": name}), "<unset>")

    def test_the_sdk_default_environment_is_there(self):
        for name in ("PATH", "SYSTEMROOT" if os.name == "nt" else "HOME"):
            with self.subTest(name):
                self.assertNotEqual(self.text("getenv", {"name": name}), "<unset>")


class StdioProcessTests(StdioCase):
    def test_closing_ends_the_child_process(self):
        pid = int(self.text("pid"))
        self.assertTrue(process_alive(pid))
        self.hub.close(self.server)
        self.assertTrue(wait_until(lambda: not process_alive(pid), 20),
                        "the server process outlived close()")

    def test_close_all_ends_the_child_process(self):
        pid = int(self.text("pid"))
        self.hub.close_all()
        self.assertTrue(wait_until(lambda: not process_alive(pid), 20),
                        "the server process outlived close_all()")

    def test_a_new_session_is_a_new_process(self):
        first = int(self.text("pid"))
        self.hub.close(self.server)
        second = int(self.text("pid"))
        self.assertNotEqual(first, second)
        self.assertTrue(wait_until(lambda: not process_alive(first), 20))


class StdioToolTests(StdioCase):
    """The catalogue and the handler, end to end: refresh, then call as the dispatcher does."""

    def setUp(self):
        super().setUp()
        self.assertTrue(self.hub.refresh(self.server).ok)
        self.tools = {tool.name: tool for tool in server_tools(self.reloaded())}

    def test_the_cached_tools_are_agent_tools(self):
        self.assertEqual(set(self.tools), {f"mcp__fixture__{name}" for name in FIXTURE_TOOL_NAMES})
        self.assertEqual(self.tools["mcp__fixture__echo"].description,
                         "[Fixture] Return the text unchanged.")

    def test_a_handler_runs_the_tool_in_the_child(self):
        result = self.tools["mcp__fixture__echo"].handler(tool_context(), {"text": "hi there"})
        self.assertEqual((result.content, result.is_error, result.tainted),
                         ("hi there", False, True))

    def test_an_error_and_an_image_are_converted(self):
        error = self.tools["mcp__fixture__fail"].handler(tool_context(), {"message": "nope"})
        self.assertTrue(error.is_error)
        self.assertIn("nope", str(error.content))
        image = self.tools["mcp__fixture__picture"].handler(tool_context(), {})
        self.assertEqual(image.content, "[image omitted]")

    def test_a_timeout_is_an_error_result_not_an_exception(self):
        self.server.timeout_s = 1
        self.server.save()
        tool = {tool.name: tool for tool in server_tools(self.reloaded())}["mcp__fixture__slow"]
        result = tool.handler(tool_context(), {"seconds": 60})
        self.assertTrue(result.is_error)
