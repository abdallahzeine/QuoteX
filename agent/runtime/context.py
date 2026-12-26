"""System prompt and message window for a model call (SPEC 7.3). Contract stub.

Persists nothing. System parts, in this order (stable ones first, so the prefix caches):

1. ``prompts.system.BASE_INSTRUCTIONS``            stable
2. ``prompts.system.ERP_PRIMER``                   stable
3. ``AgentSettings.custom_instructions`` (if any)  stable
4. Skill index: ``skills.registry.skill_index()`` (if any skill is enabled)   stable
5. Memory: ``memory.store.get_store().for_prompt(owner).render()`` when the
   conversation uses memory and there is something to show                   stable
6. Volatile tail: current date and time (ISO, with weekday) and the user's name
                                                    stable=False

Empty parts are left out. Tools come from ``catalogue.specs()`` (sorted by source, name).

Message window: when ``conversation.summary`` is set, a ``user`` message whose first
block is ``TextBlock(SUMMARY_PREFIX + summary)``; then every message with
``seq > summary_upto_seq`` in seq order. When the first of those is also a ``user``
message, its blocks are appended to the summary message instead of following it.
"""

from dataclasses import dataclass
from datetime import datetime
import math

from django.utils import timezone

from agent.llm.types import (Message, ModelRequest, SystemPart, TextBlock,
                             block_to_json, content_from_json)
from agent.models import AgentSettings, Conversation, Run
from agent.tools.registry import Catalogue
from agent.prompts.system import BASE_INSTRUCTIONS, ERP_PRIMER
from agent.skills import registry as skills
from agent.memory import store
from agent.tools.base import render_content

SUMMARY_PREFIX = "Summary of the earlier conversation:\n"


@dataclass(frozen=True)
class WindowEstimate:
    """SPEC 7.4: the last assistant message's reported input tokens plus one token per
    four characters of message content added after it."""

    input_tokens: int
    since_seq: int  # seq of the assistant message whose usage the estimate starts from


def system_parts(conversation: Conversation, *, settings: AgentSettings,
                 now: datetime) -> list[SystemPart]:
    """Parts 1 to 6 above for ``conversation`` and its owner."""
    parts = [SystemPart(BASE_INSTRUCTIONS), SystemPart(ERP_PRIMER)]
    optional = [settings.custom_instructions, skills.skill_index(settings=settings)]
    if conversation.use_memory:
        optional.append(store.get_store().for_prompt(conversation.owner).render())
    parts.extend(SystemPart(text) for text in optional if text.strip())
    owner = conversation.owner
    name = owner.get_full_name() or owner.get_username()
    parts.append(SystemPart(f'Current time: {now.isoformat()} ({now:%A}). User: {name}.',
                            stable=False))
    return parts


def message_window(conversation: Conversation) -> list[Message]:
    """The summary message (if any) and the messages after ``summary_upto_seq``."""
    messages = [Message(row.role, content_from_json(row.content)) for row in
                conversation.messages.filter(seq__gt=conversation.summary_upto_seq)
                .order_by('seq')]
    if conversation.summary:
        blocks = [TextBlock(SUMMARY_PREFIX + conversation.summary)]
        if messages and messages[0].role == 'user':
            blocks.extend(messages.pop(0).content)
        messages.insert(0, Message('user', blocks))
    return messages


def build(run: Run, *, catalogue: Catalogue, settings: AgentSettings | None = None,
          now: datetime | None = None) -> ModelRequest:
    """The request for the next model call of ``run``: ``conversation.model`` (empty means
    the connection default), system parts, window, tools, and ``max_output_tokens`` /
    ``params`` left to the connection (None / {}) except ``thinking`` when the conversation
    sets a thinking level (``ThinkingLevel``). The adapter then uses
    ``ConnectionConfig.max_output_tokens``, which ``llm.registry.connection_config`` fills
    from the connection's ``params`` or ``agent_conf.DEFAULT_MAX_OUTPUT_TOKENS``."""
    conversation = run.conversation
    return ModelRequest(
        model=conversation.connection.model_for(conversation.model),
        system=system_parts(conversation,
                            settings=settings if settings is not None else AgentSettings.load(),
                            now=now or timezone.now()),
        messages=message_window(conversation), tools=catalogue.specs(),
        params=thinking_params(conversation))


def thinking_params(conversation: Conversation) -> dict:
    """``thinking`` and, from the model's cached metadata, ``thinking_style`` (how the
    adapter must ask for it), or {} when the conversation leaves thinking to the model."""
    if not conversation.thinking:
        return {}
    details = conversation.connection.model_info(conversation.model).get('details') or {}
    style = details.get('thinking_style') if isinstance(details, dict) else None
    return {'thinking': conversation.thinking, **({'thinking_style': style} if style else {})}


def estimate_input_tokens(conversation: Conversation) -> WindowEstimate:
    """SPEC 7.4 estimate of the next request's input size."""
    rows = list(conversation.messages.filter(seq__gt=conversation.summary_upto_seq)
                .order_by('seq'))
    last = next((row for row in reversed(rows)
                 if row.role == 'assistant' and 'input_tokens' in row.usage), None)
    since_seq = last.seq if last else 0
    base = int(last.usage.get('input_tokens') or 0) if last else 0
    chars = sum(_content_chars(row.content) for row in rows if row.seq > since_seq)
    if not last:
        chars += len(conversation.summary)
    return WindowEstimate(base + math.ceil(chars / 4), since_seq)


def _content_chars(content):
    total = 0
    for block in content_from_json(content):
        if isinstance(block, TextBlock):
            total += len(block.text)
        else:
            total += len(render_content(block_to_json(block)))
    return total
