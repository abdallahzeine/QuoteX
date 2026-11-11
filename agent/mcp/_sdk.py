"""The default session factory: the ``mcp`` SDK's stdio and streamable HTTP transports
behind the hub's three-method session (written against mcp 2.x).

The factory is an async context manager, so the transport and the ``ClientSession`` are
entered and left in the task that opened them (anyio requires it): ``agent.mcp._sessions``
runs each session in one owner task.
"""

import contextlib
import functools
import json
import tempfile
from typing import Any, AsyncIterator, Mapping

import httpx2
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from mcp_types import CONNECTION_CLOSED, REQUEST_TIMEOUT, PaginatedRequestParams

from agent.mcp._logging import session_logs
from agent.mcp._messages import describe
from agent.mcp._sessions import RpcError
from agent.mcp.adapter import McpCallResult, McpToolInfo
from agent.mcp.transports import HttpParams, StdioParams

MAX_LIST_PAGES = 50
HTTP_READ_TIMEOUT_S = 300.0  # a response stream may stay open while a tool works


def _uri(value: Any) -> str:
    return str(getattr(value, "uri", "") or "")


def _part(block: Any) -> Mapping[str, Any]:
    kind = getattr(block, "type", "")
    if kind == "text":
        return {"type": "text", "text": block.text}
    if kind in ("image", "audio"):
        return {"type": kind, "data": block.data, "mime_type": block.mime_type}
    if kind == "resource":
        text = getattr(block.resource, "text", None)
        return {"type": "resource", "uri": _uri(block.resource), **({"text": text} if text else {})}
    if kind == "resource_link":
        return {"type": "resource", "uri": _uri(block)}
    return {"type": str(kind or "unknown")}


def _convert(result: Any) -> McpCallResult:
    parts = [_part(block) for block in result.content]
    structured = getattr(result, "structured_content", None)
    if structured is not None and not any(part["type"] == "text" for part in parts):
        parts.append({"type": "text", "text": json.dumps(structured, ensure_ascii=False)})
    return McpCallResult(tuple(parts), bool(result.is_error))


def _rpc_errors(method):
    """An error answer of the server becomes ``RpcError`` (the session is fine); a closed
    connection or a request timeout stays what it was (the session is broken)."""

    @functools.wraps(method)
    async def wrapper(*args, **kwargs):
        try:
            return await method(*args, **kwargs)
        except MCPError as error:
            if error.code in (CONNECTION_CLOSED, REQUEST_TIMEOUT):
                raise
            raise RpcError(error.message) from None

    return wrapper


class SdkSession:
    """An initialised ``ClientSession`` seen as an ``McpSession``."""

    def __init__(self, session: ClientSession):
        self._session = session

    async def initialize(self) -> Any:
        return await self._session.initialize()

    @_rpc_errors
    async def list_tools(self) -> list[McpToolInfo]:
        tools, cursor = [], None
        for _ in range(MAX_LIST_PAGES):
            params = PaginatedRequestParams(cursor=cursor) if cursor else None
            page = await self._session.list_tools(params=params)
            tools.extend(McpToolInfo(tool.name, tool.description or "", dict(tool.input_schema))
                         for tool in page.tools)
            cursor = page.next_cursor
            if not cursor:
                break
        return tools

    @_rpc_errors
    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> McpCallResult:
        return _convert(await self._session.call_tool(name, dict(arguments)))


@contextlib.asynccontextmanager
async def _stdio_streams(params: StdioParams, stack: contextlib.AsyncExitStack):
    # A real file is required by subprocess on Windows; also works with sys.stderr=None.
    # Only the last 4 KiB is read, and TemporaryFile removes the sink on every exit.
    with tempfile.TemporaryFile(mode="w+b") as errlog:
        server = StdioServerParameters(command=params.command, args=list(params.args),
                                       env=dict(params.env))
        try:
            async with stdio_client(server, errlog=errlog) as streams:
                yield streams
        except BaseException as error:
            errlog.seek(0, 2)
            errlog.seek(max(0, errlog.tell() - 4096))
            tail = errlog.read().decode("utf-8", errors="replace").strip()
            if tail and isinstance(error, Exception):
                raise ConnectionError(f"{describe(error)}; stderr: {tail}") from None
            raise


@contextlib.asynccontextmanager
async def _http_streams(params: HttpParams, stack: contextlib.AsyncExitStack):
    statuses = []

    async def response_status(response):
        if response.status_code >= 400:
            statuses.append(response.status_code)

    client = httpx2.AsyncClient(
        event_hooks={"response": [response_status]},
        headers=dict(params.headers),
        timeout=httpx2.Timeout(params.timeout_s, read=HTTP_READ_TIMEOUT_S))
    await stack.enter_async_context(client)
    try:
        async with streamable_http_client(params.url, http_client=client) as streams:
            yield streams
    except Exception as error:
        if statuses:
            raise ConnectionError(f"HTTP {statuses[-1]}: {describe(error)}") from None
        raise


@contextlib.asynccontextmanager
async def sdk_session(params: StdioParams | HttpParams) -> AsyncIterator[SdkSession]:
    """Connect with the SDK. The caller initialises the session."""
    with session_logs():
        async with contextlib.AsyncExitStack() as stack:
            opener = _stdio_streams if isinstance(params, StdioParams) else _http_streams
            read, write = await stack.enter_async_context(opener(params, stack))
            session = await stack.enter_async_context(ClientSession(read, write))
            yield SdkSession(session)
