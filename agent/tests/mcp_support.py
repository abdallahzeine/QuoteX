"""Phase 7 test support: MCP server rows, an in-process fake session, and hub helpers.

The seam the contract provides is ``McpHub(session_factory=...)``: an async context manager
factory ``(params) -> AsyncContextManager[McpSession]``. ``FakeSessionFactory`` is one::

    factory = FakeSessionFactory(tools=[tool_info("echo")])
    hub = new_hub(self, factory)                  # closed again at cleanup
    patch_hub(self, hub)                          # what ``hub.get_hub()`` returns
    server = make_mcp_server("files", tools=factory.tools)
    factory.on("echo", lambda args: text_result(args["text"]))
    factory.hang("slow")                          # answers "late answer" after ``hang_s`` (5 s)
                                                  # unless cancelled first; ``factory.cancelled``
                                                  # is then set. Finite, so a hub that ignores
                                                  # its timeout fails a test instead of hanging it
    factory.fail_open(OSError("refused"))         # the next connection attempt fails

``factory.sessions`` are the sessions opened, ``factory.exited`` those whose context was
left (closed), ``factory.calls`` every tool call as ``FakeCall``. Rows are made with
``make_mcp_server``; the tool cache is written with ``McpToolInfo.to_json`` as the contract
says. Real stdio tests use ``stdio_server``, which points a row at ``mcp_fixture_server.py``.
"""

import asyncio
import contextlib
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from unittest import mock

from agent.mcp.adapter import McpCallResult, McpToolInfo
from agent.mcp.hub import McpHub
from agent.models import McpServer
from agent.security import crypto

HTTP_URL = "http://127.0.0.1:9/mcp"  # nothing listens here; fake factories never connect
FIXTURE_SERVER = Path(__file__).with_name("mcp_fixture_server.py")
FIXTURE_TOOL_NAMES = {"echo", "add", "lookup_code", "getenv", "pid", "fail", "picture", "slow"}
OBJECT_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}},
                 "required": ["text"]}


# --------------------------------------------------------------------------- rows

def tool_info(name: str, description: str = "", schema: Mapping[str, Any] | None = None):
    return McpToolInfo(name, description, dict(schema) if schema is not None else
                       dict(OBJECT_SCHEMA))


def text_result(*texts: str, is_error: bool = False) -> McpCallResult:
    return McpCallResult(tuple({"type": "text", "text": text} for text in texts), is_error)


def make_mcp_server(slug: str = "files", name: str | None = None, *, tools=(),
                    transport: str = "streamable_http", url: str = HTTP_URL,
                    command: str = "", args=None, env: Mapping[str, str] | None = None,
                    headers: Mapping[str, str] | None = None, approval: str = "ask",
                    status: str = "ok", **fields) -> McpServer:
    """A server row. ``tools`` (McpToolInfo) become its ``tools_cache``; ``env`` and
    ``headers`` are stored encrypted, with hints, as the API stores them."""
    fields.setdefault("tools_cache", [tool.to_json() for tool in tools])
    if env:
        fields.update(encrypted_env=crypto.encrypt_json(dict(env)),
                      env_hints={key: crypto.secret_hint(value) for key, value in env.items()})
    if headers:
        fields.update(encrypted_headers=crypto.encrypt_json(dict(headers)),
                      header_hints={key: crypto.secret_hint(value)
                                    for key, value in headers.items()})
    if transport == "streamable_http":
        fields.setdefault("url", url)
    return McpServer.objects.create(
        name=name or slug.capitalize(), slug=slug, transport=transport, command=command,
        args=list(args or []), approval=approval, status=status, **fields)


def stdio_server(slug: str = "fixture", *, env: Mapping[str, str] | None = None,
                 command: str | None = None, args=None, **fields) -> McpServer:
    """A stdio row that starts ``mcp_fixture_server.py`` with the interpreter running the
    tests (``command`` and ``args`` replace that)."""
    fields.setdefault("timeout_s", 60)
    return make_mcp_server(slug, transport="stdio", url="", env=env, status="unknown",
                           command=sys.executable if command is None else command,
                           args=[str(FIXTURE_SERVER)] if args is None else args, **fields)


# --------------------------------------------------------------------------- fake session

@dataclass
class FakeCall:
    name: str
    arguments: dict
    params: Any  # the StdioParams or HttpParams the session was opened with


class SessionDied(Exception):
    """Raised by a handler to make its session unusable from then on."""


class FakeSession:
    def __init__(self, factory: "FakeSessionFactory", params):
        self.factory = factory
        self.params = params
        self.initialized = 0
        self.dead = False

    def _check(self):
        if self.dead:
            raise ConnectionError("the session is closed")

    async def initialize(self):
        self.initialized += 1
        if self.factory.initialize_error is not None:
            raise self.factory.initialize_error
        return None

    async def list_tools(self) -> list[McpToolInfo]:
        self._check()
        return list(self.factory.tools)

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> McpCallResult:
        self._check()
        self.factory.calls.append(FakeCall(name, dict(arguments), self.params))
        handler = self.factory.handlers.get(name)
        if handler is None:
            return text_result(f"{name}: {json.dumps(dict(arguments), sort_keys=True)}")
        try:
            outcome = handler(dict(arguments))
            if asyncio.iscoroutine(outcome):
                outcome = await outcome
        except SessionDied:
            self.dead = True
            raise ConnectionError("the session died")
        return outcome


class FakeSessionFactory:
    """The ``session_factory`` seam, in process. Counters are written on the hub's thread
    and read on the test's thread after the synchronous facade call returned."""

    def __init__(self, tools=(), *, open_delay: float = 0.0):
        self.tools: list[McpToolInfo] = list(tools)
        self.open_delay = open_delay
        self.initialize_error: BaseException | None = None
        self.handlers: dict[str, Callable] = {}
        self.open_errors: list[BaseException] = []
        self.attempts: list[Any] = []  # params of every connection attempt
        self.sessions: list[FakeSession] = []
        self.exited: list[FakeSession] = []
        self.calls: list[FakeCall] = []
        self.cancelled = threading.Event()  # a hung call was cancelled

    # scripting ------------------------------------------------------------------
    def on(self, name: str, handler: Callable[[dict], Any]) -> "FakeSessionFactory":
        self.handlers[name] = handler
        return self

    def hang(self, name: str, hang_s: float = 5.0) -> "FakeSessionFactory":
        async def stalls(arguments):
            try:
                await asyncio.sleep(hang_s)
            except asyncio.CancelledError:
                self.cancelled.set()
                raise
            return text_result("late answer")
        return self.on(name, stalls)

    def fail_open(self, error: BaseException, times: int = 1) -> "FakeSessionFactory":
        self.open_errors.extend([error] * times)
        return self

    def die_on(self, name: str) -> "FakeSessionFactory":
        def die(arguments):
            raise SessionDied
        return self.on(name, die)

    # the factory ----------------------------------------------------------------
    def __call__(self, params):
        return self._open(params)

    @contextlib.asynccontextmanager
    async def _open(self, params):
        self.attempts.append(params)
        if self.open_delay:
            await asyncio.sleep(self.open_delay)
        if self.open_errors:
            raise self.open_errors.pop(0)
        session = FakeSession(self, params)
        self.sessions.append(session)
        try:
            yield session
        finally:
            self.exited.append(session)

    @property
    def opened(self) -> int:
        return len(self.sessions)

    @property
    def closed(self) -> int:
        return len(self.exited)


class RecordingHub:
    """Stands in for ``get_hub()`` in adapter tests: records ``call_tool`` and answers."""

    def __init__(self, result: McpCallResult | None = None, error: BaseException | None = None):
        self.result = result or text_result("ok")
        self.error = error
        self.calls: list[tuple[McpServer, str, dict, float]] = []

    def call_tool(self, server, name, args, timeout, *, cancelled=None):
        self.calls.append((server, name, dict(args), timeout))
        if self.error is not None:
            raise self.error
        return self.result


# --------------------------------------------------------------------------- hub helpers

def wait_until(predicate: Callable[[], bool], timeout: float = 5.0, interval: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def close_with_deadline(hub: McpHub, seconds: float = 30.0) -> None:
    """``hub.close_all()`` that fails the test instead of hanging it."""
    errors: list[BaseException] = []

    def run():
        try:
            hub.close_all()
        except BaseException as error:  # reported below, on the test's thread
            errors.append(error)

    worker = threading.Thread(target=run, daemon=True, name="test-close-all")
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise AssertionError(f"hub.close_all() did not return within {seconds} s")
    if errors:
        raise errors[0]


def new_hub(testcase, factory: FakeSessionFactory | None = None, **kwargs) -> McpHub:
    """A hub over ``factory`` (the SDK transports when None), closed at cleanup."""
    if factory is not None:
        kwargs["session_factory"] = factory
    hub = McpHub(**kwargs)
    testcase.addCleanup(close_with_deadline, hub)
    return hub


def patch_hub(testcase, hub) -> None:
    """Make ``agent.mcp.hub.get_hub()`` return ``hub`` until the test ends. The adapter and
    the HTTP views both reach the hub as ``hub.get_hub()``."""
    patcher = mock.patch("agent.mcp.hub.get_hub", return_value=hub)
    patcher.start()
    testcase.addCleanup(patcher.stop)


def tool_results(request) -> list:
    """The ToolResultBlocks of the last message of a ModelRequest."""
    from agent.llm.types import ToolResultBlock

    return [block for block in request.messages[-1].content if isinstance(block, ToolResultBlock)]


def process_alive(pid: int) -> bool:
    """Whether a process exists. Never signals it (``os.kill`` would terminate on Windows)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# --------------------------------------------------------------------------- HTTP API

class McpApiCase:
    """Mixin for ``TestCase`` classes that drive ``/api/agent/mcp-servers/`` as staff.

    ``self.factory`` and ``self.hub`` are the fake session factory and the real hub over it,
    returned by ``hub.get_hub()`` for the views. ``self.as_user()`` switches to a non-staff
    user, ``self.as_anonymous()`` to no session.
    """

    base = "/api/agent/"

    def setUp(self):
        from rest_framework.test import APIClient

        from django.contrib.auth import get_user_model

        from agent.tests.support import stand_in_for_later_phases

        super().setUp()
        stand_in_for_later_phases(self)
        users = get_user_model().objects  # no password: hashing it would dominate these tests
        self.staff = users.create(username="mcp-staff", is_staff=True)
        self.user = users.create(username="mcp-user")
        self.factory = FakeSessionFactory([tool_info("echo", "Echo the text."),
                                           tool_info("lookup", "Look a value up.")])
        self.hub = new_hub(self, self.factory)
        patch_hub(self, self.hub)
        self.client = APIClient()
        self.client.force_authenticate(self.staff)

    def as_user(self):
        self.client.force_authenticate(self.user)

    def as_anonymous(self):
        self.client.force_authenticate(None)

    def req(self, method: str, path: str, data=None):
        return getattr(self.client, method)(self.base + path, data, format="json")

    def payload(self, **overrides) -> dict:
        body = {"name": "Files", "slug": "files", "transport": "streamable_http",
                "url": "http://127.0.0.1:9/mcp"}
        body.update(overrides)
        return body

    def create(self, **overrides) -> dict:
        response = self.req("post", "mcp-servers/", self.payload(**overrides))
        assert response.status_code == 201, response.content
        return response.json()
