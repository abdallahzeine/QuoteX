"""The permission decision for one tool call (SPEC 8.5, 11.2). Contract stub.

A pure function: no database access. The dispatcher gathers the inputs.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Collection

from agent.models.choices import DecisionSource, McpApproval, MemoryWriteMode, PermissionMode, PolicyRule
from agent.tools.base import Tool


class Decision(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class PermissionResult:
    decision: Decision
    decided_by: DecisionSource
    reason: str  # one line for ToolCall.decision_reason and the approval prompt


def decide(tool: Tool, mode: PermissionMode | str, policy: PolicyRule | str | None,
           grants: Collection[str], tainted: bool, *,
           server_approval: McpApproval | str | None = None,
           memory_write_mode: MemoryWriteMode | str = MemoryWriteMode.AUTO) -> PermissionResult:
    """Decide whether a call runs, waits for the user, or is refused.

    A memory write tool is one with source "memory" and risk WRITE
    (``memory_tools.WRITE_TOOL_NAMES``). First match wins (SPEC 8.5, 11.2):

    1. ``policy == "deny"``: DENY, decided_by POLICY.
    2. ``tainted`` and (``tool.risk == DESTRUCTIVE`` or a memory write tool): ASK,
       decided_by TAINT, whatever the mode, ``memory_write_mode``, policy or grants. Text
       injected by a web page or MCP server must not be able to plant a durable memory
       (read back into every later prompt) without the user seeing it.
    3. ``policy`` ``"ask"`` or ``"allow"``: that, decided_by POLICY.
    4. ``tool.name in grants``: ALLOW, decided_by GRANT.
    5. Memory write tools follow ``memory_write_mode``: ``auto`` ALLOW, ``ask`` ASK
       (decided_by MEMORY_MODE). ``off`` never reaches here because the registry does not
       offer them; treat it as DENY.
    6. MCP tools (source "mcp:<slug>") follow ``server_approval``: ``auto`` ALLOW, ``ask``
       or None ASK (decided_by SERVER).
    7. The mode table (decided_by MODE):

       ============  =====  =====  ===========  ========
       mode          READ   WRITE  DESTRUCTIVE  EXTERNAL
       ============  =====  =====  ===========  ========
       ask           allow  ask    ask          allow
       auto          allow  allow  ask          allow
       full_auto     allow  allow  allow        allow
       ============  =====  =====  ===========  ========
    """
    raise NotImplementedError
