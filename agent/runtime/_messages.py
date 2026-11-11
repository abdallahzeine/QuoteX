"""Message persistence shared by the harness; callers own the conversation's worker."""

from agent.llm.types import content_to_json
from agent.models import Message


def next_seq(conversation):
    return (conversation.messages.order_by('-seq').values_list('seq', flat=True).first() or 0) + 1


def append(conversation, role, blocks, *, usage=None, seq=None):
    return Message.objects.create(conversation=conversation, seq=seq or next_seq(conversation),
                                  role=role, content=content_to_json(blocks), usage=usage or {})
