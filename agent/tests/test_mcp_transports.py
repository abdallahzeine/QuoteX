"""stdio and streamable HTTP connection parameters (SPEC 9.1, 9.4, 14).

``resolve_command`` is tested through its ``which`` seam. ``server_params`` uses the real
``shutil.which`` against a throw-away program on a patched ``PATH``, and real encrypted rows.
Secrets are asserted exactly: the child's environment must equal the SDK's default
environment plus the server's own variables, nothing else.
"""

import itertools
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase
from mcp.client.stdio import get_default_environment

from agent.mcp import transports
from agent.mcp.transports import (CREATE_NO_WINDOW, HttpParams, StdioParams, TransportError,
                                  resolve_command, server_params)
from agent.security import crypto
from agent.tests.mcp_support import make_mcp_server


def same_file(first: str, second: str) -> bool:
    return os.path.normcase(os.path.realpath(first)) == os.path.normcase(os.path.realpath(second))


class ResolveCommandTests(SimpleTestCase):
    def test_the_path_which_found_is_returned(self):
        asked = []

        def which(command):
            asked.append(command)
            return r"C:\tools\node\npx.cmd"

        self.assertEqual(resolve_command("npx", which=which), r"C:\tools\node\npx.cmd")
        self.assertEqual(asked, ["npx"])

    def test_the_command_is_looked_up_whole_never_split_or_run_through_a_shell(self):
        asked = []
        resolve_command("npx -y @scope/pkg && calc", which=lambda c: asked.append(c) or "x")
        self.assertEqual(asked, ["npx -y @scope/pkg && calc"])

    def test_a_missing_program_is_reported_by_name(self):
        for program in ("npx", "uvx", "my-mcp-server"):
            with self.subTest(program):
                with self.assertRaises(TransportError) as raised:
                    resolve_command(program, which=lambda command: None)
                self.assertIn(program, str(raised.exception))
                self.assertIn("not found", str(raised.exception))

    def test_a_missing_npx_points_at_node(self):
        with self.assertRaises(TransportError) as raised:
            resolve_command("npx", which=lambda command: None)
        self.assertIn("Node.js", str(raised.exception))

    def test_an_empty_command_is_refused(self):
        for command in ("", "   "):
            with self.subTest(command=command):
                with self.assertRaises(TransportError):
                    resolve_command(command, which=lambda c: "x")

    def test_the_interpreter_may_start_a_server_when_not_frozen(self):
        self.assertFalse(getattr(sys, "frozen", False))
        self.assertEqual(resolve_command(sys.executable, which=lambda command: command),
                         sys.executable)

    def test_the_frozen_executable_never_starts_a_server(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            for command, which in [(sys.executable, lambda c: c),
                                   ("python", lambda c: sys.executable)]:
                with self.subTest(command=command):
                    with self.assertRaises(TransportError) as raised:
                        resolve_command(command, which=which)
                    self.assertTrue(str(raised.exception))  # says why

    def test_a_frozen_build_still_resolves_other_programs(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(resolve_command("npx", which=lambda c: r"C:\node\npx.cmd"),
                             r"C:\node\npx.cmd")


class FakeProgram:
    """A program named ``qx-fake-tool`` in a temporary directory that is the only ``PATH``."""

    NAME = "qx-fake-tool"

    def __init__(self, testcase):
        directory = tempfile.TemporaryDirectory()
        testcase.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        filename = self.NAME + (".cmd" if sys.platform == "win32" else "")
        self.path = self.directory / filename
        self.path.write_text("@echo off\r\n" if sys.platform == "win32" else "#!/bin/sh\n")
        self.path.chmod(self.path.stat().st_mode | stat.S_IXUSR)
        patcher = mock.patch.dict(os.environ, {"PATH": str(self.directory)})
        patcher.start()
        testcase.addCleanup(patcher.stop)


class StdioParamsTests(TestCase):
    slugs = itertools.count(1)

    def row(self, **fields):
        fields.setdefault("command", FakeProgram.NAME)
        return make_mcp_server(f"local{next(self.slugs)}", transport="stdio", url="",
                               status="unknown", **fields)

    def test_the_command_is_resolved_to_an_absolute_path(self):
        program = FakeProgram(self)
        params = server_params(self.row(args=["-y", "@scope/pkg", "--flag"]))
        self.assertIsInstance(params, StdioParams)
        self.assertTrue(os.path.isabs(params.command))
        self.assertTrue(same_file(params.command, str(program.path)), params.command)
        self.assertEqual(params.args, ("-y", "@scope/pkg", "--flag"))

    def test_a_missing_program_is_reported_by_name(self):
        FakeProgram(self)
        with self.assertRaises(TransportError) as raised:
            server_params(self.row(command="uvx"))
        self.assertIn("uvx", str(raised.exception))
        self.assertIn("not found", str(raised.exception))

    def test_a_missing_npx_points_at_node(self):
        FakeProgram(self)
        with self.assertRaises(TransportError) as raised:
            server_params(self.row(command="npx"))
        self.assertIn("Node.js", str(raised.exception))

    def test_a_shell_line_is_not_a_program(self):
        FakeProgram(self)
        for line in ("qx-fake-tool && calc", "qx-fake-tool; rm -rf /", "qx-fake-tool | more",
                     "$(whoami)", "qx-fake-tool > out.txt"):
            with self.subTest(line):
                with self.assertRaises(TransportError):
                    server_params(self.row(command=line))

    def test_a_server_without_a_command_is_refused(self):
        FakeProgram(self)
        with self.assertRaises(TransportError):
            server_params(self.row(command=""))

    def test_no_console_window_is_requested(self):
        FakeProgram(self)
        params = server_params(self.row())
        self.assertEqual(params.creationflags, CREATE_NO_WINDOW)
        if sys.platform == "win32":
            self.assertEqual(params.creationflags, subprocess.CREATE_NO_WINDOW)
            self.assertEqual(params.creationflags, 0x08000000)

    def test_without_variables_the_environment_is_the_sdk_default(self):
        FakeProgram(self)
        self.assertEqual(dict(server_params(self.row()).env), get_default_environment())

    def test_the_environment_is_the_servers_variables_over_the_sdk_default_and_nothing_else(self):
        FakeProgram(self)
        self.assertIn(crypto.KEY_ENV, os.environ, "the test run sets the key (tests/__init__)")
        leaks = {"QX_DOTENV_SENTINEL": "leak-1", "BASE_URL": "http://leak.example/v1",
                 "API_KEY": "sk-leak-2", "MODEL_ID": "leak-model", "SECRET_KEY": "leak-3"}
        own = {"GITHUB_TOKEN": "ghp-own-value-123", "LANG": "xx_XX", "PATH": r"C:\only\this"}
        with mock.patch.dict(os.environ, leaks):
            env = dict(server_params(self.row(env=own)).env)
            expected = {**get_default_environment(), **own}
        self.assertEqual(env, expected)
        self.assertNotIn(crypto.KEY_ENV, env)
        for name, value in leaks.items():
            self.assertNotIn(name, env)
            self.assertNotIn(value, env.values())
        self.assertEqual(env["PATH"], r"C:\only\this")  # the server's value wins

    def test_the_environment_values_are_decrypted_text(self):
        FakeProgram(self)
        row = self.row(env={"TOKEN": "abcd-efgh-1234"})
        self.assertNotIn("abcd-efgh-1234", row.encrypted_env)
        self.assertEqual(server_params(row).env["TOKEN"], "abcd-efgh-1234")

    def test_an_environment_that_cannot_be_decrypted_is_reported_not_ignored(self):
        FakeProgram(self)
        row = self.row()
        row.encrypted_env = "not-a-fernet-token"
        with self.assertRaises(crypto.DecryptionError):
            server_params(row)


class HttpParamsTests(TestCase):
    slugs = itertools.count(1)

    def row(self, url="https://mcp.example.com/mcp", **fields):
        return make_mcp_server(f"remote{next(self.slugs)}", url=url, status="unknown", **fields)

    def test_url_decrypted_headers_and_timeout(self):
        row = self.row(headers={"Authorization": "Bearer abc-123-def", "X-Team": "ops"},
                       timeout_s=15)
        self.assertNotIn("abc-123-def", row.encrypted_headers)
        params = server_params(row)
        self.assertIsInstance(params, HttpParams)
        self.assertEqual(params.url, "https://mcp.example.com/mcp")
        self.assertEqual(dict(params.headers), {"Authorization": "Bearer abc-123-def",
                                                "X-Team": "ops"})
        self.assertEqual(params.timeout_s, 15)

    def test_no_headers_means_an_empty_mapping(self):
        self.assertEqual(dict(server_params(self.row()).headers), {})

    def test_private_loopback_and_plain_http_hosts_are_allowed(self):
        for url in ("http://127.0.0.1:8000/mcp", "http://localhost:3000/mcp", "http://[::1]:8000/mcp",
                    "http://192.168.1.20/mcp", "http://10.0.0.5:9000/mcp", "http://mcp.internal/mcp",
                    "http://example.com/mcp", "https://example.com:8443/mcp"):
            with self.subTest(url):
                self.assertEqual(server_params(self.row(url)).url, url)

    def test_a_row_without_a_usable_url_is_refused(self):
        for url in ("", "file:///etc/passwd", "ftp://example.com/mcp", "not a url", "//host/mcp"):
            with self.subTest(url):
                with self.assertRaises(TransportError):
                    server_params(self.row(url))

    def test_headers_that_cannot_be_decrypted_are_reported_not_ignored(self):
        row = self.row()
        row.encrypted_headers = "not-a-fernet-token"
        with self.assertRaises(crypto.DecryptionError):
            server_params(row)

    def test_module_constant_matches_the_platform(self):
        self.assertEqual(transports.CREATE_NO_WINDOW, getattr(subprocess, "CREATE_NO_WINDOW", 0))

