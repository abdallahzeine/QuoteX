"""The agent's tables, all prefixed ``agent_`` (SPEC 5).

Foreign keys point only at ``auth.User`` and other agent tables. ERP records are
referenced by plain ``(kind, id, label)`` values.
"""

from .choices import ACTIVE_RUN_STATUSES, FINAL_RUN_STATUSES
from .connections import LLMConnection
from .conversations import Conversation, Message
from .mcp import McpServer
from .memory import MemoryItem
from .runs import Run, RunEvent, ToolCall
from .settings import AgentSettings, ToolPolicy
from .skills import Skill, SkillFile

__all__ = (
    "ACTIVE_RUN_STATUSES", "FINAL_RUN_STATUSES",
    "LLMConnection", "AgentSettings", "ToolPolicy", "Conversation", "Message",
    "Run", "ToolCall", "RunEvent", "McpServer", "Skill", "SkillFile", "MemoryItem",
)
