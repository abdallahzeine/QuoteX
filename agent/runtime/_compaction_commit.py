"""Short rollback-safe compaction publication; never wraps provider I/O in a retry."""
from django.db import transaction

from agent.llm.base import ProviderError
from agent.llm.types import Usage
from agent.models import Conversation, Run
from agent.runtime._db import retry_locked
from agent.runtime.model_step import RunCancelled


def snapshot(rows):
    return [(row.pk, row.seq, row.role, row.content, row.usage) for row in rows]


@retry_locked
@transaction.atomic
def commit(run, state, boundary, summary, usage, events):
    current = Run.objects.select_for_update().get(pk=run.pk)
    if current.cancel_requested:
        raise RunCancelled
    conversation = Conversation.objects.select_for_update().get(pk=current.conversation_id)
    rows = conversation.messages.filter(seq__gt=state[1]).order_by('seq')
    if ((conversation.summary, conversation.summary_upto_seq, snapshot(rows), current.status)
            != state):
        raise ProviderError('bad_request', 'Conversation changed during compaction; retry the run.')
    conversation.summary, conversation.summary_upto_seq = summary, boundary
    conversation.save(update_fields=['summary', 'summary_upto_seq'])
    current.usage = (Usage.from_json(current.usage) + usage).to_json()
    current.save(update_fields=['usage'])
    events.emit('context.compacted', upto_seq=boundary)
    run.usage = current.usage
