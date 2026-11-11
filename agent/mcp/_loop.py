"""The hub's event loop: one daemon thread, started on first use, stopped by ``stop``."""

import asyncio
import concurrent.futures
import threading
import time
from typing import Any, Coroutine

THREAD_NAME = "qx-mcp-hub"
STOP_WAIT_S = 15.0


class LoopCancelled(Exception):
    """The caller requested cancellation."""


class LoopTimeout(Exception):
    """The loop did not finish a coroutine in time; the coroutine was cancelled."""


def _finish(loop: asyncio.AbstractEventLoop) -> None:
    pending = asyncio.all_tasks(loop)
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    loop.run_until_complete(loop.shutdown_asyncgens())
    loop.close()


class LoopThread:
    def __init__(self):
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._loop is not None

    def _start(self) -> asyncio.AbstractEventLoop:
        loop = asyncio.new_event_loop()
        started = threading.Event()

        def run() -> None:
            asyncio.set_event_loop(loop)
            loop.call_soon(started.set)
            try:
                loop.run_forever()
            finally:
                _finish(loop)

        self._thread = threading.Thread(target=run, name=THREAD_NAME, daemon=True)
        self._thread.start()
        started.wait()
        self._loop = loop
        return loop

    def submit(self, coroutine: Coroutine, wait_s: float, *, start: bool = True, cancelled=None) -> Any:
        """Run ``coroutine`` on the loop and wait for it at most ``wait_s`` seconds. Raises
        what it raises, or LoopTimeout (after cancelling it). With ``start`` false and no
        loop running the coroutine is dropped and None returned."""
        with self._lock:
            if self._loop is None and not start:
                coroutine.close()
                return None
            loop = self._loop or self._start()
        future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        deadline = time.monotonic() + wait_s
        while True:
            if cancelled is not None and cancelled():
                future.cancel()
                raise LoopCancelled
            remaining = deadline - time.monotonic()
            try:
                return future.result(max(0, min(.1, remaining)))
            except concurrent.futures.TimeoutError:
                if future.done():
                    raise
                if remaining <= 0:
                    future.cancel()
                    raise LoopTimeout from None

    def stop(self) -> None:
        """Stop the loop and end its thread (a later ``submit`` starts a new one)."""
        with self._lock:
            loop, thread = self._loop, self._thread
            self._loop = self._thread = None
        if loop is None:
            return
        loop.call_soon_threadsafe(loop.stop)
        thread.join(STOP_WAIT_S)
