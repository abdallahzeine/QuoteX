"""Hub lifecycle (SPEC 9.1, 9.2): close, idle close, close_all, refresh ("Test"), get_hub.

Over the in-process fake session; see ``test_mcp_hub`` for sessions, calls and failures.
Idle tests use real, short intervals (``idle_close_s`` of 0.5 to 1 s) and poll for the
outcome with a generous ceiling instead of sleeping a fixed time.
"""

import threading
import time
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from agent.mcp import hub as hub_module
from agent.mcp.adapter import McpToolInfo, server_tools
from agent.mcp.hub import McpHub, RefreshResult
from agent.models import McpServer
from agent.tests.mcp_support import (FakeSessionFactory, close_with_deadline, make_mcp_server,
                                     new_hub, tool_info, wait_until)


class LifecycleCase(TestCase):
    def setUp(self):
        self.factory = FakeSessionFactory([tool_info("echo", "Echo."), tool_info("add", "Add.")])
        self.server = make_mcp_server("files", "Files", status="unknown")

    def use(self, hub, server=None):
        return hub.call_tool(server or self.server, "echo", {"text": "x"}, 5)

    def reloaded(self, server=None) -> McpServer:
        return McpServer.objects.get(pk=(server or self.server).pk)


class CloseTests(LifecycleCase):
    def test_close_leaves_the_session_and_the_next_use_opens_a_new_one(self):
        hub = new_hub(self, self.factory)
        self.use(hub)
        hub.close(self.server)
        self.assertEqual(self.factory.closed, 1)  # already closed when close returns
        self.use(hub)
        self.assertEqual((self.factory.opened, self.factory.closed), (2, 1))

    def test_close_is_by_server_not_by_object(self):
        hub = new_hub(self, self.factory)
        self.use(hub)
        hub.close(self.reloaded())  # the API passes a freshly loaded row
        self.assertEqual(self.factory.closed, 1)

    def test_close_of_a_server_without_a_session_does_nothing(self):
        hub = new_hub(self, self.factory)
        hub.close(self.server)
        self.assertEqual((self.factory.opened, self.factory.closed), (0, 0))

    def test_close_touches_only_that_servers_session(self):
        other = make_mcp_server("notes", "Notes", url="http://127.0.0.1:9/other", status="unknown")
        hub = new_hub(self, self.factory)
        self.use(hub)
        self.use(hub, other)
        hub.close(other)
        closed = [session.params.url for session in self.factory.exited]
        self.assertEqual(closed, [other.url])
        self.use(hub)  # the other session is still there
        self.assertEqual(self.factory.opened, 2)


class CloseAllTests(LifecycleCase):
    def test_close_all_closes_every_session(self):
        other = make_mcp_server("notes", "Notes", url="http://127.0.0.1:9/other", status="unknown")
        hub = new_hub(self, self.factory)
        self.use(hub)
        self.use(hub, other)
        hub.close_all()
        self.assertEqual((self.factory.opened, self.factory.closed), (2, 2))

    def test_close_all_stops_the_loop_thread_and_may_be_called_twice(self):
        before = threading.active_count()
        hub = McpHub(session_factory=self.factory)
        self.addCleanup(close_with_deadline, hub)
        self.use(hub)
        self.assertGreater(threading.active_count(), before)  # one thread runs the loop
        hub.close_all()
        self.assertTrue(wait_until(lambda: threading.active_count() <= before, 5.0),
                        "the hub's thread is still running")
        hub.close_all()

    def test_close_all_on_an_unused_hub_is_harmless(self):
        new_hub(self, self.factory).close_all()
        self.assertEqual(self.factory.opened, 0)


class IdleTests(LifecycleCase):
    def test_an_idle_session_is_closed_and_reopened_on_demand(self):
        hub = new_hub(self, self.factory, idle_close_s=0.5)
        self.use(hub)
        self.assertTrue(wait_until(lambda: self.factory.closed == 1, 8.0),
                        "the idle session was not closed")
        self.use(hub)
        self.assertEqual(self.factory.opened, 2)

    def test_a_session_in_use_is_not_closed(self):
        hub = new_hub(self, self.factory, idle_close_s=1.0)
        for _ in range(8):  # 2.4 s of activity, each gap well under the idle time
            self.use(hub)
            time.sleep(0.3)
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 0))

    def test_idle_time_defaults_to_the_module_setting(self):
        with override_settings(AGENT={"MCP": {"idle_close_s": 0.5}}):
            hub = new_hub(self, self.factory)
            self.use(hub)
            self.assertTrue(wait_until(lambda: self.factory.closed == 1, 8.0),
                            "the setting MCP['idle_close_s'] was not used")


class RefreshTests(LifecycleCase):
    def test_a_successful_test_stores_the_tools_and_marks_the_server_ok(self):
        self.server.status, self.server.last_error = "error", "old failure"
        self.server.save()
        hub = new_hub(self, self.factory)
        before = timezone.now()
        result = hub.refresh(self.server)
        self.assertEqual(result, RefreshResult(ok=True, tool_count=2, error=""))
        for row in (self.reloaded(), self.server):
            self.assertEqual(row.status, "ok")
            self.assertEqual(row.last_error, "")
            self.assertEqual(row.tools_cache,  # stored with the schema already checked
                             [{**tool.to_json(), "checked": True} for tool in self.factory.tools])
            self.assertGreaterEqual(row.tools_fetched_at, before)
            self.assertLess((timezone.now() - row.tools_fetched_at).total_seconds(), 60)

    def test_the_stored_tools_are_the_catalogue_of_the_server(self):
        hub = new_hub(self, self.factory)
        hub.refresh(self.server)
        self.assertEqual([tool.name for tool in server_tools(self.reloaded())],
                         ["mcp__files__echo", "mcp__files__add"])
        self.assertEqual([McpToolInfo.from_json(item) for item in self.reloaded().tools_cache],
                         self.factory.tools)

    def test_a_second_test_replaces_the_cache(self):
        hub = new_hub(self, self.factory)
        hub.refresh(self.server)
        self.factory.tools[:] = [tool_info("only")]
        result = hub.refresh(self.server)
        self.assertEqual(result.tool_count, 1)
        self.assertEqual([item["name"] for item in self.reloaded().tools_cache], ["only"])

    def test_a_server_without_tools_is_still_ok(self):
        self.factory.tools[:] = []
        result = new_hub(self, self.factory).refresh(self.server)
        self.assertEqual(result, RefreshResult(True, 0, ""))
        self.assertEqual(self.reloaded().status, "ok")

    def test_a_failed_test_reports_the_error_and_marks_the_server(self):
        self.factory.fail_open(ConnectionRefusedError("Connection refused"))
        result = new_hub(self, self.factory).refresh(self.server)
        self.assertFalse(result.ok)
        self.assertEqual(result.tool_count, 0)
        self.assertIn("refused", result.error)
        for row in (self.reloaded(), self.server):
            self.assertEqual(row.status, "error")
            self.assertEqual(row.last_error, result.error)

    def test_a_failed_test_does_not_raise_for_any_failure(self):
        for error in (OSError("x"), RuntimeError("y"), ExceptionGroup("z", [OSError("w")])):
            with self.subTest(type(error).__name__):
                self.factory.fail_open(error)
                result = new_hub(self, self.factory).refresh(self.server)
                self.assertEqual((result.ok, result.tool_count), (False, 0))
                self.assertTrue(result.error)

    def test_a_test_after_a_failure_brings_the_tools_back(self):
        hub = new_hub(self, self.factory)
        self.assertTrue(hub.refresh(self.server).ok)
        self.factory.fail_open(OSError("went away"))
        self.assertFalse(hub.refresh(self.server).ok)
        self.assertEqual(self.reloaded().status, "error")
        self.assertTrue(hub.refresh(self.server).ok)
        row = self.reloaded()
        self.assertEqual((row.status, row.last_error), ("ok", ""))
        self.assertEqual(len(server_tools(row)), 2)

    def test_a_test_reconnects_when_the_open_session_died(self):
        hub = new_hub(self, self.factory)
        self.factory.die_on("echo")
        self.assertTrue(hub.refresh(self.server).ok)
        with self.assertRaises(hub_module.McpError):
            self.use(hub)
        self.factory.handlers.clear()
        self.assertTrue(hub.refresh(self.server).ok)  # the server is back: Test must work

    def test_a_test_reports_a_missing_command_by_name(self):
        missing = make_mcp_server("ghost", "Ghost", transport="stdio", url="", status="unknown",
                                  command="qx-no-such-program-anywhere")
        result = new_hub(self, self.factory).refresh(missing)
        self.assertFalse(result.ok)
        self.assertIn("qx-no-such-program-anywhere", result.error)
        self.assertEqual(self.factory.attempts, [])


class GetHubTests(TestCase):
    def test_there_is_one_process_wide_hub(self):
        first = hub_module.get_hub()
        self.assertIsInstance(first, McpHub)
        self.assertIs(hub_module.get_hub(), first)


class RefreshLimitsTests(LifecycleCase):
    """What the model reads about a tool is bounded and checked once, when it is stored."""

    def refresh(self, tools, **mcp_settings):
        self.factory.tools[:] = tools
        with override_settings(AGENT={"MCP": mcp_settings}):
            return new_hub(self, self.factory).refresh(self.server)

    def test_the_limits_have_settings(self):
        from agent.conf import agent_conf

        self.assertGreaterEqual(agent_conf.MCP["max_description_chars"], 1000)
        self.assertLessEqual(agent_conf.MCP["max_description_chars"], 2000)
        self.assertGreater(agent_conf.MCP["max_tools_per_server"], 0)

    def test_a_description_is_cut_to_the_limit_before_it_is_stored(self):
        result = self.refresh([tool_info("echo", "Z" * 5000)], max_description_chars=300)
        self.assertTrue(result.ok)
        self.assertEqual(len(self.reloaded().tools_cache[0]["description"]), 300)

    def test_tools_beyond_the_limit_are_left_out_and_the_test_says_so(self):
        result = self.refresh([tool_info(f"t{i}") for i in range(7)], max_tools_per_server=3)
        self.assertTrue(result.ok)
        self.assertEqual(result.tool_count, 3)
        row = self.reloaded()
        self.assertEqual([item["name"] for item in row.tools_cache], ["t0", "t1", "t2"])
        self.assertEqual(row.status, "ok")
        for note in (result.error, row.last_error):
            self.assertIn("4 of 7", note)

    def test_a_listing_within_the_limits_has_no_note(self):
        result = self.refresh([tool_info("a"), tool_info("b")], max_tools_per_server=2)
        self.assertEqual((result.error, self.reloaded().last_error), ("", ""))

    def test_the_usable_schema_is_stored_and_not_checked_again_when_the_catalogue_is_built(self):
        bad = {"type": "object", "properties": {"a": {"type": "bogus"}}}
        self.refresh([tool_info("bad", "x", bad), tool_info("good", "y")])
        cache = {item["name"]: item for item in self.reloaded().tools_cache}
        self.assertEqual(cache["bad"]["input_schema"], {"type": "object"})
        self.assertEqual(cache["good"]["input_schema"], tool_info("good").input_schema)
        with mock.patch("agent.mcp.adapter.usable_schema") as check:
            tools = server_tools(self.reloaded())
        check.assert_not_called()
        self.assertEqual(len(tools), 2)

    def test_the_catalogue_bounds_an_older_unchecked_cache_too(self):
        self.server.tools_cache = [tool_info(f"t{i}", "Z" * 5000).to_json() for i in range(7)]
        with override_settings(AGENT={"MCP": {"max_tools_per_server": 3,
                                              "max_description_chars": 200}}):
            tools = server_tools(self.server)
        self.assertEqual(len(tools), 3)
        self.assertLessEqual(len(tools[0].description), len("[Files] ") + 200)
