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
