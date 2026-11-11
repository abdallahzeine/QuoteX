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
Every finished call has ``tool.end``, including denials, validation failures and gap
repair, even when no ``tool.start`` was emitted.
"""

import time
from datetime import datetime, timedelta
from typing import Any, Callable

from django.db import transaction
from agent.models import Run, RunEvent
from django.utils import timezone

from agent.conf import agent_conf
from agent.runtime._db import retry_locked
from agent.models.choices import EventType, FINAL_RUN_STATUSES

EVENT_VERSION = 1


class EventWriter:
    """Appends ``RunEvent`` rows for one run with increasing ``seq``.

    One writer per ``advance`` call; it starts after the run's highest existing seq, so a
    resumed run continues the sequence. Independent worker/request writers allocate each
    seq while holding the run lock in a transaction. A writer's text buffer is local to
    its caller; do not share that buffer between threads.
    """

    def __init__(self, run_id: int, *, flush_ms: int | None = None,
                 flush_chars: int | None = None, clock: Callable[[], float] = time.monotonic):
        """``flush_ms`` and ``flush_chars`` default to ``agent_conf.DELTA_FLUSH_MS`` (100)
        and ``DELTA_FLUSH_CHARS`` (200). ``clock`` returns seconds; tests pass a fake."""
        self.run_id = run_id
        self.seq = 0  # refreshed under the run lock for each append
        self.flush_ms = agent_conf.DELTA_FLUSH_MS if flush_ms is None else flush_ms
        self.flush_chars = agent_conf.DELTA_FLUSH_CHARS if flush_chars is None else flush_chars
        self.clock = clock
        self.last_flush = clock()
        self.buffer = ''

    def emit(self, type: EventType | str, **payload: Any) -> RunEvent:
        """Flush buffered text first, then append one event with ``payload | {"v": 1}``."""
        self.flush()
        return self._append(type, payload)

    def text(self, delta: str) -> None:
        """Buffer a text delta. Written as one ``text.delta`` event when ``flush_ms`` have
        passed since the last text.delta was written or ``flush_chars`` are buffered."""
        self.buffer += delta
        if (len(self.buffer) >= self.flush_chars
                or (self.clock() - self.last_flush) * 1000 >= self.flush_ms):
            self.flush()

    def flush(self) -> None:
        """Write buffered text now, if any. Called by ``emit`` and at the end of a step."""
        if self.buffer:
            self._append(EventType.TEXT_DELTA, {'text': self.buffer})
            self.buffer = ''
            self.last_flush = self.clock()

    def status(self, status: str) -> RunEvent:
        """Shorthand for ``emit(EventType.RUN_STATUS, status=status)``."""
        return self.emit(EventType.RUN_STATUS, status=status)

    @retry_locked
    def _append(self, type, payload):
        with transaction.atomic():
            Run.objects.select_for_update().get(pk=self.run_id)
            self.seq = (RunEvent.objects.filter(run_id=self.run_id).order_by('-seq')
                        .values_list('seq', flat=True).first() or 0) + 1
            return RunEvent.objects.create(run_id=self.run_id, seq=self.seq, type=type,
                                           payload=payload | {'v': EVENT_VERSION})


def events_after(run_id: int, after: int = 0, limit: int = 500) -> list[RunEvent]:
    """Events of the run with ``seq > after``, in seq order, at most ``limit`` (the
    ``GET runs/<id>/events/?after=`` cursor, SPEC 12)."""
    return list(RunEvent.objects.filter(run_id=run_id, seq__gt=after).order_by('seq')[:limit])


def prune_events(*, older_than_days: int | None = None, now: datetime | None = None) -> int:
    """Delete events older than ``agent_conf.EVENT_RETENTION_DAYS`` (default 7) whose run
    is final. Returns the number deleted (SPEC 5)."""
    days = agent_conf.EVENT_RETENTION_DAYS if older_than_days is None else older_than_days
    cutoff = (now or timezone.now()) - timedelta(days=days)
    count, _ = RunEvent.objects.filter(created_at__lt=cutoff,
                                       run__status__in=FINAL_RUN_STATUSES).delete()
    return count
