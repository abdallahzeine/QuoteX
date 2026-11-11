"""Run events: the transport log the chat page polls (SPEC 7.7). Contract stub.

Payloads, each with ``"v": EVENT_VERSION`` added by the writer:

    run.status              {"status"}
    message.start           {"seq", "role"}
    text.delta              {"text"}                 coalesced (see EventWriter.text)
    tool.start              {"tool_call_id", "name", "source", "risk", "arguments"}
    tool.approval_required  {"tool_call_id", "name", "risk", "arguments", "reason"}
    tool.end                {"tool_call_id", "status", "summary", "refs", "is_error"}
    message.end             {"seq", "usage"}
    context.compacted       {"upto_seq"}
    run.error               {"message", "retryable"}

``tool_call_id`` is the ``ToolCall`` row id, not the provider's tool_use id.
"""

import time
from datetime import datetime
from typing import Any, Callable

from agent.models import RunEvent
from agent.models.choices import EventType

EVENT_VERSION = 1


class EventWriter:
    """Appends ``RunEvent`` rows for one run with increasing ``seq``.

    One writer per ``advance`` call; it starts after the run's highest existing seq, so a
    resumed run continues the sequence. Not thread-safe: only the run's worker writes.
    """

    def __init__(self, run_id: int, *, flush_ms: int | None = None,
                 flush_chars: int | None = None, clock: Callable[[], float] = time.monotonic):
        """``flush_ms`` and ``flush_chars`` default to ``agent_conf.DELTA_FLUSH_MS`` (100)
        and ``DELTA_FLUSH_CHARS`` (200). ``clock`` returns seconds; tests pass a fake."""
        raise NotImplementedError

    def emit(self, type: EventType | str, **payload: Any) -> RunEvent:
        """Flush buffered text first, then append one event with ``payload | {"v": 1}``."""
        raise NotImplementedError

    def text(self, delta: str) -> None:
        """Buffer a text delta. Written as one ``text.delta`` event when ``flush_ms`` have
        passed since the last text.delta was written or ``flush_chars`` are buffered."""
        raise NotImplementedError

    def flush(self) -> None:
        """Write buffered text now, if any. Called by ``emit`` and at the end of a step."""
        raise NotImplementedError

    def status(self, status: str) -> RunEvent:
        """Shorthand for ``emit(EventType.RUN_STATUS, status=status)``."""
        raise NotImplementedError


def events_after(run_id: int, after: int = 0, limit: int = 500) -> list[RunEvent]:
    """Events of the run with ``seq > after``, in seq order, at most ``limit`` (the
    ``GET runs/<id>/events/?after=`` cursor, SPEC 12)."""
    raise NotImplementedError


def prune_events(*, older_than_days: int | None = None, now: datetime | None = None) -> int:
    """Delete events older than ``agent_conf.EVENT_RETENTION_DAYS`` (default 7) whose run
    is final. Returns the number deleted (SPEC 5)."""
    raise NotImplementedError
