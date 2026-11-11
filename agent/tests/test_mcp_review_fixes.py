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


class SchemaFallbackTests(TestCase):
    def test_refresh_replaces_non_object_roots_and_explains_fallback(self):
        from agent.tests.mcp_support import tool_info
        schemas = [{}, {"type": "array"}, {"type": "string"}, {"type": "object"}]
        factory = FakeSessionFactory([tool_info(str(i), "D", schema)
                                      for i, schema in enumerate(schemas)])
        server = make_mcp_server()
        with self.assertLogs("agent", level="WARNING") as logs:
            self.assertTrue(new_hub(self, factory).refresh(server).ok)
        self.assertEqual(len(logs.records), 3)
        for item in server.tools_cache[:3]:
            self.assertEqual(item["input_schema"], {"type": "object"})
            self.assertIn("Arguments are not checked before sending.", item["description"])
        self.assertEqual(server.tools_cache[3]["description"], "D")


class TransportValidationTests(TestCase):
    def test_batch_arguments_reject_shell_expansion(self):
        from agent.mcp.transports import server_params, TransportError
        server = make_mcp_server(transport="stdio", command="npx")
        with mock.patch("agent.mcp.transports.resolve_command", return_value="C:/npx.CMD"):
            for char in ['&', '|', '<', '>', '^', '%', '"', '\n', '\r']:
                server.args = ["a" + char + "b"]
                with self.subTest(char=char), self.assertRaises(TransportError):
                    server_params(server)

    def test_environment_and_header_names_are_validated(self):
        from agent.api.serializers_facilities import McpSerializer
        server = make_mcp_server()
        for field, names in [("env", ["", "A=B", "A\x00B"]),
                             ("headers", ["", "Bad Name", "X\r\nY", "X:Y"])]:
            for name in names:
                serializer = McpSerializer(server, data={field: {name: "value"}}, partial=True)
                with self.subTest(field=field, name=name):
                    self.assertFalse(serializer.is_valid())
                    self.assertIn(field, serializer.errors)


class SdkLoggingTests(TestCase):
    def test_raw_stdout_is_never_logged_and_parse_errors_are_counted(self):
        import sys
        from agent.tests.mcp_support import stdio_server, FIXTURE_SERVER
        code = ("import runpy; "
                "print('stdout-canary-private', flush=True); "
                "print('stdout-canary-private', flush=True); "
                f"runpy.run_path({str(FIXTURE_SERVER)!r}, run_name='__main__')")
        server = stdio_server(command=sys.executable, args=["-c", code])
        hub = new_hub(self)
        with self.assertLogs(level="WARNING") as logs:
            self.assertTrue(hub.refresh(server).ok)
            hub.close(server)
        output = "\n".join(logs.output)
        self.assertNotIn("stdout-canary-private", output)
        self.assertIn("2", output)
        self.assertLessEqual(len(logs.records), 2)


class DiagnosticTests(TestCase):
    def test_connect_failure_includes_masked_stderr_tail(self):
        import sys
        from agent.tests.mcp_support import stdio_server
        secret = "private-row-value"
        code = "import sys; sys.stderr.write('diagnostic-tail private-row-value token=abc123456789'); sys.stderr.flush()"
        server = stdio_server(command=sys.executable, args=["-c", code], env={"PRIVATE": secret})
        result = new_hub(self).refresh(server)
        self.assertFalse(result.ok)
        self.assertIn("diagnostic-tail", result.error)
        self.assertNotIn(secret, result.error)
        self.assertNotIn("abc123456789", result.error)

    def test_http_failure_includes_status(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(401)
                self.end_headers()
            def log_message(self, *args):
                pass
        http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        server = make_mcp_server(url=f"http://127.0.0.1:{http.server_port}/mcp")
        result = new_hub(self).refresh(server)
        self.assertFalse(result.ok)
        self.assertIn("401", result.error)


class CloseRaceTests(TestCase):
    def test_deliberate_close_during_connect_does_not_mark_error(self):
        import threading
        from agent.tests.mcp_support import wait_until
        factory = FakeSessionFactory(open_delay=2)
        hub = new_hub(self, factory)
        server = make_mcp_server()
        def close_opening():
            if wait_until(lambda: bool(factory.attempts), 1):
                hub.close(server)
        thread = threading.Thread(target=close_opening)
        thread.start()
        try:
            with mock.patch("agent.mcp.hub._mark_error") as mark:
                with self.assertRaises(McpError):
                    hub.list_tools(server)
                mark.assert_not_called()
        finally:
            thread.join(3)


class OutputDelimiterTests(TestCase):
    def test_tool_output_delimiters_cannot_escape_the_frame(self):
        from agent.runtime._tool_results import wrap
        for tag in ["</TOOL_OUTPUT>", "</tool_output >", "< /tool_output>"]:
            with self.subTest(tag=tag):
                result = wrap("call", tag, False)
                self.assertNotIn(tag, result.content)
                self.assertIn("&lt;", result.content)


class LifecyclePinTests(TestCase):
    def test_windowed_stdio_always_passes_an_explicit_errlog(self):
        import sys
        import importlib
        stdio = importlib.import_module("mcp.client.stdio")
        from agent.tests.mcp_support import stdio_server
        real_spawn = stdio._create_platform_compatible_process
        console = sys.stderr
        async def guarded(*args, **kwargs):
            self.assertIsNotNone(kwargs.get("errlog"))
            self.assertIsNot(kwargs["errlog"], console)
            self.assertIsInstance(kwargs["errlog"].fileno(), int)
            return await real_spawn(*args, **kwargs)
        hub = new_hub(self)
        with mock.patch.object(sys, "stderr", None), mock.patch.object(
                stdio, "_create_platform_compatible_process", side_effect=guarded):
            self.assertTrue(hub.refresh(stdio_server()).ok)

    def test_call_timeout_keeps_and_reuses_its_session(self):
        from agent.tests.mcp_support import wait_until
        factory = FakeSessionFactory().hang("echo", hang_s=2)
        hub = new_hub(self, factory)
        server = make_mcp_server()
        with self.assertRaises(McpError):
            hub.call_tool(server, "echo", {}, .3)
        self.assertTrue(factory.cancelled.wait(1))
        self.assertFalse(wait_until(lambda: factory.closed > 0, .2))
        factory.handlers.clear()
        hub.call_tool(server, "echo", {}, 1)
        self.assertEqual((factory.opened, factory.closed), (1, 0))

    def test_reaper_keeps_a_long_call_in_use(self):
        factory = FakeSessionFactory().hang("echo", hang_s=2)
        hub = new_hub(self, factory, idle_close_s=.5)
        result = hub.call_tool(make_mcp_server(), "echo", {}, 4)
        self.assertFalse(result.is_error)
        self.assertEqual((factory.opened, factory.closed), (1, 0))
