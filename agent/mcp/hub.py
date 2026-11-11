"""The only asynchronous code in the module (SPEC 9.2). Contract stub.

One background thread runs an asyncio event loop for the life of the process. Sessions
are opened on first use, kept open, and closed after ``agent_conf.MCP["idle_close_s"]``
(600 s) idle, when the server is edited or disabled (``close``), and at process exit.
Each facade call submits a coroutine to the loop and waits with a timeout.

Test seam: ``McpHub(session_factory=...)``. A session factory is an async context manager
factory ``(params) -> AsyncContextManager[McpSession]``; tests pass an in-process fake.
The default factory uses the ``mcp`` SDK (stdio_client or streamablehttp_client plus
ClientSession).
"""

from dataclasses import dataclass
from typing import Any, AsyncContextManager, Callable, Mapping, Protocol

from agent.mcp.adapter import McpCallResult, McpToolInfo
from agent.mcp.transports import HttpParams, StdioParams
from agent.models import McpServer


class McpError(Exception):
    """Connecting, listing or calling failed; the message is safe to show and to store
    in ``McpServer.last_error``."""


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


class McpHub:
    """Owns the event-loop thread and the open sessions; every method is synchronous."""

    def __init__(self, *, session_factory: SessionFactory | None = None,
                 idle_close_s: float | None = None):
        raise NotImplementedError

    def list_tools(self, server: McpServer) -> list[McpToolInfo]:
        """Open (or reuse) the session and list its tools. Raises McpError."""
        raise NotImplementedError

    def call_tool(self, server: McpServer, name: str, args: Mapping[str, Any],
                  timeout: float) -> McpCallResult:
        """Call one tool, waiting at most ``timeout`` seconds. Raises McpError; a failed
        connection also sets the server's ``status`` to error with ``last_error``."""
        raise NotImplementedError

    def close(self, server: McpServer) -> None:
        """Close the server's session if open."""
        raise NotImplementedError

    def close_all(self) -> None:
        """Close every session and stop the loop thread."""
        raise NotImplementedError

    def refresh(self, server: McpServer) -> RefreshResult:
        """The "Test" action (SPEC 9.1): connect, initialise, list tools, store
        ``tools_cache``, ``tools_fetched_at``, ``status`` ok/error and ``last_error``."""
        raise NotImplementedError


def get_hub() -> McpHub:
    """The process-wide hub, created on first use, closed at exit (atexit)."""
    raise NotImplementedError
