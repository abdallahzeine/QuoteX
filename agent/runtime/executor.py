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

Tests: with ``AGENT={"RUN_INLINE": True}`` (``override_settings``), ``submit`` calls
``loop.advance(run_id)`` in the calling thread and returns after it, so the test's
transaction sees everything the run wrote. Tests of the loop itself may call
``loop.advance`` directly.
"""


def submit(run_id: int) -> None:
    """Queue ``loop.advance(run_id)`` on the pool (or run it inline, see above), unless a
    job for ``run_id`` is already queued or running: then mark it for one more pass (see
    above). Each job closes the thread's database connections before and after it runs."""
    raise NotImplementedError


def recover_interrupted_runs() -> int:
    """Mark every run left ``queued`` or ``running`` (by a process that has stopped) as
    ``interrupted``, with a ``run.status`` event each. ``active_since`` is cleared without
    adding to ``active_seconds``: when the process stopped is unknown, and downtime does
    not count. Returns how many were marked."""
    raise NotImplementedError


def ensure_recovered() -> None:
    """Call ``recover_interrupted_runs`` once per process; the agent API calls this on its
    first request after start, before any other run control. Thread-safe and idempotent."""
    raise NotImplementedError


def shutdown(wait: bool = False) -> None:
    """Stop the pool (tests and process exit)."""
    raise NotImplementedError
