"""Explicit allowlists for API payloads; encrypted columns never cross HTTP."""
from agent.security.redact import redact, SENSITIVE_KEY_RE, MASK
from agent.models import ToolCall


def fields(row, names):
    return {name: getattr(row, name) for name in names.split()}


def tool_call(row):
    return sanitize(fields(row, 'id run_id message_seq tool_use_id name source risk arguments status result_summary result refs error decided_by decision_reason created_at started_at finished_at'))


def run(row):
    data = fields(row, 'id conversation_id status steps usage error cancel_requested tainted created_at started_at finished_at')
    data['pending_approvals'] = [tool_call(call) for call in row.tool_calls.filter(status='pending_approval')]
    return sanitize(data)


def message(row):
    data = fields(row, 'id seq role content usage created_at')
    ids = [block.get('id') for block in row.content if block.get('type') == 'tool_use']
    data['tool_calls'] = [tool_call(call) for call in ToolCall.objects.filter(
        run__conversation=row.conversation, message_seq=row.seq, tool_use_id__in=ids)]
    return sanitize(data)


def sanitize(value):
    """Redact secrets while preserving canonical numeric usage counters."""
    counts = {'input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens'}
    if isinstance(value, dict):
        return {key: (item if key in counts and type(item) is int else
                      MASK if SENSITIVE_KEY_RE.search(str(key)) else sanitize(item))
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    return redact(value) if isinstance(value, str) else value
