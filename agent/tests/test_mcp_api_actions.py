"""``/api/agent/mcp-servers/`` actions (SPEC 9.1, 9.2, 12): "Test", session lifecycle, catalogue.

Real views, real hub, in-process fake session (``McpApiCase``). Saving a server never
connects; "Test" does; editing, disabling or deleting closes the session.
"""

import json

from django.test import TestCase

from agent.models import McpServer
from agent.tests.mcp_support import McpApiCase

HEADERS = {"Authorization": "Bearer hdr-secret-9876", "X-Team": "ops-team-42"}


class TestActionTests(McpApiCase, TestCase):
    """POST mcp-servers/<id>/test/ connects, lists, caches and reports."""

    def test_a_successful_test_reports_the_count_and_caches_the_tools(self):
        pk = self.create(headers=HEADERS)["id"]
        response = self.req("post", f"mcp-servers/{pk}/test/", {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "tool_count": 2, "error": ""})
        row = McpServer.objects.get(pk=pk)
        self.assertEqual((row.status, row.last_error), ("ok", ""))
        self.assertEqual([item["name"] for item in row.tools_cache], ["echo", "lookup"])
        self.assertIsNotNone(row.tools_fetched_at)
        shown = self.req("get", f"mcp-servers/{pk}/").json()
        self.assertEqual(shown["status"], "ok")
        self.assertEqual([item["name"] for item in shown["tools_cache"]], ["echo", "lookup"])
        (params,) = self.factory.attempts
        self.assertEqual(dict(params.headers), HEADERS)  # connected with the decrypted headers

    def test_a_failed_test_is_a_200_with_the_error(self):
        pk = self.create()["id"]
        self.factory.fail_open(ConnectionRefusedError("Connection refused by 127.0.0.1:9"))
        response = self.req("post", f"mcp-servers/{pk}/test/", {})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body["ok"], body["tool_count"]), (False, 0))
        self.assertIn("refused", body["error"])
        row = McpServer.objects.get(pk=pk)
        self.assertEqual((row.status, row.last_error), ("error", body["error"]))

    def test_a_test_never_shows_a_secret_even_when_the_error_contains_it(self):
        pk = self.create(env={"TOKEN": "opaque-private-12345"},
                         headers={"X-Key": "opaque-header-67890"})["id"]
        self.factory.fail_open(RuntimeError("rejected opaque-private-12345 / opaque-header-67890"))
        response = self.req("post", f"mcp-servers/{pk}/test/", {})
        row = McpServer.objects.get(pk=pk)
        for text in (json.dumps(response.json()), row.last_error,
                     json.dumps(self.req("get", f"mcp-servers/{pk}/").json())):
            self.assertNotIn("opaque-private-12345", text)
            self.assertNotIn("opaque-header-67890", text)

    def test_a_missing_command_is_reported_by_name(self):
        pk = self.create(transport="stdio", command="qx-no-such-program-anywhere", url="")["id"]
        body = self.req("post", f"mcp-servers/{pk}/test/", {}).json()
        self.assertFalse(body["ok"])
        self.assertIn("qx-no-such-program-anywhere", body["error"])
        self.assertEqual(self.factory.attempts, [])

    def test_a_second_test_after_a_failure_recovers_the_server(self):
        pk = self.create()["id"]
        self.factory.fail_open(OSError("down"))
        self.assertFalse(self.req("post", f"mcp-servers/{pk}/test/", {}).json()["ok"])
        self.assertTrue(self.req("post", f"mcp-servers/{pk}/test/", {}).json()["ok"])
        self.assertEqual(McpServer.objects.get(pk=pk).status, "ok")


class LifecycleTests(McpApiCase, TestCase):
    """Saving never connects; editing, disabling and deleting close the session."""

    def open_session(self, pk):
        self.assertTrue(self.req("post", f"mcp-servers/{pk}/test/", {}).json()["ok"])
        self.assertEqual((self.factory.opened, self.factory.closed), (1, 0))

    def test_saving_a_server_does_not_connect_to_it(self):
        pk = self.create(transport="stdio", command="npx", url="")["id"]
        self.req("patch", f"mcp-servers/{pk}/", {"approval": "auto"})
        self.req("patch", f"mcp-servers/{pk}/", {"timeout_s": 5})
        self.assertEqual(self.factory.attempts, [])

    def test_editing_a_server_closes_its_session(self):
        pk = self.create()["id"]
        self.open_session(pk)
        response = self.req("patch", f"mcp-servers/{pk}/", {"url": "http://127.0.0.1:9/v2"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.factory.closed, 1)

    def test_disabling_a_server_closes_its_session(self):
        pk = self.create()["id"]
        self.open_session(pk)
        self.req("patch", f"mcp-servers/{pk}/", {"enabled": False})
        self.assertEqual(self.factory.closed, 1)

    def test_deleting_a_server_closes_its_session_and_removes_the_row(self):
        pk = self.create()["id"]
        self.open_session(pk)
        self.assertEqual(self.req("delete", f"mcp-servers/{pk}/").status_code, 204)
        self.assertEqual(self.factory.closed, 1)
        self.assertFalse(McpServer.objects.filter(pk=pk).exists())

    def test_editing_another_server_leaves_the_session_alone(self):
        first = self.create()["id"]
        second = self.create(name="Notes", slug="notes")["id"]
        self.open_session(first)
        self.req("patch", f"mcp-servers/{second}/", {"approval": "auto"})
        self.assertEqual(self.factory.closed, 0)

    def test_a_refused_edit_keeps_the_session(self):
        pk = self.create()["id"]
        self.open_session(pk)
        response = self.req("patch", f"mcp-servers/{pk}/", {"timeout_s": 0})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.factory.closed, 0)


class ToolsEndpointTests(McpApiCase, TestCase):
    """The settings page's catalogue lists MCP tools once a test has cached them."""

    def entries(self):
        return {entry["name"]: entry for entry in self.req("get", "tools/").json()}

    def tested_server(self, **overrides) -> McpServer:
        pk = self.create(**overrides)["id"]
        self.assertTrue(self.req("post", f"mcp-servers/{pk}/test/", {}).json()["ok"])
        return McpServer.objects.get(pk=pk)

    def test_tested_tools_are_listed_with_source_risk_and_description(self):
        self.tested_server()
        entry = self.entries()["mcp__files__echo"]
        self.assertEqual((entry["source"], entry["risk"], entry["available"], entry["policy"]),
                         ("mcp:files", "external", True, None))
        self.assertEqual(entry["description"], "[Files] Echo the text.")

    def test_before_a_test_there_are_no_tools(self):
        self.create()
        self.assertFalse([name for name in self.entries() if name.startswith("mcp__")])

    def test_a_disabled_server_lists_its_tools_as_unavailable(self):
        server = self.tested_server()
        McpServer.objects.filter(pk=server.pk).update(enabled=False)
        self.assertFalse(self.entries()["mcp__files__echo"]["available"])

    def test_a_server_whose_test_failed_lists_its_tools_as_unavailable(self):
        server = self.tested_server()
        self.factory.fail_open(OSError("down"))
        self.assertFalse(self.hub.refresh(server).ok)
        self.assertFalse(self.entries()["mcp__files__echo"]["available"])

    def test_a_deny_policy_on_an_mcp_tool_is_applied(self):
        self.tested_server()
        response = self.req("put", "tools/policy/",
                            [{"tool_name": "mcp__files__echo", "rule": "deny"}])
        self.assertEqual(response.status_code, 200)
        entry = self.entries()["mcp__files__echo"]
        self.assertEqual((entry["policy"], entry["available"]), ("deny", False))


class EditKeepsTestResultTests(McpApiCase, TestCase):
    """Only a connection setting invalidates the last test result and the session."""

    def setUp(self):
        super().setUp()
        self.connect_server()

    def connect_server(self, slug="files"):
        self.pk = self.create(slug=slug, name=slug.title(),
                              headers={"Authorization": "Bearer abc-123-def"})["id"]
        self.assertTrue(self.req("post", f"mcp-servers/{self.pk}/test/", {}).json()["ok"])
        self.factory.exited.clear()

    def patch(self, **body):
        response = self.req("patch", f"mcp-servers/{self.pk}/", body)
        self.assertEqual(response.status_code, 200, response.content)
        return McpServer.objects.get(pk=self.pk)

    def assert_kept(self, row):
        self.assertEqual(row.status, "ok")
        self.assertEqual([tool["name"] for tool in row.tools_cache], ["echo", "lookup"])
        self.assertIsNotNone(row.tools_fetched_at)
        self.assertEqual(self.factory.closed, 0)

    def assert_reset(self, row):
        self.assertEqual((row.status, row.tools_cache, row.last_error), ("unknown", [], ""))
        self.assertIsNone(row.tools_fetched_at)
        self.assertEqual(self.factory.closed, 1)

    def test_approval_disabled_tools_and_name_keep_the_cache_status_and_session(self):
        self.assert_kept(self.patch(approval="auto"))
        self.assert_kept(self.patch(disabled_tools=["echo"]))
        self.assert_kept(self.patch(name="Renamed"))

    def test_enabling_keeps_the_cache_and_status(self):
        self.patch(enabled=False)
        row = self.patch(enabled=True)
        self.assertEqual((row.status, len(row.tools_cache)), ("ok", 2))

    def test_disabling_keeps_the_cache_but_closes_the_session(self):
        row = self.patch(enabled=False)
        self.assertEqual((row.status, len(row.tools_cache)), ("ok", 2))
        self.assertEqual(self.factory.closed, 1)

    def test_each_connection_field_resets_the_result_and_closes_the_session(self):
        for number, body in enumerate(({"url": "http://127.0.0.1:9/v2"}, {"timeout_s": 5},
                     {"headers": {"Authorization": "Bearer other-999"}}, {"env": {"A_KEY": "xyz"}},
                     {"transport": "stdio", "command": "npx"})):
            with self.subTest(body=body):
                self.connect_server(f"fresh{number}")
                self.assert_reset(self.patch(**body))

    def test_the_same_values_again_change_nothing(self):
        self.assert_kept(self.patch(url="http://127.0.0.1:9/mcp", timeout_s=60))
        self.assert_kept(self.patch(headers={"Authorization": "Bearer abc-123-def"}))
