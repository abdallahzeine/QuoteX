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

from agent.llm.types import Message, ModelRequest, SystemPart
from agent.models import AgentSettings, Conversation, Run
from agent.tools.registry import Catalogue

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
    raise NotImplementedError


def message_window(conversation: Conversation) -> list[Message]:
    """The summary message (if any) and the messages after ``summary_upto_seq``."""
    raise NotImplementedError


def build(run: Run, *, catalogue: Catalogue, settings: AgentSettings | None = None,
          now: datetime | None = None) -> ModelRequest:
    """The request for the next model call of ``run``: ``conversation.model`` (empty means
    the connection default), system parts, window, tools, and ``max_output_tokens`` /
    ``params`` left to the connection (None / {}). The adapter then uses
    ``ConnectionConfig.max_output_tokens``, which ``llm.registry.connection_config`` fills
    from the connection's ``params`` or ``agent_conf.DEFAULT_MAX_OUTPUT_TOKENS``."""
    raise NotImplementedError


def estimate_input_tokens(conversation: Conversation) -> WindowEstimate:
    """SPEC 7.4 estimate of the next request's input size."""
    raise NotImplementedError
