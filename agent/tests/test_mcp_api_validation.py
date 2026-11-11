"""``/api/agent/mcp-servers/`` input validation (SPEC 9.1, 12, 14).

Transport fields, slug and name uniqueness, URL rules (private and loopback hosts allowed,
credentials in the URL refused), numeric bounds, and a command that is a program, not a shell
line. A refused request never creates or changes a row and never answers 5xx.
"""

import itertools

from django.test import TestCase

from agent.models import McpServer
from agent.tests.mcp_support import McpApiCase

SHELL_LINES = ["npx && calc", "npx; calc", "npx | tee out", "npx > out.txt", "npx < in.txt",
               "echo `id`", "$(id)", "npx\ncalc", "cmd /c calc & dir", "npx || calc"]
PROGRAMS = ["npx", "uvx", "python", "/usr/local/bin/my-server", "./bin/server",
            r"C:\Program Files\nodejs\npx.cmd", r"C:\Program Files (x86)\nodejs\npx.cmd"]


class ValidationCase(McpApiCase, TestCase):
    numbers = itertools.count(1)

    def fresh(self, **overrides) -> dict:
        """A payload with a slug and name nobody has used yet in this test."""
        number = next(self.numbers)
        body = self.payload(name=f"Server {number}", slug=f"server-{number}")
        body.update(overrides)
        return body

    def post(self, **overrides):
        return self.req("post", "mcp-servers/", self.fresh(**overrides))

    def assert_refused(self, response, field=None):
        self.assertEqual(response.status_code, 400, response.content)
        if field:
            self.assertIn(field, response.json())


class TransportFieldTests(ValidationCase):
    def test_stdio_needs_a_command(self):
        for extra in ({}, {"command": ""}, {"command": "   "}):
            with self.subTest(extra):
                self.assert_refused(self.post(transport="stdio", url="", **extra), "command")
        self.assertEqual(self.post(transport="stdio", url="", command="npx",
                                   args=["-y", "@scope/pkg"]).status_code, 201)

    def test_streamable_http_needs_a_url(self):
        for extra in ({"url": ""}, {"url": "   "}):
            with self.subTest(extra):
                self.assert_refused(self.post(**extra), "url")

    def test_an_unknown_transport_is_refused(self):
        self.assert_refused(self.post(transport="sse"), "transport")
        self.assert_refused(self.post(transport=""), "transport")

    def test_args_must_be_a_list(self):
        for args in ("-y pkg", {"a": 1}, 5):
            with self.subTest(args=args):
                self.assert_refused(self.post(transport="stdio", command="npx", url="",
                                              args=args), "args")

    def test_env_and_headers_must_be_objects_of_text(self):
        for field in ("env", "headers"):
            for value in (["A=1"], "A=1", {"A": {"nested": 1}}):
                with self.subTest(field=field, value=value):
                    self.assert_refused(self.post(**{field: value}))

    def test_other_fields_are_rejected_as_unknown_or_read_only(self):
        for field, value in [("status", "ok"), ("last_error", "x"), ("tools_cache", [{"name": "a"}]),
                             ("tools_fetched_at", "2026-01-01T00:00:00Z"), ("encrypted_env", "x"),
                             ("id", 99), ("bogus", 1)]:
            with self.subTest(field):
                self.assert_refused(self.post(**{field: value}), field)

    def test_nothing_is_stored_for_a_refused_request(self):
        self.post(transport="stdio", url="")
        self.post(transport="bogus")
        self.assertEqual(McpServer.objects.count(), 0)


class UrlTests(ValidationCase):
    def test_private_loopback_and_plain_http_urls_are_accepted(self):
        for url in ("http://127.0.0.1:8000/mcp", "http://localhost:3000/mcp", "http://[::1]:8000/mcp",
                    "http://192.168.1.20/mcp", "http://10.0.0.5:9000/mcp", "https://mcp.example.com/mcp",
                    "http://mcp.internal/mcp"):
            with self.subTest(url):
                self.assertEqual(self.post(url=url).status_code, 201)

    def test_credentials_in_the_url_are_refused_and_never_echoed(self):
        for url in ("http://user:hunter2-secret@127.0.0.1/mcp", "https://token-abc123@example.com/mcp",
                    "https://example.com/mcp?api_key=hunter2-secret"):
            with self.subTest(url):
                response = self.post(url=url)
                self.assert_refused(response, "url")
                self.assertNotIn("hunter2-secret", str(response.json()))
                self.assertNotIn("token-abc123", str(response.json()))

    def test_only_http_and_https_with_a_host_are_accepted(self):
        for url in ("ftp://example.com/mcp", "file:///etc/passwd", "javascript:alert(1)",
                    "example.com/mcp", "http://", "//example.com/mcp", "not a url"):
            with self.subTest(url):
                self.assert_refused(self.post(url=url), "url")

    def test_a_malformed_port_is_a_validation_error_not_a_crash(self):
        for url in ("http://127.0.0.1:99999/mcp", "http://127.0.0.1:abc/mcp", "http://[::1/mcp"):
            with self.subTest(url):
                self.assert_refused(self.post(url=url), "url")

    def test_the_rules_apply_when_editing_too(self):
        pk = self.post().json()["id"]
        for url in ("http://user:pw-secret-1@127.0.0.1/mcp", "ftp://x/mcp"):
            with self.subTest(url):
                self.assert_refused(self.req("patch", f"mcp-servers/{pk}/", {"url": url}), "url")
        self.assertEqual(self.req("patch", f"mcp-servers/{pk}/",
                                  {"url": "http://10.1.2.3:8080/mcp"}).status_code, 200)

    def test_switching_to_http_without_a_url_is_refused(self):
        pk = self.post(transport="stdio", command="npx", url="").json()["id"]
        self.assert_refused(self.req("patch", f"mcp-servers/{pk}/",
                                     {"transport": "streamable_http"}), "url")


class NameAndNumberTests(ValidationCase):
    def test_a_slug_is_unique(self):
        self.assertEqual(self.req("post", "mcp-servers/", self.payload()).status_code, 201)
        self.assert_refused(self.req("post", "mcp-servers/", self.payload(name="Other")), "slug")
        self.assertEqual(McpServer.objects.count(), 1)

    def test_a_name_is_unique(self):
        self.assertEqual(self.req("post", "mcp-servers/", self.payload()).status_code, 201)
        self.assert_refused(self.req("post", "mcp-servers/", self.payload(slug="other")), "name")

    def test_a_slug_that_cannot_be_part_of_a_tool_name_is_refused(self):
        for slug in ("Has Space", "under_score!", "emoji-\U0001f600", "", "x" * 41, "a/b"):
            with self.subTest(slug):
                self.assert_refused(self.post(slug=slug), "slug")

    def test_a_slug_with_letters_digits_and_hyphens_is_accepted(self):
        for slug in ("files", "my-server-2", "x" * 40):
            with self.subTest(slug):
                self.assertEqual(self.post(slug=slug).status_code, 201)

    def test_timeout_is_bounded(self):
        for value in (0, -1, 3601, "abc", None, 1.5):
            with self.subTest(value):
                self.assert_refused(self.post(timeout_s=value), "timeout_s")
        for value in (1, 60, 3600):
            with self.subTest(value):
                self.assertEqual(self.post(timeout_s=value).json()["timeout_s"], value)

    def test_approval_is_ask_or_auto(self):
        self.assert_refused(self.post(approval="always"), "approval")
        self.assertEqual(self.post(approval="auto").json()["approval"], "auto")
        self.assertEqual(self.post().json()["approval"], "ask")  # the default (SPEC 9.1)

    def test_disabled_tools_is_a_list_of_names(self):
        self.assert_refused(self.post(disabled_tools="echo"), "disabled_tools")
        self.assertEqual(self.post(disabled_tools=["echo", "get.item"]).json()["disabled_tools"],
                         ["echo", "get.item"])


class CommandTests(ValidationCase):
    """The command runs without a shell (SPEC 14): a program, never a shell line."""

    def test_a_shell_line_is_refused_on_create(self):
        for line in SHELL_LINES:
            with self.subTest(line):
                self.assert_refused(self.post(transport="stdio", url="", command=line), "command")
        self.assertEqual(McpServer.objects.count(), 0)

    def test_a_shell_line_is_refused_on_edit_and_the_row_is_unchanged(self):
        pk = self.post(transport="stdio", url="", command="npx").json()["id"]
        for line in SHELL_LINES:
            with self.subTest(line):
                self.assert_refused(self.req("patch", f"mcp-servers/{pk}/", {"command": line}),
                                    "command")
        self.assertEqual(McpServer.objects.get(pk=pk).command, "npx")

    def test_ordinary_program_names_and_paths_are_accepted(self):
        for command in PROGRAMS:
            with self.subTest(command):
                response = self.post(transport="stdio", url="", command=command)
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(response.json()["command"], command)

    def test_arguments_may_hold_what_the_command_may_not(self):
        response = self.post(transport="stdio", url="", command="npx",
                             args=["-y", "@scope/pkg", "--flag=a b", "x && y"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["args"], ["-y", "@scope/pkg", "--flag=a b", "x && y"])


class SlugCollisionTests(ValidationCase):
    """Two slugs that give the same tool names, or a slug that can be mistaken for a tool
    name part, are refused."""

    def test_a_slug_that_collides_with_another_after_sanitising_is_refused(self):
        self.assertEqual(self.post(slug="a-b").status_code, 201)
        for slug in ("a_b", "A-B", "A_b"):
            with self.subTest(slug):
                self.assert_refused(self.post(slug=slug), "slug")
        self.assertEqual(self.post(slug="Files").status_code, 201)
        self.assert_refused(self.post(slug="files"), "slug")

    def test_a_slug_with_a_double_underscore_is_refused(self):
        for slug in ("a__b", "__a", "a__"):
            with self.subTest(slug):
                self.assert_refused(self.post(slug=slug), "slug")

    def test_an_edit_may_keep_its_own_slug_but_not_take_a_colliding_one(self):
        first = self.post(slug="a-b").json()["id"]
        second = self.post(slug="other").json()["id"]
        self.assertEqual(self.req("patch", f"mcp-servers/{first}/", {"slug": "a-b"}).status_code, 200)
        self.assertEqual(self.req("patch", f"mcp-servers/{first}/", {"slug": "a_b"}).status_code, 200)
        self.assert_refused(self.req("patch", f"mcp-servers/{second}/", {"slug": "a-b"}), "slug")
        self.assert_refused(self.req("patch", f"mcp-servers/{second}/", {"slug": "x__y"}), "slug")
