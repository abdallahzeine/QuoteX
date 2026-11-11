"""memory_search, memory_save, memory_update and memory_delete (SPEC 11.2, 11.5).
Contract stub.

Writes change only the acting user's own items, or ``workspace`` items when the user is
staff. They follow ``AgentSettings.memory_write_mode`` instead of the mode table, except
that in a tainted run (web or MCP content read) every write asks, whatever the mode (see
``runtime.permissions.decide``); with ``off`` the registry does not offer them, and with
``use_memory`` off on the conversation no memory tool is offered. Saved and updated items
get ``source="agent"`` and ``source_conversation`` from the context. A title or content
matching ``security.redact.contains_secret`` is refused with SECRET_REFUSED.
Results carry a ref ``("memory", id, title, "/agent/settings/")``.
"""

from agent.models.choices import MemoryKind, MemoryScope
from agent.tools.base import Risk, Tool, ToolContext, ToolResult

SECRET_REFUSED = ("Not saved: this looks like a password, key or token. Never store "
                  "secrets in memory.")
WRITE_TOOL_NAMES = ("memory_save", "memory_update", "memory_delete")

_TITLE = {"type": "string", "minLength": 1, "maxLength": 120, "description": "Short title."}
_CONTENT = {"type": "string", "minLength": 1, "maxLength": 2000,
            "description": "The note itself, self-contained."}
_KIND = {"type": "string", "enum": [kind.value for kind in MemoryKind],
         "description": "preference, fact or instruction."}
_MEMORY_ID = {"type": "integer", "minimum": 1, "description": "The id of the memory item."}


def _search(ctx: ToolContext, args: dict) -> ToolResult:
    """``memory.store.get_store().search(ctx.user, query, limit)``: items in full (id,
    scope, kind, title, content, pinned); updates ``use_count`` and ``last_used_at``."""
    raise NotImplementedError


def _save(ctx: ToolContext, args: dict) -> ToolResult:
    """Create an item. ``scope`` "workspace" needs a staff user (else an error result)."""
    raise NotImplementedError


def _update(ctx: ToolContext, args: dict) -> ToolResult:
    """Change the given fields of an item the user may write; others keep their values."""
    raise NotImplementedError


def _delete(ctx: ToolContext, args: dict) -> ToolResult:
    """Delete an item the user may write."""
    raise NotImplementedError


def _schema(properties, required=(), **extra):
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False, **extra}


TOOLS = (
    Tool("memory_search", "Search your long-term memory (notes about this user and "
         "workspace) by keywords. Returns matching items in full.",
         _schema({"query": {"type": "string", "minLength": 1, "maxLength": 200},
                  "limit": {"type": "integer", "minimum": 1, "maximum": 20}}, ("query",)),
         Risk.READ, "memory", _search),
    Tool("memory_save", "Save a durable note for later conversations: a preference, a fact "
         "or a standing instruction. Not for secrets or one-off details.",
         _schema({"title": _TITLE, "content": _CONTENT, "kind": _KIND,
                  "scope": {"type": "string", "enum": [s.value for s in MemoryScope],
                            "description": "user (default) or workspace (staff only)."},
                  "pinned": {"type": "boolean"}}, ("title", "content", "kind")),
         Risk.WRITE, "memory", _save),
    Tool("memory_update", "Change a memory item. Give only the fields to change.",
         _schema({"memory_id": _MEMORY_ID, "title": _TITLE, "content": _CONTENT,
                  "kind": _KIND, "pinned": {"type": "boolean"}}, ("memory_id",),
                 minProperties=2),
         Risk.WRITE, "memory", _update),
    Tool("memory_delete", "Delete a memory item that is wrong or no longer wanted.",
         _schema({"memory_id": _MEMORY_ID}, ("memory_id",)),
         Risk.WRITE, "memory", _delete),
)
