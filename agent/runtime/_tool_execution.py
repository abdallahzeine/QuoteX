"""Validate new calls and execute approved handlers without leaking handler errors."""

import logging

from django.db import transaction
from django.utils import timezone
from jsonschema import ValidationError

from agent.models import ToolCall
from agent.runtime import permissions
from agent.runtime._tool_results import emit_end, store
from agent.tools.base import ToolContext, ToolResult, validate_arguments

logger = logging.getLogger('agent')


@transaction.atomic
def record(run, message_seq, block, catalogue, events, limit):
    from agent.runtime.dispatcher import INVALID_ARGUMENTS

    tool = catalogue.get(block.name) or catalogue.denied.get(block.name)
    row = ToolCall.objects.create(
        run=run, message_seq=message_seq, tool_use_id=block.id, name=block.name,
        source=tool.source if tool else '', risk=tool.risk if tool else '',
        arguments=dict(block.input), status='approved')
    if block.name in catalogue.denied:
        row.status, row.decided_by, row.decision_reason = 'denied', 'policy', 'Tool policy: deny'
        row.finished_at = timezone.now()
    else:
        error = _validation(tool, block, INVALID_ARGUMENTS)
        if error:
            row.decided_by = 'validation'
            store(row, ToolResult(error, is_error=True, summary=error), limit)
            emit_end(row, events)
            return row
        decision = permissions.decide(
            tool, run.conversation.permission_mode, catalogue.policies.get(tool.name),
            run.conversation.grants, run.tainted,
            server_approval=catalogue.server_approval.get(tool.source),
            memory_write_mode=catalogue.memory_write_mode)
        row.decided_by, row.decision_reason = decision.decided_by, decision.reason
        row.status = {'allow': 'approved', 'ask': 'pending_approval', 'deny': 'denied'}[decision.decision]
        if row.status == 'denied':
            row.finished_at = timezone.now()
    row.save()
    if row.status == 'pending_approval':
        events.emit('tool.approval_required', tool_call_id=row.id, name=row.name,
                    risk=row.risk, arguments=row.arguments, reason=row.decision_reason)
    elif row.status == 'denied':
        emit_end(row, events)
    return row


def _validation(tool, block, invalid_template):
    if tool is None:
        return f'Unknown or unavailable tool: {block.name}. Choose an offered tool.'
    if block.invalid_arguments is not None:
        return invalid_template.format(raw=block.invalid_arguments[:500])
    try:
        validate_arguments(tool.input_schema, dict(block.input))
    except ValidationError as error:
        return f'Invalid arguments for {block.name}: {error.message}'
    except Exception:  # a schema the validator cannot run (unknown type, bad pattern, bad $ref)
        logger.exception('The input schema of %s cannot be used', block.name)
        return f'Cannot check the arguments of {block.name}: its input schema is unusable.'
    return ''


def execute(run, row, tool, events, limit, cancelled):
    row.status = 'running'
    row.started_at = timezone.now()
    row.save(update_fields=['status', 'started_at'])
    events.emit('tool.start', tool_call_id=row.id, name=row.name, source=row.source,
                risk=row.risk, arguments=row.arguments)
    # Persist external taint before invoking a handler, including a handler that fails.
    if tool is not None and tool.taints:
        _taint(run)
    ctx = ToolContext(run.conversation.owner, run.conversation_id, run.id, row.id, cancelled)
    try:
        result = (tool.handler(ctx, row.arguments) if tool is not None
                  else ToolResult.error('The tool is no longer available.'))
    except Exception:
        logger.exception('Tool call %s failed', row.id)
        result = ToolResult.error('internal error')
    if result.tainted:
        _taint(run)
    with transaction.atomic():
        store(row, result, limit)
        emit_end(row, events)


def reauthorize(run, row, tool, catalogue, events):
    """Recheck automatic approval against current taint; explicit user approval stands."""
    if row.decided_by == 'user' or tool is None:
        return
    run.refresh_from_db(fields=['tainted'])
    decision = permissions.decide(
        tool, run.conversation.permission_mode, catalogue.policies.get(tool.name),
        run.conversation.grants, run.tainted,
        server_approval=catalogue.server_approval.get(tool.source),
        memory_write_mode=catalogue.memory_write_mode)
    if decision.decision == permissions.Decision.ASK:
        row.status = 'pending_approval'
        row.decided_by, row.decision_reason = decision.decided_by, decision.reason
        row.save(update_fields=['status', 'decided_by', 'decision_reason'])
        events.emit('tool.approval_required', tool_call_id=row.id, name=row.name,
                    risk=row.risk, arguments=row.arguments, reason=row.decision_reason)


def _taint(run):
    run.tainted = True
    run.save(update_fields=['tainted'])
