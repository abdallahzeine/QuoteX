"""One model call: stream, emit events, persist the assistant message (SPEC 6.5, 7.2).
Contract stub.

Events a reader sees for one call: ``message.start`` {seq, role "assistant"}, any
``text.delta``, then ``message.end`` {seq, usage} once the message is stored. ``seq`` is
the seq the message will be stored with. A ``message.start`` with no ``message.end``
for its seq means nothing was stored: after a retry (``run.error`` with ``retryable``
true, then a new ``message.start`` with the same seq) the reader discards the text it
collected for that seq and starts over; after a cancellation with no text
(``run.status`` "cancelled" follows) it drops the open message.
"""

from dataclasses import dataclass

from agent.llm.base import LLMProvider
from agent.llm.types import Message, ModelRequest, StopReason, Usage
from agent.models import Run
from agent.runtime.events import EventWriter


class RunCancelled(Exception):
    """Raised when ``run.cancel_requested`` is seen between stream events."""


@dataclass(frozen=True)
class StepResult:
    message: Message
    message_seq: int
    stop_reason: StopReason
    usage: Usage


def run(run: Run, request: ModelRequest, *, provider: LLMProvider,
        events: EventWriter) -> StepResult:
    """Call ``provider.stream(request)`` and persist the outcome.

    - ``run.steps`` is incremented once per call of this function, before the first
      attempt, whatever happens next: a step is one model step, and retries inside it do
      not count as steps.
    - Each attempt emits ``message.start`` (seq, role "assistant") before its first event
      and forwards each TextDelta to ``events.text``.
    - On Completed: persists the message as the conversation's next ``Message`` with its
      usage, adds the usage to ``run.usage`` (``Usage.to_json`` totals), flushes and emits
      ``message.end`` (seq, usage). The stop reason is returned as it is; the loop decides
      what it means (``loop`` module docstring).
    - Between stream events it re-reads ``Run.cancel_requested``; when set: if this
      attempt streamed any text, stores it as the assistant message (no tool uses, empty
      usage) and emits ``message.end``; with no text it stores nothing (never an empty
      assistant message) and emits no ``message.end``. Then raises RunCancelled.
    - A retryable ProviderError is retried twice, waiting ``agent_conf.RETRY_BACKOFF_S``
      (2 s, then 6 s) via ``time.sleep``. A retry discards the partial attempt (nothing is
      stored), flushes, emits ``run.error`` with ``retryable: true``, and the next attempt
      emits ``message.start`` again with the same seq. Any other ProviderError, or the
      third failure, propagates unchanged (``context_too_long`` is handled by the loop).
    """
    raise NotImplementedError
