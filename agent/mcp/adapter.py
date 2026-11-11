"""MCP tools as agent tools: naming, schema, result conversion (SPEC 9.3).

``McpServer.tools_cache`` holds ``[McpToolInfo.to_json(), ...]`` from the last successful
list; the catalogue is built from it without connecting.
"""

import dataclasses
import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from agent.conf import agent_conf
from agent.mcp._schema import PERMISSIVE_SCHEMA, usable_schema
from agent.models import McpServer
from agent.security.redact import get_logger
from agent.tools.base import Risk, Tool, ToolContext, ToolResult, mcp_source

logger = get_logger(__name__)

NAME_PREFIX = "mcp__"
MAX_NAME_LENGTH = 64
IMAGE_PLACEHOLDER = "[image omitted]"
RESOURCE_PLACEHOLDER = "[resource omitted: {uri}]"
SUMMARY_CHARS = 120
_HASH_CHARS = 8
_OTHER = re.compile(r"[^a-z0-9_]")


@dataclass(frozen=True)
class McpToolInfo:
    """A tool as the server lists it."""

    name: str
    description: str = ""
    input_schema: Mapping[str, Any] = field(default_factory=lambda: {"type": "object"})
    # True once ``input_schema`` went through ``usable_schema`` (stored so by ``prepare_tools``).
    checked: bool = field(default=False, compare=False)

    def to_json(self) -> dict:
        data = {"name": self.name, "description": self.description,
                "input_schema": dict(self.input_schema)}
        return {**data, "checked": True} if self.checked else data

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "McpToolInfo":
        schema = data.get("input_schema")
        return cls(data["name"], data.get("description") or "",
                   dict(schema) if isinstance(schema, Mapping) else {"type": "object"},
                   bool(data.get("checked")) and isinstance(schema, Mapping))


@dataclass(frozen=True)
class McpCallResult:
    """A tool call's result as plain data. ``parts`` are the content parts as dicts with a
    ``type`` of "text" (``text``), "image" or "resource" (``uri``)."""

    parts: tuple[Mapping[str, Any], ...]
    is_error: bool = False


def prepare_tools(tools: list[McpToolInfo]) -> tuple[list[McpToolInfo], str]:
    """The tools of a listing as they are stored (``tools_cache``): at most
    ``max_tools_per_server`` of them, descriptions cut to ``max_description_chars``, the
    input schema replaced by ``usable_schema`` once. Also a note on what was left out or
    shortened ("" when nothing was)."""
    limits = agent_conf.MCP
    kept = tools[:limits["max_tools_per_server"]]
    cap = limits["max_description_chars"]
    prepared = []
    for tool in kept:
        schema = usable_schema(tool.input_schema)
        description = tool.description[:cap]
        if schema is PERMISSIVE_SCHEMA:
            logger.warning("MCP tool schema is unusable; using permissive arguments.")
            note = "Arguments are not checked before sending."
            description = description[:max(0, cap - len(note) - 1)] + " " + note
        prepared.append(McpToolInfo(tool.name, description, schema, True))
    notes = []
    if len(kept) < len(tools):
        notes.append(f"{len(tools) - len(kept)} of {len(tools)} tools were left out "
                     f"(at most {len(kept)} per server).")
    cut = sum(len(tool.description) > cap for tool in kept)
    if cut:
        notes.append(f"{cut} descriptions were shortened.")
    return prepared, " ".join(notes)


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:_HASH_CHARS]


def canonical_slug(slug: str) -> str:
    """The slug as it appears in tool names: lower-cased, characters outside
    ``[a-z0-9_]`` replaced by ``_``."""
    return _OTHER.sub("_", slug.lower())


def tool_name(server_slug: str, mcp_name: str) -> str:
    """``mcp__<slug>__<name>``, lower-cased, characters outside ``[a-z0-9_]`` replaced by
    ``_``; when longer than 64, cut and ended with ``_`` plus the first 8 hex characters of
    the sha1 of the full name, so names stay unique and match TOOL_NAME_PATTERN."""
    full = _OTHER.sub("_", f"{NAME_PREFIX}{server_slug}__{mcp_name}".lower())
    if len(full) <= MAX_NAME_LENGTH:
        return full
    return full[:MAX_NAME_LENGTH - _HASH_CHARS - 1] + "_" + _hash(full)


def _part_text(part: Mapping[str, Any]) -> str:
    kind = part.get("type")
    if kind == "text":
        return str(part.get("text", ""))
    if kind == "image":
        return IMAGE_PLACEHOLDER
    if kind == "resource":
        return RESOURCE_PLACEHOLDER.format(uri=part.get("uri", ""))
    return f"[{kind or 'content'} omitted]"


def convert_result(result: McpCallResult) -> ToolResult:
    """Text parts joined with blank lines; image and resource parts replaced by the
    placeholders (any other part by ``[<type> omitted]``); ``is_error`` copied;
    ``tainted=True``; summary is the first line, cut to 120 characters."""
    content = "\n\n".join(_part_text(part) for part in result.parts)
    first = next((line for line in content.splitlines() if line), "")
    return ToolResult(content, result.is_error, first[:SUMMARY_CHARS], tainted=True)


def to_tool(server: McpServer, info: McpToolInfo, *, name: str | None = None) -> Tool:
    """An EXTERNAL tool with source ``mcp:<slug>``: name from ``tool_name`` (or ``name``,
    when the catalogue had to tell alike names apart), description
    ``"[<server name>] <description>"``, the input schema passed through when the
    dispatcher's validator can use it (a permissive object schema otherwise), and a handler
    that re-reads the row, refuses when it is disabled or gone, calls
    ``hub.get_hub().call_tool(row, info.name, args, row.timeout_s)`` and returns
    ``convert_result`` (McpError becomes an error result)."""

    def handler(ctx: ToolContext, args: dict) -> ToolResult:
        from agent.mcp import hub  # the hub imports this module

        # A run may outlive an edit: the row as it is now decides, not the one the catalogue
        # was built from.
        current = McpServer.objects.filter(pk=server.pk).first()
        if current is None:
            return ToolResult.error(f"The MCP server {server.name} no longer exists.")
        if not current.enabled:
            return ToolResult.error(f"The MCP server {current.name} is disabled.")
        try:
            return convert_result(hub.get_hub().call_tool(current, info.name, args,
                                                          current.timeout_s, cancelled=ctx.cancelled))
        except hub.McpError as error:
            return ToolResult.error(str(error))

    description = info.description[:agent_conf.MCP["max_description_chars"]]
    schema = info.input_schema if info.checked else usable_schema(info.input_schema)
    return Tool(name or tool_name(server.slug, info.name), f"[{server.name}] {description}",
                schema, Risk.EXTERNAL, mcp_source(server.slug), handler)


def _unique_name(slug: str, mcp_name: str, taken: set[str]) -> str:
    """The plain name, or (when ``taken``) with a suffix made from the MCP name."""
    name = tool_name(slug, mcp_name)
    counter = 1
    while name in taken:
        suffix = "_" + _hash(mcp_name if counter == 1 else f"{mcp_name}#{counter}")
        name = name[:MAX_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return name


def server_tools(server: McpServer) -> tuple[Tool, ...]:
    """The server's cached tools minus ``disabled_tools`` (MCP names), as agent tools. A
    damaged cache entry is skipped; names that sanitise alike stay unique (the first keeps
    the plain name) and each tool still calls its own MCP name."""
    disabled = set(server.disabled_tools or [])
    taken: set[str] = set()
    seen: set[str] = set()
    tools = []
    for item in (server.tools_cache or [])[:agent_conf.MCP["max_tools_per_server"]]:
        try:
            info = McpToolInfo.from_json(item)
        except (KeyError, TypeError, AttributeError):
            continue
        if not isinstance(info.name, str) or info.name in disabled or info.name in seen:
            continue
        seen.add(info.name)
        name = _unique_name(server.slug, info.name, taken)
        taken.add(name)
        tools.append(to_tool(server, info, name=name))
    return tuple(tools)


def unique_across_servers(tools: Iterable[Tool], taken: set[str]) -> list[Tool]:
    """``tools`` with names that are not in ``taken`` (the names offered so far, added to).
    A tool whose name is taken, by another server's tool, gets a suffix made from its source
    and name, and a log line; its handler still calls its own server."""
    result = []
    for tool in tools:
        name, counter = tool.name, 1
        while name in taken:
            suffix = "_" + _hash(f"{tool.source}:{tool.name}#{counter}")
            name = tool.name[:MAX_NAME_LENGTH - len(suffix)] + suffix
            counter += 1
        if name != tool.name:
            logger.warning("MCP tool %s of %s is offered as %s: another tool has that name.",
                           tool.name, tool.source, name)
            tool = dataclasses.replace(tool, name=name)
        taken.add(name)
        result.append(tool)
    return result
