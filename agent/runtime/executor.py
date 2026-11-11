"""The worker thread pool that runs ``loop.advance`` (SPEC 3.1, 3.2, 7.2). Contract stub.

Knows nothing about models or tools. The pool has ``LIMITS["max_concurrent_runs"]``
workers (2); extra runs wait in the pool's queue with status ``queued``.

One job per run at a time: the executor keeps the ids of runs whose job is queued or
running. A ``submit`` for such an id does not queue a second job; it marks the run, and
when the job's current ``loop.advance`` call returns, the job calls it once more if the run
was marked meanwhile (several marks make one extra call). So two workers never run one
run, and a
submit that arrives while a job is finishing (an approval just after the run paused) is not
lost. ``loop.advance`` also claims the run atomically, which covers a second process.
Every background Future is observed; uncaught job exceptions are logged with the run id.

Tests: with ``AGENT={"RUN_INLINE": True}`` (``override_settings``), ``submit`` calls
``loop.advance(run_id)`` in the calling thread and returns after it, so the test's
transaction sees everything the run wrote. Tests of the loop itself may call
``loop.advance`` directly.
"""

import atexit
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from django.db import connections, transaction

from agent.conf import agent_conf
from agent.models import Run
from agent.runtime import loop
from agent.runtime.events import EventWriter
from agent.runtime.limits import effective_limits

_lock = threading.Lock()
_recovery_lock = threading.Lock()
_pool = None
_jobs = {}  # run id -> marked for another pass
_recovered = False
logger = logging.getLogger('agent')


def submit(run_id: int) -> None:
    """Queue ``loop.advance(run_id)`` on the pool (or run it inline, see above), unless a
    job for ``run_id`` is already queued or running: then mark it for one more pass (see
    above). Each job closes the thread's database connections before and after it runs."""
    global _pool
    inline = agent_conf.RUN_INLINE
    with _lock:
        if run_id in _jobs:
            _jobs[run_id] = True
            return
        _jobs[run_id] = False
        if not inline:
            try:
                if _pool is None:
                    _pool = ThreadPoolExecutor(max_workers=effective_limits().max_concurrent_runs,
                                               thread_name_prefix='agent')
                future = _pool.submit(_job, run_id)
                future.add_done_callback(lambda job: _observe(job, run_id))
            except BaseException:
                _jobs.pop(run_id, None)
                raise
    if inline:
        _job(run_id, inline=True)


def recover_interrupted_runs() -> int:
    """Mark every run left ``queued`` or ``running`` (by a process that has stopped) as
    ``interrupted``, with a ``run.status`` event each. ``active_since`` is cleared without
    adding to ``active_seconds``: when the process stopped is unknown, and downtime does
    not count. Returns how many were marked."""
    count = 0
    for run_id in Run.objects.filter(status__in=['queued', 'running']).values_list('pk', flat=True):
        with transaction.atomic():
            changed = Run.objects.filter(pk=run_id, status__in=['queued', 'running']).update(
                status='interrupted', active_since=None)
            if changed:
                EventWriter(run_id).status('interrupted')
                count += 1
    return count


def ensure_recovered() -> None:
    """Call ``recover_interrupted_runs`` once per process; the agent API calls this on its
    first request after start, before any other run control. Thread-safe and idempotent."""
    global _recovered
    with _recovery_lock:
        if not _recovered:
            recover_interrupted_runs()
            _recovered = True


def shutdown(wait: bool = False) -> None:
    """Stop the pool (tests and process exit)."""
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.shutdown(wait=wait)


def _job(run_id, *, inline=False):
    # Inline execution must keep the caller's test transaction and connection alive.
    if not inline:
        connections.close_all()
    registered = True
    try:
        while True:
            loop.advance(run_id)
            with _lock:
                if _jobs[run_id]:
                    _jobs[run_id] = False
                else:
                    del _jobs[run_id]
                    registered = False
                    break
    finally:
        if registered:
            with _lock:
                _jobs.pop(run_id, None)
        if not inline:
            connections.close_all()


def _observe(future, run_id):
    try:
        future.result()
    except BaseException:
        logger.exception('Worker job for run %s failed', run_id)


atexit.register(shutdown)
