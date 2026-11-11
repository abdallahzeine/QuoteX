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
from math import ceil
import time

from agent.conf import agent_conf
from agent.llm.base import LLMProvider, ProviderError
from agent.llm.types import Completed, Message, ModelRequest, StopReason, TextBlock, TextDelta, Usage
from agent.models import Run
from agent.runtime.events import EventWriter
from agent.runtime._messages import append, next_seq


class RunCancelled(Exception):
    """Raised when cancellation is seen before attempts, during waits or streaming."""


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
      (2 s, then 6 s) in sleeps of at most 100 ms, checking Stop before and after each
      sleep and before every attempt, including the first. A retry discards the partial attempt (nothing is
      stored), flushes, emits ``run.error`` with ``retryable: true``, and the next attempt
      emits ``message.start`` again with the same seq. Any other ProviderError, or the
      third failure, propagates unchanged (``context_too_long`` is handled by the loop).
    """
    run.steps += 1
    run.save(update_fields=['steps'])
    seq = next_seq(run.conversation)
    waits = agent_conf.RETRY_BACKOFF_S
    for attempt in range(3):
        _check_cancelled(run)
        try:
            return _attempt(run, request, provider, events, seq)
        except ProviderError as error:
            if not error.retryable or attempt == 2:
                raise
            events.emit('run.error', message=error.message, retryable=True)
            _backoff(run, waits[attempt])


def _check_cancelled(run):
    if Run.objects.filter(pk=run.pk, cancel_requested=True).exists():
        raise RunCancelled


def _backoff(run, seconds):
    for tick in range(ceil(seconds / .1)):
        _check_cancelled(run)
        time.sleep(min(.1, seconds - tick * .1))
        _check_cancelled(run)


def _attempt(run, request, provider, events, seq):
    events.emit('message.start', seq=seq, role='assistant')
    text = []
    stream = provider.stream(request)
    try:
        for event in stream:
            if Run.objects.filter(pk=run.pk, cancel_requested=True).exists():
                if any(text):
                    _persist(run, Message('assistant', [TextBlock(''.join(text))]),
                             {}, events, seq)
                raise RunCancelled
            if isinstance(event, TextDelta):
                text.append(event.text)
                events.text(event.text)
            elif isinstance(event, Completed):
                usage = event.usage.to_json()
                _persist(run, event.message, usage, events, seq)
                return StepResult(event.message, seq, event.stop_reason, event.usage)
        raise ProviderError('bad_request', 'The provider stream ended without a completed response.')
    finally:
        if hasattr(stream, 'close'):
            stream.close()
        events.flush()


def _persist(run, message, usage, events, seq):
    append(run.conversation, 'assistant', message.content, usage=usage, seq=seq)
    if usage:
        run.usage = (Usage.from_json(run.usage) + Usage.from_json(usage)).to_json()
        run.save(update_fields=['usage'])
    events.emit('message.end', seq=seq, usage=usage)
