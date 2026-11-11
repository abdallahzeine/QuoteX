"""The MCP hub over an in-process fake session (SPEC 9.2, 17 "MCP"): sessions, calls, failures.

``McpHub(session_factory=...)`` is the seam. No process is started and no socket is opened
here; the real stdio path is in ``test_mcp_stdio``. Lifecycle (close, idle, refresh) is in
``test_mcp_hub_lifecycle``.
"""

import threading
import time

from django.test import TestCase

from agent.mcp.adapter import McpCallResult
from agent.mcp.hub import McpError
from agent.mcp.transports import HttpParams
from agent.tests.mcp_support import (FakeSessionFactory, make_mcp_server, new_hub, text_result,
                                     tool_info, wait_until)

SECRET = "opaque-private-12345"


class HubCase(TestCase):
    def setUp(self):
        self.factory = FakeSessionFactory([tool_info("echo", "Echo."), tool_info("add", "Add.")])
        self.hub = new_hub(self, self.factory)
        self.server = make_mcp_server("files", "Files", status="unknown",
                                      headers={"Authorization": "Bearer abc-123-def"})

    def reloaded(self, server=None):
        server = server or self.server
        return type(server).objects.get(pk=server.pk)


class SessionTests(HubCase):
    def test_list_tools_returns_what_the_session_lists(self):
        tools = self.hub.list_tools(self.server)
        self.assertEqual(tools, [tool_info("echo", "Echo."), tool_info("add", "Add.")])

    def test_the_session_is_initialised_once_and_opened_with_the_servers_parameters(self):
        self.hub.list_tools(self.server)
        (session,) = self.factory.sessions
        self.assertEqual(session.initialized, 1)
        (params,) = self.factory.attempts
        self.assertIsInstance(params, HttpParams)
        self.assertEqual(params.url, self.server.url)
        self.assertEqual(dict(params.headers), {"Authorization": "Bearer abc-123-def"})
        self.assertEqual(params.timeout_s, self.server.timeout_s)

    def test_sessions_open_on_first_use_not_before(self):
        self.assertEqual(self.factory.attempts, [])

    def test_a_session_is_reused_by_later_calls(self):
        self.hub.list_tools(self.server)
        self.hub.call_tool(self.server, "echo", {"text": "a"}, 5)
        self.hub.call_tool(self.server, "echo", {"text": "b"}, 5)
        self.hub.list_tools(self.server)
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 0))
        self.assertEqual(self.factory.sessions[0].initialized, 1)

    def test_a_call_passes_the_tool_name_and_arguments_and_returns_the_result(self):
        self.factory.on("add", lambda args: text_result(str(args["a"] + args["b"])))
        result = self.hub.call_tool(self.server, "add", {"a": 2, "b": 3}, 5)
        self.assertEqual(result, text_result("5"))
        (call,) = self.factory.calls
        self.assertEqual((call.name, call.arguments), ("add", {"a": 2, "b": 3}))

    def test_a_tool_error_is_a_result_not_an_exception(self):
        self.factory.on("echo", lambda args: McpCallResult(({"type": "text", "text": "bad"},), True))
        result = self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.assertTrue(result.is_error)
        self.assertNotEqual(self.reloaded().status, "error")  # a tool error is not a broken server

    def test_every_server_has_its_own_session(self):
        other = make_mcp_server("notes", "Notes", url="http://127.0.0.1:9/other", status="unknown")
        self.hub.list_tools(self.server)
        self.hub.list_tools(other)
        self.hub.list_tools(self.server)
        self.assertEqual(self.factory.opened, 2)
        self.assertEqual({params.url for params in self.factory.attempts},
                         {self.server.url, other.url})

    def test_the_tool_list_is_asked_of_the_session_each_time(self):
        self.hub.list_tools(self.server)
        self.factory.tools.append(tool_info("new", "Added later."))
        self.assertEqual([tool.name for tool in self.hub.list_tools(self.server)],
                         ["echo", "add", "new"])
        self.assertEqual(self.factory.opened, 1)

    def test_two_threads_using_a_server_for_the_first_time_share_one_session(self):
        factory = FakeSessionFactory([tool_info("echo")], open_delay=0.3)
        hub = new_hub(self, factory)
        results, errors = [], []

        def use():
            try:
                results.append(hub.call_tool(self.server, "echo", {"text": "x"}, 10))
            except BaseException as error:
                errors.append(error)

        threads = [threading.Thread(target=use) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(factory.opened, 1)


class CallTimeoutTests(HubCase):
    def test_a_call_that_does_not_answer_in_time_raises_mcp_error(self):
        self.factory.hang("echo")
        started = time.monotonic()
        with self.assertRaises(McpError) as raised:
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 0.3)
        self.assertLess(time.monotonic() - started, 4.0)  # not the 5 s the server would take
        self.assertRegex(str(raised.exception), r"(?i)time")

    def test_the_hung_call_is_cancelled_not_left_running(self):
        self.factory.hang("echo")
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 0.3)
        self.assertTrue(self.factory.cancelled.wait(3.0), "the hung call was never cancelled")

    def test_the_hub_still_serves_calls_after_a_timeout(self):
        self.factory.hang("echo")
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 0.3)
        result = self.hub.call_tool(self.server, "add", {"a": 1, "b": 1}, 5)
        self.assertFalse(result.is_error)
        self.assertEqual(result.parts[0]["text"], 'add: {"a": 1, "b": 1}')

    def test_a_slow_call_within_its_timeout_succeeds(self):
        self.factory.hang("echo", hang_s=1.0)
        started = time.monotonic()
        result = self.hub.call_tool(self.server, "echo", {"text": "x"}, 10)
        self.assertGreaterEqual(time.monotonic() - started, 0.9)
        self.assertEqual(result, text_result("late answer"))

    def test_listing_tools_from_a_connection_that_never_opens_times_out(self):
        factory = FakeSessionFactory([tool_info("echo")], open_delay=5.0)
        hub = new_hub(self, factory)
        server = make_mcp_server("slowopen", "Slow open", status="unknown", timeout_s=1)
        started = time.monotonic()
        with self.assertRaises(McpError):
            hub.list_tools(server)
        self.assertLess(time.monotonic() - started, 4.0)


class ConnectionFailureTests(HubCase):
    def test_a_failed_connection_raises_mcp_error_and_marks_the_server(self):
        self.factory.fail_open(ConnectionRefusedError("Connection refused by 127.0.0.1:9"))
        with self.assertRaises(McpError) as raised:
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        row = self.reloaded()
        self.assertEqual(row.status, "error")
        self.assertIn("refused", row.last_error)
        self.assertIn("refused", str(raised.exception))
        self.assertEqual((self.server.status, self.server.last_error),
                         (row.status, row.last_error))  # the instance the caller holds too

    def test_whatever_the_transport_raises_the_caller_sees_mcp_error(self):
        errors = {
            "os error": OSError("pipe broke"),
            "refused": ConnectionRefusedError("refused"),
            "runtime": RuntimeError("boom"),
            "timeout": TimeoutError("connect timed out"),
            "value": ValueError("bad url"),
            "task group": ExceptionGroup("unhandled errors in a TaskGroup", [OSError("refused")]),
        }
        for label, error in errors.items():
            with self.subTest(label):
                self.factory.fail_open(error)
                with self.assertRaises(McpError):
                    self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
                self.assertEqual(self.reloaded().status, "error")

    def test_listing_tools_from_an_unreachable_server_raises_mcp_error(self):
        self.factory.fail_open(OSError("unreachable"))
        with self.assertRaises(McpError):
            self.hub.list_tools(self.server)

    def test_a_failed_initialize_raises_and_closes_the_half_open_session(self):
        self.factory.initialize_error = RuntimeError("protocol version mismatch")
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.assertEqual(self.reloaded().status, "error")
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 1))

    def test_a_failed_connection_is_retried_by_the_next_call(self):
        self.factory.fail_open(OSError("down"))
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        result = self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.assertFalse(result.is_error)
        self.assertEqual(self.factory.opened, 1)

    def test_a_session_that_dies_mid_call_raises_and_is_not_reused(self):
        self.factory.die_on("echo")
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.factory.handlers.clear()
        result = self.hub.call_tool(self.server, "add", {"a": 1, "b": 2}, 5)
        self.assertFalse(result.is_error)
        self.assertEqual(self.factory.opened, 2)
        self.assertTrue(wait_until(lambda: self.factory.sessions[0] in self.factory.exited))

    def test_a_command_that_does_not_exist_is_reported_by_name_and_never_started(self):
        missing = make_mcp_server("ghost", "Ghost", transport="stdio", url="", status="unknown",
                                  command="qx-no-such-program-anywhere")
        with self.assertRaises(McpError) as raised:
            self.hub.call_tool(missing, "echo", {"text": "x"}, 5)
        self.assertIn("qx-no-such-program-anywhere", str(raised.exception))
        self.assertEqual(self.factory.attempts, [])
        self.assertEqual(self.reloaded(missing).status, "error")

    def test_secrets_never_reach_the_stored_or_raised_message(self):
        server = make_mcp_server("keyed", "Keyed", status="unknown", url="http://127.0.0.1:9/k",
                                 headers={"X-Api-Key": SECRET}, env={"TOKEN": SECRET + "-env"})
        self.factory.fail_open(RuntimeError(f"upstream rejected {SECRET} and {SECRET}-env"))
        with self.assertRaises(McpError) as raised:
            self.hub.call_tool(server, "echo", {"text": "x"}, 5)
        self.assertNotIn(SECRET, str(raised.exception))
        self.assertNotIn(SECRET, self.reloaded(server).last_error)
        self.assertEqual(self.reloaded(server).status, "error")

    def test_headers_that_cannot_be_decrypted_are_an_mcp_error(self):
        self.server.encrypted_headers = "not-a-fernet-token"
        self.server.save()
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.assertEqual(self.reloaded().status, "error")
        self.assertEqual(self.factory.attempts, [])


class ChangedParametersTests(HubCase):
    """A session is only reused by a caller with the same connection parameters."""

    def stale_copy_and_current_row(self):
        stale = self.reloaded()
        current = self.reloaded()
        current.encrypted_headers = make_mcp_server(
            "scratch", headers={"Authorization": "Bearer rotated-999"}).encrypted_headers
        current.save()
        return stale, current

    def test_a_call_with_other_parameters_gets_a_new_session_and_the_old_one_is_closed(self):
        stale, current = self.stale_copy_and_current_row()
        self.hub.call_tool(stale, "echo", {"text": "a"}, 5)
        self.hub.call_tool(current, "echo", {"text": "b"}, 5)
        self.assertEqual((self.factory.opened, self.factory.closed), (2, 1))
        self.assertEqual(dict(self.factory.calls[1].params.headers),
                         {"Authorization": "Bearer rotated-999"})

    def test_a_later_caller_with_the_old_parameters_does_not_get_the_new_session(self):
        stale, current = self.stale_copy_and_current_row()
        self.hub.call_tool(current, "echo", {"text": "a"}, 5)
        self.hub.call_tool(stale, "echo", {"text": "b"}, 5)
        self.assertEqual(dict(self.factory.calls[1].params.headers),
                         {"Authorization": "Bearer abc-123-def"})

    def test_equal_parameters_share_one_session(self):
        self.hub.call_tool(self.reloaded(), "echo", {"text": "a"}, 5)
        self.hub.call_tool(self.reloaded(), "echo", {"text": "b"}, 5)
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 0))


class RpcErrorTests(HubCase):
    """A JSON-RPC error answer is a failed call; the session is fine and stays."""

    def test_an_rpc_error_fails_the_call_but_keeps_the_session(self):
        from agent.mcp._sessions import RpcError

        def refuse(arguments):
            raise RpcError("bad params")

        self.factory.on("echo", refuse)
        with self.assertRaises(McpError) as raised:
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.assertIn("bad params", str(raised.exception))
        self.hub.call_tool(self.server, "add", {"a": 1, "b": 1}, 5)
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 0))
        self.assertNotEqual(type(self.server).objects.get(pk=self.server.pk).status, "error")

    def test_any_other_failure_still_discards_the_session(self):
        def broken(arguments):
            raise ConnectionResetError("reset")

        self.factory.on("echo", broken)
        with self.assertRaises(McpError):
            self.hub.call_tool(self.server, "echo", {"text": "x"}, 5)
        self.hub.call_tool(self.server, "add", {"a": 1, "b": 1}, 5)
        self.assertEqual((self.factory.opened, self.factory.closed), (2, 1))


class SdkErrorMappingTests(HubCase):
    """``SdkSession`` tells a server's JSON-RPC error from a broken connection."""

    def call(self, code):
        import asyncio

        from mcp.shared.exceptions import MCPError

        from agent.mcp._sdk import SdkSession

        class Stub:
            async def call_tool(self, name, arguments):
                raise MCPError(code, "from the server")

        return asyncio.run(SdkSession(Stub()).call_tool("echo", {}))

    def test_an_error_code_of_the_server_becomes_an_rpc_error(self):
        from agent.mcp._sessions import RpcError

        for code in (-32602, -32601, -32603, 1234):
            with self.subTest(code):
                with self.assertRaises(RpcError):
                    self.call(code)

    def test_a_closed_connection_or_a_timeout_stays_a_transport_failure(self):
        from mcp.shared.exceptions import MCPError

        from agent.mcp._sessions import RpcError

        for code in (-32000, -32001):
            with self.subTest(code):
                with self.assertRaises(MCPError) as raised:
                    self.call(code)
                self.assertNotIsInstance(raised.exception, RpcError)
