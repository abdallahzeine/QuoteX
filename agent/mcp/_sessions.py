"""Open MCP sessions, owned by tasks on the hub's loop. Everything here runs on that loop and
never touches the database.

Each session lives in one owner task: it enters the transport, initialises the session, then
waits for ``closing`` and leaves the transport in the same task (anyio transports must be
entered and left by one task). Callers share a session through its ``Entry``.
"""

import asyncio
import contextlib
import dataclasses
import hashlib
import json
import time
from typing import Any, Awaitable, Callable

from agent.mcp.transports import HttpParams, StdioParams
from agent.security.redact import get_logger

logger = get_logger(__name__)

CONNECT_GRACE_S = 2.0  # a waiter outlasts the owner's own connect timeout by this much
CLOSE_WAIT_S = 20.0
MIN_REAP_S, MAX_REAP_S = 0.05, 30.0


def fingerprint(params: StdioParams | HttpParams) -> str:
    """A digest of every connection parameter (command, args, url, env, headers, timeout ...),
    so that a session is only shared by callers that would have opened the same one."""
    text = json.dumps([type(params).__name__, dataclasses.asdict(params)], sort_keys=True,
                      default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class SessionClosed(ConnectionError):
    """An intentional close interrupted connection establishment."""


class ConnectFailed(Exception):
    """Opening or initialising the session failed; ``cause`` is the error."""

    def __init__(self, cause: BaseException):
        super().__init__(str(cause))
        self.cause = cause


class RpcError(Exception):
    """The server answered a request with a JSON-RPC error. The connection is fine: the call
    failed, the session stays. Session implementations raise it; any other exception from
    a call means the session is broken."""


class CallTimeout(Exception):
    """The call did not answer in time (the call was cancelled, the session kept)."""


class CallFailed(Exception):
    """The call failed: the session was discarded, or kept after an ``RpcError``;
    ``cause`` is the error."""

    def __init__(self, cause: BaseException):
        super().__init__(str(cause))
        self.cause = cause


class Entry:
    def __init__(self):
        self.fingerprint = ""
        self.session: Any = None
        self.error: BaseException | None = None  # set before ``ready`` when opening failed
        self.ready = asyncio.Event()
        self.closing = asyncio.Event()
        self.finished = asyncio.Event()
        self.busy = 0
        self.last_used = time.monotonic()
        self.task: asyncio.Task | None = None


class SessionPool:
    def __init__(self, factory: Callable[[StdioParams | HttpParams], Any], idle_close_s: float):
        self._factory = factory
        self._idle_close_s = idle_close_s
        self._entries: dict[int, Entry] = {}
        self._reaper: asyncio.Task | None = None

    # ---------------------------------------------------------------- using a session
    async def use(self, key: int, params, connect_s: float,
                  work: Callable[[Any], Awaitable[Any]], timeout: float) -> Any:
        """Run ``work(session)`` on the server's session, opening it first when needed.
        Raises ConnectFailed, CallTimeout or CallFailed."""
        entry = await self._open(key, params, connect_s)
        entry.busy += 1
        try:
            async with asyncio.timeout(timeout) as scope:
                return await work(entry.session)
        except TimeoutError as error:
            if scope.expired():
                raise CallTimeout from None
            self._discard(key, entry)
            raise CallFailed(error) from None
        except RpcError as error:
            raise CallFailed(error) from None
        except Exception as error:
            self._discard(key, entry)
            raise CallFailed(error) from None
        finally:
            entry.busy -= 1
            entry.last_used = time.monotonic()

    async def _open(self, key: int, params, connect_s: float) -> Entry:
        entry = self._entries.get(key)
        digest = fingerprint(params)
        while entry is not None and entry.fingerprint != digest:
            self._entries.pop(key, None)  # opened with other parameters: not for this caller
            await self._stop(entry)
            entry = self._entries.get(key)  # another caller may have opened one meanwhile
        if entry is None or entry.closing.is_set():
            entry = self._entries[key] = Entry()
            entry.fingerprint = digest
            entry.task = asyncio.get_running_loop().create_task(
                self._own(key, entry, params, connect_s))
            if self._reaper is None:
                self._reaper = asyncio.get_running_loop().create_task(self._reap())
        entry.last_used = time.monotonic()
        try:
            async with asyncio.timeout(connect_s + CONNECT_GRACE_S):
                await entry.ready.wait()
        except TimeoutError:
            raise ConnectFailed(TimeoutError()) from None
        if entry.error is not None:
            raise ConnectFailed(entry.error)
        return entry

    async def _own(self, key: int, entry: Entry, params, connect_s: float) -> None:
        try:
            async with contextlib.AsyncExitStack() as stack:
                async with asyncio.timeout(connect_s):
                    session = await stack.enter_async_context(self._factory(params))
                    await session.initialize()
                entry.session = session
                entry.ready.set()
                await entry.closing.wait()
        except BaseException as error:
            if not entry.ready.is_set():
                entry.error = error
            else:
                logger.debug("MCP session ended with %s: %s", type(error).__name__, error)
            if not isinstance(error, Exception):
                raise
        finally:
            if not entry.ready.is_set():
                entry.error = (SessionClosed("The session was closed.") if entry.closing.is_set()
                               else entry.error or ConnectionError("The session was closed."))
                entry.ready.set()
            entry.closing.set()
            if self._entries.get(key) is entry:
                del self._entries[key]
            entry.finished.set()

    # ---------------------------------------------------------------- closing
    def _discard(self, key: int, entry: Entry) -> None:
        """Let the owner task close ``entry``; the next use opens a new session."""
        if self._entries.get(key) is entry:
            del self._entries[key]
        entry.closing.set()

    async def _stop(self, entry: Entry) -> None:
        entry.closing.set()
        if not entry.ready.is_set() and entry.task is not None:
            entry.task.cancel()  # still connecting: closing alone would not interrupt it
        try:
            async with asyncio.timeout(CLOSE_WAIT_S):
                await entry.finished.wait()
        except TimeoutError:
            logger.warning("An MCP session did not close in %s s; abandoning it.", CLOSE_WAIT_S)
            if entry.task is not None:
                entry.task.cancel()

    async def close(self, key: int) -> None:
        """Close the server's session, if any; it is closed when this returns."""
        entry = self._entries.pop(key, None)
        if entry is not None:
            await self._stop(entry)

    async def close_all(self) -> None:
        reaper, self._reaper = self._reaper, None
        if reaper is not None:
            reaper.cancel()
        entries, self._entries = list(self._entries.values()), {}
        await asyncio.gather(*(self._stop(entry) for entry in entries))

    async def _reap(self) -> None:
        interval = min(max(self._idle_close_s / 4, MIN_REAP_S), MAX_REAP_S)
        while True:
            await asyncio.sleep(interval)
            now = time.monotonic()
            for key, entry in list(self._entries.items()):
                if (entry.ready.is_set() and entry.busy == 0
                        and now - entry.last_used >= self._idle_close_s):
                    self._discard(key, entry)
