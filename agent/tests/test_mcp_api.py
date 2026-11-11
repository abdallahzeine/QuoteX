"""``/api/agent/mcp-servers/`` (SPEC 9.1, 12, 14): access, secrets, "Test", lifecycle.

The views run against the real hub over an in-process fake session (``McpApiCase``).
``AccessAndSecretsTests`` repeats behaviour phase 3 already delivered (staff-only writes,
write-only secrets) with the real hub behind the views, so a hub that breaks them is caught.
"""

import json

from django.test import TestCase

from agent.models import McpServer
from agent.security import crypto
from agent.tests.mcp_support import McpApiCase, make_mcp_server

ENV = {"GITHUB_TOKEN": "ghp_abcdef0123456789", "SHORT": "abcd", "LANG": "en_US.UTF-8"}
HEADERS = {"Authorization": "Bearer hdr-secret-9876", "X-Team": "ops-team-42"}


class AccessAndSecretsTests(McpApiCase, TestCase):
    def test_any_user_reads_only_staff_write(self):
        row = make_mcp_server("files", "Files")
        self.as_user()
        self.assertEqual(self.req("get", "mcp-servers/").status_code, 200)
        self.assertEqual(self.req("get", f"mcp-servers/{row.pk}/").status_code, 200)
        for method, path, data in [("post", "mcp-servers/", self.payload(slug="x", name="X")),
                                   ("patch", f"mcp-servers/{row.pk}/", {"enabled": False}),
                                   ("delete", f"mcp-servers/{row.pk}/", None),
                                   ("post", f"mcp-servers/{row.pk}/test/", {})]:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.req(method, path, data).status_code, 403)
        self.assertEqual(self.factory.attempts, [])
        self.assertTrue(McpServer.objects.filter(pk=row.pk, enabled=True).exists())

    def test_anonymous_requests_are_refused(self):
        row = make_mcp_server("files", "Files")
        self.as_anonymous()
        for method, path in [("get", "mcp-servers/"), ("get", f"mcp-servers/{row.pk}/"),
                             ("post", f"mcp-servers/{row.pk}/test/")]:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.req(method, path, {}).status_code, 403)

    def test_defaults_of_a_new_server(self):
        body = self.create()
        self.assertEqual((body["approval"], body["timeout_s"], body["enabled"], body["status"]),
                         ("ask", 60, True, "unknown"))
        self.assertEqual((body["tools_cache"], body["last_error"], body["tools_fetched_at"]),
                         ([], "", None))

    def test_secrets_are_write_only_hinted_and_stored_encrypted(self):
        body = self.create(transport="stdio", command="npx", url="", env=ENV, headers=HEADERS)
        row = McpServer.objects.get(pk=body["id"])
        self.assertEqual(crypto.decrypt_json(row.encrypted_env), ENV)
        self.assertEqual(crypto.decrypt_json(row.encrypted_headers), HEADERS)
        plaintext = [ENV["GITHUB_TOKEN"], *HEADERS.values()]  # long enough to be unambiguous
        for value in plaintext:
            self.assertNotIn(value, row.encrypted_env + row.encrypted_headers)
        responses = [body, self.req("get", "mcp-servers/").json(),
                     self.req("get", f"mcp-servers/{row.pk}/").json(),
                     self.req("patch", f"mcp-servers/{row.pk}/", {"name": "Renamed"}).json()]
        for response in responses:
            text = json.dumps(response)
            for value in plaintext:
                self.assertNotIn(value, text)
        shown = responses[2]
        self.assertTrue(shown["has_env"] and shown["has_headers"])
        self.assertNotIn("env", shown)
        self.assertNotIn("headers", shown)
        self.assertEqual(shown["env_hint"], {"GITHUB_TOKEN": "6789", "SHORT": "", "LANG": "TF-8"})
        self.assertEqual(shown["headers_hint"], {"Authorization": "9876", "X-Team": "m-42"})

    def test_a_server_without_secrets_says_so(self):
        body = self.create()
        self.assertFalse(body["has_env"] or body["has_headers"])

    def test_editing_other_fields_keeps_the_secrets(self):
        body = self.create(transport="stdio", command="npx", url="", env=ENV, headers=HEADERS)
        self.assertEqual(self.req("patch", f"mcp-servers/{body['id']}/",
                                  {"approval": "auto", "timeout_s": 30}).status_code, 200)
        row = McpServer.objects.get(pk=body["id"])
        self.assertEqual(crypto.decrypt_json(row.encrypted_env), ENV)
        self.assertEqual(crypto.decrypt_json(row.encrypted_headers), HEADERS)

    def test_an_unknown_server_is_404(self):
        for method, path in [("get", "mcp-servers/999/"), ("patch", "mcp-servers/999/"),
                             ("delete", "mcp-servers/999/"), ("post", "mcp-servers/999/test/")]:
            with self.subTest(method=method):
                self.assertEqual(self.req(method, path, {}).status_code, 404)
