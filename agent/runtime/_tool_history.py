"""Repair open tool messages and transactionally record approval batches."""

from django.db import transaction
from django.utils import timezone

from agent.models import Conversation, ToolCall
from agent.runtime._messages import append
from agent.runtime._tool_results import emit_end, stop, wrap


@transaction.atomic
def close_gaps(conversation):
    from agent.runtime.dispatcher import (NOT_EXECUTED, OUTCOME_UNKNOWN, pending_tool_uses,
                                           result_block)

    pending = pending_tool_uses(conversation)
    if pending is None:
        return 0
    rows = {row.tool_use_id: row for row in ToolCall.objects.filter(
        run__conversation=conversation, message_seq=pending.message_seq).order_by('id')}
    results = []
    for block in pending.blocks:
        row = rows.get(block.id)
        if row is None:
            run = conversation.runs.order_by('-created_at', '-id').first()
            if run is None:
                results.append(wrap(block.id, NOT_EXECUTED, True))
                continue
            row = ToolCall.objects.create(
                run=run, message_seq=pending.message_seq, tool_use_id=block.id,
                name=block.name, arguments=dict(block.input), status='approved')
        if row.status not in ('succeeded', 'failed', 'denied'):
            stop(row, OUTCOME_UNKNOWN if row.status == 'running' else NOT_EXECUTED)
            emit_end(row)
        results.append(result_block(row))
    append(conversation, 'user', results)
    return len(results)


@transaction.atomic
def apply_decisions(run, decisions):
    conversation = Conversation.objects.select_for_update().get(pk=run.conversation_id)
    pending = {row.id: row for row in ToolCall.objects.select_for_update().filter(
        run=run, status='pending_approval')}
    ids = [decision.tool_call_id for decision in decisions]
    if len(ids) != len(set(ids)) or any(pk not in pending for pk in ids):
        raise ValueError('Every decision must name a pending call of this run exactly once.')
    grants = list(conversation.grants)
    for decision in decisions:
        row = pending[decision.tool_call_id]
        row.status = 'approved' if decision.approve else 'denied'
        row.decided_by, row.decision_reason = 'user', decision.reason
        if not decision.approve:
            row.finished_at = timezone.now()
        row.save(update_fields=['status', 'decided_by', 'decision_reason', 'finished_at'])
        if not decision.approve:
            emit_end(row)
        if decision.approve and decision.remember and row.name not in grants:
            grants.append(row.name)
    conversation.grants = grants
    conversation.save(update_fields=['grants'])
    run.conversation = conversation
    return not ToolCall.objects.filter(run=run, status='pending_approval').exists()
