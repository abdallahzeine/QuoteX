"""The tool catalogue for a run and for the settings page (SPEC 8.2). Contract stub.

Toolsets: ``agent.tools.erp.erp_tools()``, ``agent.tools.web.web_tools()``,
``agent.tools.memory_tools.TOOLS``, ``agent.tools.skill_tools.TOOLS`` and the MCP tools of
enabled servers (``agent.mcp.adapter.server_tools``).
"""

from dataclasses import dataclass, field
from typing import Mapping

from agent.llm.types import ToolSpec
from agent.models import AgentSettings, Conversation, McpServer, ToolPolicy
from agent.mcp import adapter
from agent.models.choices import McpApproval, MemoryWriteMode, PolicyRule
from agent.tools.base import Tool
from agent.tools import memory_tools, skill_tools
from agent.tools.erp import erp_tools
from agent.tools.web import web_tools
from agent.tools.web import search


@dataclass(frozen=True)
class Catalogue:
    """The tools offered to the model in one run, plus what ``permissions.decide`` needs.

    ``tools`` is sorted by (source, name) so the request prefix stays stable (SPEC 7.3).
    ``denied`` holds, by name, the tools that would be offered but for a ``deny``
    ToolPolicy: they are not offered, but a call to one (a model may still name it) is
    recorded as denied by policy, not as an unknown tool. ``server_approval`` maps a tool's
    source ("mcp:<slug>") to the server's approval.
    """

    tools: tuple[Tool, ...]
    denied: Mapping[str, Tool] = field(default_factory=dict)
    policies: Mapping[str, PolicyRule] = field(default_factory=dict)
    server_approval: Mapping[str, McpApproval] = field(default_factory=dict)
    memory_write_mode: MemoryWriteMode = MemoryWriteMode.AUTO

    @property
    def offers_mcp(self) -> bool:
        """Whether any offered tool comes from an MCP server."""
        return any(tool.source.startswith('mcp:') for tool in self.tools)

    def get(self, name: str) -> Tool | None:
        """The offered tool with this name, or None (unknown, denied or unavailable; see
        ``denied`` for the denied ones)."""
        return next((tool for tool in self.tools if tool.name == name), None)

    def specs(self) -> tuple[ToolSpec, ...]:
        """``tool.spec()`` for each tool, in catalogue order."""
        return tuple(tool.spec() for tool in self.tools)


@dataclass(frozen=True)
class CatalogueEntry:
    """One row of ``GET /api/agent/tools/``: every known tool, offered or not."""

    tool: Tool
    policy: PolicyRule | None  # the ToolPolicy row's rule, None when there is no row
    available: bool
    reason: str = ""  # why it is not available, e.g. "No web search backend configured."


def static_tools() -> tuple[Tool, ...]:
    """Every built-in tool: erp, web, memory and skill toolsets, in that order."""
    return erp_tools() + web_tools() + memory_tools.TOOLS + skill_tools.TOOLS


def build_catalogue(conversation: Conversation, *,
                    settings: AgentSettings | None = None) -> Catalogue:
    """The catalogue for a run in ``conversation`` (owner = acting user).

    Removes: tools with a ``deny`` ToolPolicy (kept, by name, in ``Catalogue.denied``);
    ``web_search`` when no backend is usable
    (``tools.web.search.backend_from_settings`` returns None); all memory tools when
    ``conversation.use_memory`` is off; memory write tools when ``memory_write_mode`` is
    ``off``; MCP tools of servers that are disabled or whose status is ``error``, and
    the server's ``disabled_tools``. ``settings`` defaults to ``AgentSettings.load()``.
    """
    settings = settings if settings is not None else AgentSettings.load()
    entries, policies, approvals = _entries(settings)
    eligible = [entry for entry in entries
                if conversation.use_memory or entry.tool.source != 'memory']
    denied = {entry.tool.name: entry.tool for entry in eligible
              if entry.policy == PolicyRule.DENY and entry.reason == 'Denied by workspace policy.'}
    return Catalogue(tuple(entry.tool for entry in eligible if entry.available),
                     denied, policies, approvals, settings.memory_write_mode)


def describe_catalogue(*, settings: AgentSettings | None = None) -> list[CatalogueEntry]:
    """Every static and MCP tool with its policy and availability, sorted like the
    catalogue, for the settings page. Denied tools are listed as not available."""
    settings = settings if settings is not None else AgentSettings.load()
    return _entries(settings)[0]


def _missing(tool, settings, *, search_usable=True):
    if tool.name == 'web_search' and not search_usable:
        return 'No web search backend configured.'
    if tool.name in memory_tools.WRITE_TOOL_NAMES and settings.memory_write_mode == 'off':
        return 'Memory writes are turned off.'
    return ''


def _entries(settings):
    policies = dict(ToolPolicy.objects.values_list('tool_name', 'rule'))
    search_usable = search.backend_from_settings(settings) is not None
    tools = [(tool, '') for tool in static_tools()]
    approvals = {}
    taken = set()  # tool names are unique across servers: a name leads to one server only
    for server in McpServer.objects.order_by('pk'):
        approvals[f'mcp:{server.slug}'] = server.approval
        for tool in adapter.unique_across_servers(adapter.server_tools(server), taken):
            reason = ''
            if not server.enabled or server.status == 'error':
                reason = 'MCP server is disabled or unavailable.'
            elif tool.name in server.disabled_tools:
                reason = 'Tool is disabled on this MCP server.'
            tools.append((tool, reason))
    entries = []
    for tool, reason in sorted(tools, key=lambda pair: (pair[0].source, pair[0].name)):
        reason = reason or _missing(tool, settings, search_usable=search_usable)
        policy = policies.get(tool.name)
        if policy == PolicyRule.DENY:
            reason = reason or 'Denied by workspace policy.'
        entries.append(CatalogueEntry(tool, policy, not reason, reason))
    return entries, policies, approvals
