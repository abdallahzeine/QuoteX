"""The only asynchronous code in the module (SPEC 9.2).

One background thread runs an asyncio event loop for the life of the process (``_loop``).
Sessions are opened on first use, kept open, and closed after ``agent_conf.MCP["idle_close_s"]``
(600 s) idle, when the server is edited or disabled (``close``), and at process exit. Each
facade call submits a coroutine to the loop and waits with a timeout (``_sessions`` holds the
sessions, one owner task each).

The loop thread never touches the database: parameters are resolved, and ``status``,
``last_error`` and ``tools_cache`` are written, in the calling thread.

Test seam: ``McpHub(session_factory=...)``. A session factory is an async context manager
factory ``(params) -> AsyncContextManager[McpSession]``; tests pass an in-process fake.
The default factory (``_sdk``) uses the ``mcp`` SDK: ``stdio_client`` or
``streamable_http_client`` plus ``ClientSession``.
"""

import atexit
import threading
import time
from dataclasses import dataclass
from typing import Any, AsyncContextManager, Awaitable, Callable, Mapping, Protocol

from django.utils import timezone

from agent.conf import agent_conf
from agent.mcp import _messages
from agent.mcp._loop import LoopThread, LoopTimeout, LoopCancelled
from agent.mcp._sessions import (CLOSE_WAIT_S, CallFailed, CallTimeout, ConnectFailed,
                                 SessionPool, SessionClosed)
from agent.mcp.adapter import McpCallResult, McpToolInfo, prepare_tools
from agent.mcp.transports import HttpParams, StdioParams, TransportError, server_params
from agent.models import McpServer
from agent.security.crypto import DecryptionError
from agent.security.redact import get_logger

logger = get_logger(__name__)

SLACK_S = 10.0  # the calling thread waits this much longer than the coroutine's own deadlines


class McpError(Exception):
    """Connecting, listing or calling failed; the message is safe to show and to store
    in ``McpServer.last_error``."""


class McpClosed(McpError):
    """An intentional close, rather than a connection failure."""


class McpSession(Protocol):
    async def initialize(self) -> Any: ...

    async def list_tools(self) -> list[McpToolInfo]: ...

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> McpCallResult: ...


SessionFactory = Callable[[StdioParams | HttpParams], AsyncContextManager[McpSession]]


@dataclass(frozen=True)
class RefreshResult:
    ok: bool
    tool_count: int = 0
    error: str = ""


def _mark_error(server: McpServer, message: str) -> None:
    server.status, server.last_error = "error", message
    McpServer.objects.filter(pk=server.pk).update(status="error", last_error=message)


class McpHub:
    """Owns the event-loop thread and the open sessions; every method is synchronous."""

    def __init__(self, *, session_factory: SessionFactory | None = None,
                 idle_close_s: float | None = None):
        if session_factory is None:
            from agent.mcp._sdk import sdk_session

            session_factory = sdk_session
        idle = agent_conf.MCP["idle_close_s"] if idle_close_s is None else idle_close_s
        self._loop = LoopThread()
        self._pool = SessionPool(session_factory, idle)

    # ---------------------------------------------------------------- the facade
    def list_tools(self, server: McpServer) -> list[McpToolInfo]:
        """Open (or reuse) the session and list its tools. Raises McpError."""
        return self._use(server, lambda session: session.list_tools(), server.timeout_s,
                         "Listing the tools")

    def call_tool(self, server: McpServer, name: str, args: Mapping[str, Any],
                  timeout: float, *, cancelled=None) -> McpCallResult:
        """Call one tool, waiting at most ``timeout`` seconds. Raises McpError; a failed
        connection also sets the server's ``status`` to error with ``last_error``."""
        arguments = dict(args)
        return self._use(server, lambda session: session.call_tool(name, arguments), timeout,
                         f"Tool {name}", cancelled=cancelled)

    def close(self, server: McpServer) -> None:
        """Close the server's session if open; it is closed when this returns."""
        self._close_key(server.pk)

    def close_all(self) -> None:
        """Close every session and stop the loop thread."""
        try:
            self._loop.submit(self._pool.close_all(), CLOSE_WAIT_S + SLACK_S, start=False)
        except Exception:
            logger.exception("Closing the MCP sessions failed")
        finally:
            self._loop.stop()

    def refresh(self, server: McpServer) -> RefreshResult:
        """The "Test" action (SPEC 9.1): connect afresh, initialise, list tools, store
        ``tools_cache`` (bounded and schema-checked by ``prepare_tools``), ``tools_fetched_at``,
        ``status`` ok/error and ``last_error`` (a note on tools left out when status is ok)."""
        try:
            deadline = time.monotonic() + float(agent_conf.MCP["test_max_s"])
            self._loop.submit(self._pool.close(server.pk),
                              max(0, deadline - time.monotonic()), start=False)
            tools = self._use(server, lambda session: session.list_tools(), server.timeout_s,
                              "Listing the tools", wait_s=max(0, deadline - time.monotonic()))
        except LoopTimeout:
            return self._failed(server, "The MCP test timed out.")
        except McpClosed as error:
            return RefreshResult(False, 0, str(error))
        except McpError as error:
            return self._failed(server, str(error))
        except Exception:
            logger.exception("Testing MCP server %s failed", server.slug)
            return self._failed(server, "The test failed unexpectedly.")
        tools, note = prepare_tools(tools)  # bounded and checked once, here
        fields = {"status": "ok", "last_error": note, "tools_fetched_at": timezone.now(),
                  "tools_cache": [tool.to_json() for tool in tools]}
        McpServer.objects.filter(pk=server.pk).update(**fields)
        for name, value in fields.items():
            setattr(server, name, value)
        return RefreshResult(True, len(tools), note)

    # ---------------------------------------------------------------- internals
    def _failed(self, server: McpServer, message: str) -> RefreshResult:
        _mark_error(server, message)
        return RefreshResult(False, 0, message)

    def _close_key(self, key: int) -> None:
        try:
            self._loop.submit(self._pool.close(key), CLOSE_WAIT_S + SLACK_S, start=False)
        except Exception:
            logger.exception("Closing an MCP session failed")

    def _params(self, server: McpServer):
        try:
            return server_params(server)
        except (TransportError, DecryptionError) as error:
            message = _messages.safe_message(str(error), _messages.secret_values(server))
            _mark_error(server, message)
            raise McpError(message) from None

    def _use(self, server: McpServer, work: Callable[[Any], Awaitable[Any]], timeout: float,
             label: str, *, cancelled=None, wait_s=None) -> Any:
        params = self._params(server)
        connect_s = float(server.timeout_s)
        secrets = _messages.secret_values(server)

        def failure(text: str) -> McpError:
            return McpError(_messages.safe_message(text, secrets))

        try:
            return self._loop.submit(
                self._pool.use(server.pk, params, connect_s, work, timeout),
                connect_s + timeout + SLACK_S if wait_s is None else wait_s,
                cancelled=cancelled)
        except ConnectFailed as error:
            if isinstance(error.cause, SessionClosed):
                raise McpClosed("The MCP session was closed.") from None
            detail = (f"timed out after {connect_s:g} s"
                      if isinstance(error.cause, TimeoutError) and not str(error.cause)
                      else _messages.describe(error.cause))
            raised = failure(f"Could not connect to the MCP server: {detail}")
            _mark_error(server, str(raised))
            raise raised from None
        except CallTimeout:
            raise failure(f"Timed out after {timeout:g} s waiting for {label}.") from None
        except CallFailed as error:
            raise failure(f"{label} failed: {_messages.describe(error.cause)}") from None
        except LoopCancelled:
            raise failure("The MCP call was cancelled.") from None
        except LoopTimeout:
            raise failure(f"Timed out waiting for {label}.") from None
        except Exception as error:  # e.g. the loop was closed under the call
            logger.exception("MCP call to %s failed unexpectedly", server.slug)
            raise failure(f"{label} failed: {_messages.describe(error)}") from None


_hub: McpHub | None = None
_hub_lock = threading.Lock()


def get_hub() -> McpHub:
    """The process-wide hub, created on first use, closed at exit (atexit)."""
    global _hub
    with _hub_lock:
        if _hub is None:
            _hub = McpHub()
            atexit.register(_hub.close_all)
        return _hub
