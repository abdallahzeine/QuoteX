"""Tool calls of one assistant message: validate, authorise, execute, record (SPEC 7.2,
7.6, 8.1, 8.5). Contract stub.

Lifecycle of the ``tool_use`` blocks of one assistant message (``message_seq``):

1. ``resolve`` first decides every block that has no ``ToolCall`` row yet and records it:
   - a name in ``catalogue.denied`` (removed for a ``deny`` ToolPolicy): status
     ``denied``, decided_by POLICY, ``decision_reason`` "Tool policy: deny", source and
     risk from that Tool, and the error result ``POLICY_DENIED``; nothing is validated;
   - a name neither offered nor in ``catalogue.denied`` (source and risk stored as ""),
     ``invalid_arguments`` set, or arguments failing ``input_schema``
     (``tools.base.validate_arguments``: draft 2020-12 with format checking): status
     ``failed``, decided_by VALIDATION, and an error result telling the model what to
     fix. For ``invalid_arguments`` that is ``INVALID_ARGUMENTS`` with the raw text (cut
     to 500 characters): the adapters replay such a call with ``{}``, so this result is
     the only place the model sees what it sent;
   - ``permissions.decide`` DENY: ``denied``; ASK: ``pending_approval`` plus a
     ``tool.approval_required`` event; ALLOW: ``approved``.
2. If any call of the message is ``pending_approval``, ``resolve`` returns
   ``NEEDS_APPROVAL`` without executing anything.
3. Otherwise the approved calls run one at a time, in block order: status ``running``,
   ``tool.start``, the handler with a ``ToolContext`` (``cancelled`` reads
   ``Run.cancel_requested``), then ``succeeded``/``failed``, ``tool.end``. A handler
   exception is logged with the ToolCall id and becomes the error result "internal error".
   A call by a tool whose ``taints`` is true, or a result with ``tainted=True``, sets
   ``run.tainted``. Each call's outcome is saved on its row as soon as it is known, so a
   crash between calls loses nothing (``close_gaps`` rebuilds the answers from the rows).
   Before each automatically approved call, re-check permissions using current run taint.
   If it now needs approval, record ``pending_approval`` and ``tool.approval_required``,
   return ``NEEDS_APPROVAL``, and keep all completed outcomes for the next invocation.
   Explicit user approval is not re-checked. This also covers memory write tools.
   Before each call it re-reads ``Run.cancel_requested``; when set, it runs no further
   call, answers the message with ``close_gaps(conversation)`` (calls that finished keep
   their results, the rest get NOT_EXECUTED) and raises ``model_step.RunCancelled``.
4. One ``user`` message is appended holding a ``tool_result`` block for every block of the
   assistant message, in order. Result text is ``format_result`` of the ToolResult.
   Denied calls get an error result: ``DECLINED`` with the reason, or ``POLICY_DENIED``.

Every call that finishes emits exactly one ``tool.end`` (SPEC 7.7 fields), including
policy/user denial, unknown tools and invalid arguments, with no ``tool.start`` for
calls that never execute. Denials emit immediately when decided, including partial
approval batches. Terminal row changes and their events commit together.

``ToolCall.result`` stores the content when its rendered text fits
``max_tool_result_chars``, otherwise the truncated text (a string); ``refs`` holds the
``ObjectRef.to_json()`` list, ``result_summary`` the summary. ``result_block(row)``
rebuilds from a row the exact block the model received.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from agent.llm.types import ToolResultBlock, ToolUseBlock, content_from_json
from agent.models import Conversation, Run, ToolCall
from agent.runtime.events import EventWriter
from agent.runtime import _tool_history
from agent.runtime._messages import append
from agent.runtime._tool_execution import execute, record, reauthorize
from agent.runtime._tool_results import wrap
from agent.runtime.limits import effective_limits, truncate_result
from agent.tools.base import ToolResult, render_content
from agent.tools.registry import Catalogue

NOT_EXECUTED = "Not executed: the run was stopped."
INVALID_ARGUMENTS = ("The arguments were not a valid JSON object: {raw}\n"
                     "Call the tool again with the arguments as one JSON object.")
OUTCOME_UNKNOWN = "Outcome unknown: the run stopped while this call was running. " \
                  "Verify the record before retrying."
DECLINED = "The user declined this call: {reason}"  # reason "" gives "no reason given"
POLICY_DENIED = "Denied by workspace policy."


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
    last = conversation.messages.order_by('-seq').first()
    if last is not None and last.role == 'assistant':
        blocks = tuple(block for block in content_from_json(last.content)
                       if isinstance(block, ToolUseBlock))
        if blocks:
            return PendingToolUses(last.seq, blocks)
    return None


def resolve(run: Run, pending: PendingToolUses, *, catalogue: Catalogue,
            events: EventWriter) -> Outcome:
    """Run the lifecycle above for ``pending``. Never raises for a tool failure."""
    from agent.runtime.model_step import RunCancelled

    limit = effective_limits().max_tool_result_chars
    rows = []
    for block in pending.blocks:
        row = ToolCall.objects.filter(run=run, message_seq=pending.message_seq,
                                      tool_use_id=block.id).first()
        rows.append(row or record(run, pending.message_seq, block, catalogue, events, limit))
    if any(row.status == 'pending_approval' for row in rows):
        return Outcome.NEEDS_APPROVAL
    cancelled = lambda: Run.objects.filter(pk=run.pk, cancel_requested=True).exists()
    for row in rows:
        if cancelled():
            close_gaps(run.conversation)
            raise RunCancelled
        if row.status == 'approved':
            reauthorize(run, row, catalogue.get(row.name), catalogue, events)
            if row.status == 'pending_approval':
                return Outcome.NEEDS_APPROVAL
            execute(run, row, catalogue.get(row.name), events, limit, cancelled)
    if cancelled():
        close_gaps(run.conversation)
        raise RunCancelled
    append(run.conversation, 'user', [result_block(row) for row in rows])
    return Outcome.DONE


def apply_decisions(run: Run, decisions: Sequence[ApprovalDecision]) -> bool:
    """Record the user's decisions on ``pending_approval`` calls of ``run``: status
    ``approved`` or ``denied``, decided_by USER, ``decision_reason``; ``remember`` adds the
    tool name to ``conversation.grants``. Raises ValueError for an id that is not a pending
    call of this run. Returns True when no call of the run is still pending; the caller
    then submits the run again (``executor.submit``).
    A denied call gets ``finished_at`` and a ``tool.end`` immediately.
    """
    return _tool_history.apply_decisions(run, decisions)


def result_block(row: ToolCall) -> ToolResultBlock:
    """The block the model received (or would receive) for a decided or finished call:

    - ``succeeded`` or ``failed``: the stored ``result`` wrapped as ``format_result`` does,
      without cutting it again (it was cut when stored); ``is_error`` for ``failed``.
    - ``denied``: an error result, ``POLICY_DENIED`` when decided_by POLICY, else
      ``DECLINED`` with ``decision_reason``.

    Raises ValueError for any other status (the call has no outcome yet).
    """
    if row.status == 'denied':
        text = (POLICY_DENIED if row.decided_by == 'policy'
                else DECLINED.format(reason=row.decision_reason or 'no reason given'))
        return wrap(row.tool_use_id, text, True)
    if row.status in ('succeeded', 'failed'):
        return wrap(row.tool_use_id, render_content(row.result), row.status == 'failed',
                    row.source)
    raise ValueError(f'Tool call {row.id} has no outcome yet.')


def close_gaps(conversation: Conversation) -> int:
    """Answer the unanswered tool uses of the conversation's last assistant message so the
    history is valid for every provider (SPEC 7.6), keeping every real outcome.

    The ToolCall rows are found by conversation, the message's ``message_seq`` and
    ``tool_use_id`` (they may belong to an earlier run than the one now starting). For each
    unanswered block, in block order:

    - row ``succeeded``, ``failed`` or ``denied``: ``result_block(row)``; the row is
      unchanged. A write that finished before a crash keeps its result, so the model does
      not repeat it.
    - row ``running``: the row becomes ``failed`` with ``error`` and result
      ``OUTCOME_UNKNOWN`` and ``finished_at``; the block is that error result.
    - row ``pending_approval`` or ``approved``, or no row (never started): the row, if any,
      becomes ``failed`` with ``NOT_EXECUTED``; the block is that error result.

    Appends one ``user`` message with those blocks and returns how many blocks it answered
    (0 and no message when there is no gap). Emits ``tool.end`` for each newly finished
    call; missing audit rows are created on the latest run when one exists. Previously
    terminal rows emit nothing again. Called by ``runs.send_message`` before the new user message is stored, by
    ``runs.resume`` before the run is queued again, and by ``resolve`` when it stops for a
    cancellation.
    """
    return _tool_history.close_gaps(conversation)


def format_result(tool_use_id: str, result: ToolResult, *, limit: int,
                  source: str = '') -> ToolResultBlock:
    """The block the model receives for ``result``.

    Text is ``render_content(result.content)`` cut with ``limits.truncate_result``, wrapped
    as ``TOOL_OUTPUT_NOTICE`` + newline + ``<tool_output>`` ... ``</tool_output>`` (any
    ``</tool_output>`` inside the text is escaped), so output stays delimited (SPEC 14).
    ``is_error`` is copied from the result. A successful result of a ``source="skill"`` tool
    is framed with ``SKILL_OUTPUT_NOTICE`` and ``<skill_instructions>`` instead: staff-written
    instruction, not data.
    """
    return wrap(tool_use_id, truncate_result(render_content(result.content), limit),
                result.is_error, source)
