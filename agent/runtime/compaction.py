"""Summarise old messages when the window is nearly full (SPEC 7.4). Contract stub.

Called by the loop before ``context.build`` and once after a ``context_too_long`` error;
never on its own schedule. Messages are never deleted.
"""

from typing import Sequence

from agent.llm.base import LLMProvider
from agent.models import Conversation, Message, Run
from agent.runtime.events import EventWriter

SUMMARY_INSTRUCTIONS = (
    "Summarise the conversation so far for your own later use. Keep every fact, decision, "
    "record id and open task; drop pleasantries. Write plain text, at most 300 words."
)


def needs_compaction(conversation: Conversation, *, context_window: int,
                     threshold: float | None = None) -> bool:
    """True when ``context.estimate_input_tokens`` exceeds ``threshold`` (default
    ``agent_conf.COMPACTION_THRESHOLD``, 0.75) of ``context_window``."""
    raise NotImplementedError


def safe_boundary(messages: Sequence[Message], keep_last: int = 4) -> int | None:
    """The highest seq that can be summarised: at most all but the last ``keep_last``
    messages, moved earlier so that it never falls between an assistant message with
    tool_use blocks and the user message holding their results. None when nothing can be
    summarised. ``messages`` are the rows after the current ``summary_upto_seq``."""
    raise NotImplementedError


def compact(run: Run, provider: LLMProvider, *, context_window: int, events: EventWriter,
            force: bool = False) -> int | None:
    """Summarise up to ``safe_boundary`` with one model call (the existing summary and the
    messages up to the boundary, plus SUMMARY_INSTRUCTIONS, no tools).
    ``context_window`` is the run's ``ConnectionConfig.context_window`` (the connection's
    ``params``, else ``agent_conf.DEFAULT_CONTEXT_WINDOW``, filled in by
    ``llm.registry.connection_config``); it is passed to ``needs_compaction``. Stores
    ``conversation.summary`` and ``summary_upto_seq``, adds the call's usage to
    ``run.usage``, emits ``context.compacted`` and returns the new ``summary_upto_seq``.
    Without ``force`` it does nothing (returns None) unless ``needs_compaction``.
    Raises ProviderError from the summary call.
    """
    raise NotImplementedError
