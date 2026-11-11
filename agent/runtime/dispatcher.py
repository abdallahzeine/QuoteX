"""Tool calls of one assistant message: validate, authorise, execute, record (SPEC 7.2,
7.6, 8.1, 8.5). Contract stub.

Lifecycle of the ``tool_use`` blocks of one assistant message (``message_seq``):

1. ``resolve`` first decides every block that has no ``ToolCall`` row yet and records it:
   - unknown name, ``invalid_arguments`` set, or arguments failing ``input_schema``
     (``tools.base.validate_arguments``: draft 2020-12 with format checking): status ``failed``, decided_by VALIDATION, and an
     error result telling the model what to fix. For ``invalid_arguments`` that is
     ``INVALID_ARGUMENTS`` with the raw text (cut to 500 characters): the adapters replay
     such a call with ``{}``, so this result is the only place the model sees what it sent;
   - ``permissions.decide`` DENY: ``denied``; ASK: ``pending_approval`` plus a
     ``tool.approval_required`` event; ALLOW: ``approved``.
2. If any call of the message is ``pending_approval``, ``resolve`` returns
   ``NEEDS_APPROVAL`` without executing anything.
3. Otherwise the approved calls run one at a time, in block order: status ``running``,
   ``tool.start``, the handler with a ``ToolContext`` (``cancelled`` reads
   ``Run.cancel_requested``), then ``succeeded``/``failed``, ``tool.end``. A handler
   exception is logged with the ToolCall id and becomes the error result "internal error".
   A call by a tool whose ``taints`` is true, or a result with ``tainted=True``, sets
   ``run.tainted``.
4. One ``user`` message is appended holding a ``tool_result`` block for every block of the
   assistant message, in order. Result text is ``format_result`` of the ToolResult.
   Denied calls get an error result: "The user declined this call: <reason>" or
   "Denied by workspace policy."

``ToolCall.result`` stores the truncated content, ``refs`` the ``ObjectRef.to_json()``
list, ``result_summary`` the summary.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from agent.llm.types import ToolResultBlock, ToolUseBlock
from agent.models import Conversation, Run
from agent.runtime.events import EventWriter
from agent.tools.base import ToolResult
from agent.tools.registry import Catalogue

NOT_EXECUTED = "Not executed: the run was stopped."
INVALID_ARGUMENTS = ("The arguments were not a valid JSON object: {raw}\n"
                     "Call the tool again with the arguments as one JSON object.")
OUTCOME_UNKNOWN = "Outcome unknown: the run stopped while this call was running. " \
                  "Verify the record before retrying."


class Outcome(str, Enum):
    DONE = "done"  # every call of the message has a result; the results message was added
    NEEDS_APPROVAL = "needs_approval"  # at least one call waits for the user


@dataclass(frozen=True)
class PendingToolUses:
    message_seq: int  # seq of the assistant message holding the blocks
    blocks: tuple[ToolUseBlock, ...]  # its tool_use blocks that have no result yet


@dataclass(frozen=True)
class ApprovalDecision:
    """One entry of ``POST runs/<id>/approvals/`` (SPEC 12)."""

    tool_call_id: int
    approve: bool
    remember: bool = False  # approve and add the tool to Conversation.grants
    reason: str = ""


def pending_tool_uses(conversation: Conversation) -> PendingToolUses | None:
    """The last message's unanswered tool uses, when the last message is an assistant
    message with tool_use blocks and no later message answers them; else None."""
    raise NotImplementedError


def resolve(run: Run, pending: PendingToolUses, *, catalogue: Catalogue,
            events: EventWriter) -> Outcome:
    """Run the lifecycle above for ``pending``. Never raises for a tool failure."""
    raise NotImplementedError


def apply_decisions(run: Run, decisions: Sequence[ApprovalDecision]) -> bool:
    """Record the user's decisions on ``pending_approval`` calls of ``run``: status
    ``approved`` or ``denied``, decided_by USER, ``decision_reason``; ``remember`` adds the
    tool name to ``conversation.grants``. Raises ValueError for an id that is not a pending
    call of this run. Returns True when no call of the run is still pending; the caller
    then submits the run again (``executor.submit``).
    """
    raise NotImplementedError


def close_gaps(run: Run) -> int:
    """Answer the unanswered tool uses of the conversation's last assistant message so the
    history is valid for every provider (SPEC 7.6).

    A call whose ToolCall is ``running`` becomes ``failed`` with OUTCOME_UNKNOWN; every
    other unanswered block gets an error result NOT_EXECUTED (its ToolCall, if any, becomes
    ``failed``). Appends one ``user`` message with those results and returns the number of
    blocks answered (0 and no message when there is no gap). Called by ``loop.advance`` when
    it resumes an ``interrupted`` run, and before a new user message is stored.
    """
    raise NotImplementedError


def format_result(tool_use_id: str, result: ToolResult, *, limit: int) -> ToolResultBlock:
    """The block the model receives for ``result``.

    Text is ``render_content(result.content)`` cut with ``limits.truncate_result``, wrapped
    as ``TOOL_OUTPUT_NOTICE`` + newline + ``<tool_output>`` ... ``</tool_output>`` (any
    ``</tool_output>`` inside the text is escaped), so output stays delimited (SPEC 14).
    ``is_error`` is copied from the result.
    """
    raise NotImplementedError
