"""Shared stream, connection check and error mapping for adapters built on a LangChain chat
model (Anthropic-compatible, Google). A subclass gives ``kind``, ``_FINISH`` (provider stop
reason -> ``StopReason``), ``_chat(request)`` and ``list_models()``.

Thinking blocks and thought signatures are kept with ``translate_stream(provider=kind)``
so a tool loop can replay them; the providers reject a tool result whose assistant turn
lost them.
"""

import time

import httpx
from langchain_core.exceptions import ContextOverflowError

from agent.security.redact import redact

from .base import ConnectionCheck, ProviderCapabilities, ProviderError
from .base import ProviderErrorKind as Kind
from .langchain_bridge import to_langchain, translate_stream
from .types import Message, ModelRequest, SystemPart, TextBlock, ToolSpec, tool_uses

PING_TOOL = ToolSpec("connection_ping", "Call this tool to confirm that tool calls work.", {
    "type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]})
_CONTEXT_MARKERS = ("context length", "context_length", "maximum context", "context size",
                    "context window", "prompt is too long", "too many tokens",
                    "input token count")


class ChatModelProvider:
    kind = ""
    capabilities = ProviderCapabilities(tools=True, parallel_tools=True)
    _FINISH: dict = {}

    def __init__(self, connection, *, http_client: httpx.Client | None = None):
        self.config = connection
        self._http_client = http_client

    def _chat(self, request: ModelRequest):
        raise NotImplementedError

    def stream(self, request: ModelRequest):
        try:
            model = self._chat(request)
            if request.tools:
                model = model.bind_tools([_tool(tool) for tool in request.tools])
            yield from translate_stream(model.stream(to_langchain(request, self.kind)),
                                        self._FINISH, self.kind)
        except Exception as error:
            raise as_provider_error(error) from error

    def check(self) -> ConnectionCheck:
        model = self.config.default_model
        if not model:
            return ConnectionCheck(False, "The server lists no model to test; refresh models.")
        started = time.monotonic()
        try:
            supports, message = self._probe(model)
        except ProviderError as error:
            return ConnectionCheck(False, error.message, None, model, _ms(started))
        return ConnectionCheck(True, message, supports, model, _ms(started))

    def _probe(self, model):
        try:
            reply = self._complete(_check_request(model, with_tool=True))
        except ProviderError as error:
            if error.kind != Kind.BAD_REQUEST:
                raise
            self._complete(_check_request(model, with_tool=False))
            return False, f"Connected, but the model rejected tool definitions: {error.message}"
        if tool_uses(reply):
            return True, "Connected. The model called the test tool."
        return False, ("Connected, but the model answered without calling the test tool; "
                       "it may not support tool use.")

    def _complete(self, request: ModelRequest) -> Message:
        return list(self.stream(request))[-1].message


def _check_request(model: str, *, with_tool: bool) -> ModelRequest:
    ask = "Call the connection_ping tool with ok set to true." if with_tool else "Reply with OK."
    return ModelRequest(model=model, system=[SystemPart("You are testing a connection.")],
                        messages=[Message("user", [TextBlock(ask)])],
                        tools=[PING_TOOL] if with_tool else [], max_output_tokens=1024)


def _tool(tool: ToolSpec) -> dict:
    return {"type": "function", "function": {
        "name": tool.name, "description": tool.description,
        "parameters": dict(tool.input_schema)}}


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def as_provider_error(error: Exception) -> Exception:
    """A ProviderError for a provider failure (SPEC 6.5), found by HTTP status anywhere in
    the exception chain; anything else is returned unchanged."""
    if isinstance(error, ProviderError):
        return error
    chain, seen = [], error
    while seen is not None and len(chain) < 5:
        chain.append(seen)
        seen = seen.__cause__ or seen.__context__
    status = next((s for s in (_status(e) for e in chain) if s), None)
    text = " ".join(_detail(e) for e in chain)
    if any(isinstance(e, ContextOverflowError) for e in chain) or \
            any(marker in text.lower() for marker in _CONTEXT_MARKERS):
        kind = Kind.CONTEXT_TOO_LONG
    elif status in (401, 403):
        kind = Kind.AUTH
    elif status == 429:
        kind = Kind.RATE_LIMIT
    elif status and (status >= 500 or status == 408):
        kind = Kind.UNAVAILABLE
    elif status and status >= 400:
        kind = Kind.BAD_REQUEST
    elif any(isinstance(e, (httpx.HTTPError, ConnectionError, TimeoutError))
             or type(e).__name__ in ("APIConnectionError", "APITimeoutError") for e in chain):
        kind = Kind.UNAVAILABLE
    else:
        return error
    prefix = f"The provider returned {status}: " if status else "The provider failed: "
    return ProviderError(kind, redact(prefix + _detail(chain[0])))


def _status(error) -> int | None:
    for name in ("status_code", "code", "status"):
        value = getattr(error, name, None)
        if isinstance(value, int) and 100 <= value < 600:
            return value
    return None


def _detail(error: Exception) -> str:
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        if inner.get("message"):
            return str(inner["message"])
    message = getattr(error, "message", None)
    return str(message or error) or type(error).__name__
