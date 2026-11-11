"""MCP tools as agent tools: naming, schema, result conversion (SPEC 9.3). Contract stub.

``McpServer.tools_cache`` holds ``[McpToolInfo.to_json(), ...]`` from the last successful
list; the catalogue is built from it without connecting.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping

from agent.models import McpServer
from agent.tools.base import Tool, ToolResult

NAME_PREFIX = "mcp__"
MAX_NAME_LENGTH = 64
IMAGE_PLACEHOLDER = "[image omitted]"
RESOURCE_PLACEHOLDER = "[resource omitted: {uri}]"


@dataclass(frozen=True)
class McpToolInfo:
    """A tool as the server lists it."""

    name: str
    description: str = ""
    input_schema: Mapping[str, Any] = field(default_factory=lambda: {"type": "object"})

    def to_json(self) -> dict:
        raise NotImplementedError

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "McpToolInfo":
        raise NotImplementedError


@dataclass(frozen=True)
class McpCallResult:
    """A tool call's result as plain data. ``parts`` are the content parts as dicts with a
    ``type`` of "text" (``text``), "image" or "resource" (``uri``)."""

    parts: tuple[Mapping[str, Any], ...]
    is_error: bool = False


def tool_name(server_slug: str, mcp_name: str) -> str:
    """``mcp__<slug>__<name>``, lower-cased, characters outside ``[a-z0-9_]`` replaced by
    ``_``; when longer than 64, cut and ended with ``_`` plus the first 8 hex characters of
    the sha1 of the full name, so names stay unique and match TOOL_NAME_PATTERN."""
    raise NotImplementedError


def convert_result(result: McpCallResult) -> ToolResult:
    """Text parts joined with blank lines; image and resource parts replaced by the
    placeholders; ``is_error`` copied; ``tainted=True``; summary is the first line, cut to
    120 characters."""
    raise NotImplementedError


def to_tool(server: McpServer, info: McpToolInfo) -> Tool:
    """An EXTERNAL tool with source ``mcp:<slug>``: name from ``tool_name``, description
    ``"[<server name>] <description>"``, the input schema passed through, and a handler that
    calls ``hub.get_hub().call_tool(server, info.name, args, server.timeout_s)`` and returns
    ``convert_result`` (McpError becomes an error result)."""
    raise NotImplementedError


def server_tools(server: McpServer) -> tuple[Tool, ...]:
    """The server's cached tools minus ``disabled_tools`` (MCP names), as agent tools."""
    raise NotImplementedError
