"""The tool catalogue for a run and for the settings page (SPEC 8.2). Contract stub.

Toolsets: ``agent.tools.erp.erp_tools()``, ``agent.tools.web.web_tools()``,
``agent.tools.memory_tools.TOOLS``, ``agent.tools.skill_tools.TOOLS`` and the MCP tools of
enabled servers (``agent.mcp.adapter.server_tools``).
"""

from dataclasses import dataclass, field
from typing import Mapping

from agent.llm.types import ToolSpec
from agent.models import AgentSettings, Conversation
from agent.models.choices import McpApproval, MemoryWriteMode, PolicyRule
from agent.tools.base import Tool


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

    def get(self, name: str) -> Tool | None:
        """The offered tool with this name, or None (unknown, denied or unavailable; see
        ``denied`` for the denied ones)."""
        raise NotImplementedError

    def specs(self) -> tuple[ToolSpec, ...]:
        """``tool.spec()`` for each tool, in catalogue order."""
        raise NotImplementedError


@dataclass(frozen=True)
class CatalogueEntry:
    """One row of ``GET /api/agent/tools/``: every known tool, offered or not."""

    tool: Tool
    policy: PolicyRule | None  # the ToolPolicy row's rule, None when there is no row
    available: bool
    reason: str = ""  # why it is not available, e.g. "No web search backend configured."


def static_tools() -> tuple[Tool, ...]:
    """Every built-in tool: erp, web, memory and skill toolsets, in that order."""
    raise NotImplementedError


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
    raise NotImplementedError


def describe_catalogue(*, settings: AgentSettings | None = None) -> list[CatalogueEntry]:
    """Every static and MCP tool with its policy and availability, sorted like the
    catalogue, for the settings page. Denied tools are listed as not available."""
    raise NotImplementedError
