"""One model call: stream, emit events, persist the assistant message (SPEC 6.5, 7.2).
Contract stub.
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

    - Emits ``message.start`` (seq, role "assistant") before the first event, forwards each
      TextDelta to ``events.text``, and emits ``message.end`` (seq, usage) at the end.
    - Persists the Completed message as the conversation's next ``Message`` with its usage,
      adds the usage to ``run.usage`` (``Usage.to_json`` totals) and increments
      ``run.steps`` (also when the call failed after it was sent).
    - Between stream events it re-reads ``Run.cancel_requested``; when set, it stores any
      text streamed so far as the assistant message (no tool uses) and raises RunCancelled.
    - A retryable ProviderError is retried twice, waiting ``agent_conf.RETRY_BACKOFF_S``
      (2 s, then 6 s) via ``time.sleep``; a retry discards the partial attempt and emits
      ``run.error`` with ``retryable: true``. Any other ProviderError, or the third
      failure, propagates unchanged (``context_too_long`` is handled by the loop).
    """
    raise NotImplementedError
