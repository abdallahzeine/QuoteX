"""A tiny stdio MCP server for the phase 7 tests. Run as a script, never imported by Django.

Built with the ``mcp`` SDK's server API (``mcp.server.mcpserver.MCPServer``, mcp 2.x; in
mcp 1.x the same class is ``mcp.server.fastmcp.FastMCP``). A watchdog ends the process
after ``QX_FIXTURE_MAX_SECONDS`` (default 180) so that a test that dies without closing its
session cannot leave this process behind.

Tools (names are listed in ``agent.tests.mcp_support.FIXTURE_TOOL_NAMES``):

- ``echo(text)``            the text unchanged
- ``add(a, b)``             the sum as text
- ``lookup_code(item)``     ``ZX-<ITEM>-4417`` (the live test's checkable answer)
- ``getenv(name)``          the variable's value, or ``<unset>``
- ``pid()``                 this process's id, so a test can check it ended
- ``fail(message)``         a tool error (``isError``) carrying ``message``
- ``picture()``             one image part
- ``slow(seconds)``         sleeps, then returns ``done``
"""

import asyncio
import os
import threading

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("qx-fixture", log_level="ERROR")


@server.tool()
def echo(text: str) -> str:
    """Return the text unchanged."""
    return text


@server.tool()
def add(a: int, b: int) -> str:
    """Add two integers and return the sum as text."""
    return str(a + b)


@server.tool()
def lookup_code(item: str) -> str:
    """Look up the internal code of an item. Returns the code as text."""
    return f"ZX-{item.upper()}-4417"


@server.tool()
def getenv(name: str) -> str:
    """Return the value of an environment variable of this process, or <unset>."""
    return os.environ.get(name, "<unset>")


@server.tool()
def pid() -> str:
    """Return the id of this process."""
    return str(os.getpid())


@server.tool()
def fail(message: str) -> str:
    """Always fail with the given message."""
    raise ToolError(message)


@server.tool()
def picture() -> Image:
    """Return a tiny image."""
    return Image(data=b"\x89PNG\r\n", format="png")


@server.tool()
async def slow(seconds: float) -> str:
    """Wait for the given number of seconds, then return done."""
    await asyncio.sleep(seconds)
    return "done"


def _watchdog() -> None:
    limit = float(os.environ.get("QX_FIXTURE_MAX_SECONDS", "180"))
    timer = threading.Timer(limit, lambda: os._exit(3))
    timer.daemon = True
    timer.start()


if __name__ == "__main__":
    _watchdog()
    server.run("stdio")
