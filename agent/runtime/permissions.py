"""The permission decision for one tool call (SPEC 8.5, 11.2). Contract stub.

A pure function: no database access. The dispatcher gathers the inputs.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Collection

from agent.models.choices import DecisionSource, McpApproval, MemoryWriteMode, PermissionMode, PolicyRule
from agent.tools.base import Risk, Tool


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
    policy = _value(policy)
    risk = tool.risk
    is_memory_write = tool.source == "memory" and risk == Risk.WRITE
    if policy == PolicyRule.DENY:
        return _result(Decision.DENY, DecisionSource.POLICY, f"{tool.name} is denied by the tool policy.")
    if tainted and (risk == Risk.DESTRUCTIVE or is_memory_write):
        return _result(Decision.ASK, DecisionSource.TAINT,
                       "This run has read web or MCP content, so this action needs your approval.")
    if policy in (PolicyRule.ASK, PolicyRule.ALLOW):
        decision = Decision(policy)
        return _result(decision, DecisionSource.POLICY, f"The tool policy for {tool.name} is {policy}.")
    if tool.name in grants:
        return _result(Decision.ALLOW, DecisionSource.GRANT,
                       f"You allowed {tool.name} for this conversation.")
    if is_memory_write:
        return _memory_write(tool, _value(memory_write_mode))
    if tool.source.startswith("mcp:"):
        approval = _value(server_approval)
        decision = Decision.ALLOW if approval == McpApproval.AUTO else Decision.ASK
        return _result(decision, DecisionSource.SERVER,
                       f"The MCP server's approval setting is {approval or 'ask'}.")
    mode = _value(mode)
    decision = Decision.ASK if risk in _ASKING[mode] else Decision.ALLOW
    return _result(decision, DecisionSource.MODE, f"Permission mode {mode}, {risk.value} tool.")


_ASKING = {
    PermissionMode.ASK: (Risk.WRITE, Risk.DESTRUCTIVE),
    PermissionMode.AUTO: (Risk.DESTRUCTIVE,),
    PermissionMode.FULL_AUTO: (),
}


def _value(value):
    return value.value if isinstance(value, Enum) else value


def _result(decision: Decision, source: DecisionSource, reason: str) -> PermissionResult:
    return PermissionResult(decision, source, reason)


def _memory_write(tool: Tool, write_mode: str) -> PermissionResult:
    if write_mode == MemoryWriteMode.OFF:
        return _result(Decision.DENY, DecisionSource.MEMORY_MODE, "Memory writes are turned off.")
    decision = Decision.ASK if write_mode == MemoryWriteMode.ASK else Decision.ALLOW
    return _result(decision, DecisionSource.MEMORY_MODE, f"Memory write mode is {write_mode}.")
