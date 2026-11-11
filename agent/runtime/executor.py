"""The worker thread pool that runs ``loop.advance`` (SPEC 3.1, 3.2, 7.2). Contract stub.

Knows nothing about models or tools. The pool has ``LIMITS["max_concurrent_runs"]``
workers (2); extra runs wait in the pool's queue with status ``queued``.

Tests: with ``AGENT={"RUN_INLINE": True}`` (``override_settings``), ``submit`` calls
``loop.advance(run_id)`` in the calling thread and returns after it, so the test's
transaction sees everything the run wrote. Tests of the loop itself may call
``loop.advance`` directly.
"""


def submit(run_id: int) -> None:
    """Queue ``loop.advance(run_id)`` on the pool (or run it inline, see above). Each job
    closes the thread's database connections before and after it runs."""
    raise NotImplementedError


def recover_interrupted_runs() -> int:
    """Mark every run left ``queued`` or ``running`` (by a process that has stopped) as
    ``interrupted``, with a ``run.status`` event each. Returns how many were marked."""
    raise NotImplementedError


def ensure_recovered() -> None:
    """Call ``recover_interrupted_runs`` once per process; the agent API calls this on its
    first request after start. Thread-safe and idempotent."""
    raise NotImplementedError


def shutdown(wait: bool = False) -> None:
    """Stop the pool (tests and process exit)."""
    raise NotImplementedError
