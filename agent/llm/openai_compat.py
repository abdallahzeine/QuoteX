"""Adapter for OpenAI-compatible Chat Completions endpoints, over ``ChatOpenAI`` (SPEC 6.4).

Covers OpenAI, OpenRouter, Ollama, LM Studio and similar. Canonical messages are translated
to LangChain messages here and back; no LangChain type leaves this module. The adapter
does not retry (``max_retries=0``); ``runtime.model_step`` owns retries (SPEC 6.5).

Tool arguments are parsed strictly with ``json.loads``. Arguments that are not a JSON
object become ``ToolUseBlock(input={}, invalid_arguments=<raw text>)``, which the
dispatcher answers with an error result. Tool results flagged ``is_error`` are sent with
an ``Error:`` prefix, since Chat Completions has no error flag for tool messages.
"""

import json
import time
import uuid

import httpx
import openai
from langchain_core.exceptions import ContextOverflowError
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from agent.security.redact import redact

from .base import ConnectionCheck, ModelInfo, ProviderCapabilities, ProviderError
from .base import ProviderErrorKind as Kind
from .types import (Completed, Message, ModelRequest, StopReason, SystemPart, TextBlock,
                    TextDelta, ToolResultBlock, ToolSpec, ToolUseBlock, ToolUseStarted, Usage,
                    text_of, tool_uses)

NO_KEY = "not-needed"  # the openai client insists on a key; local servers ignore it
_FINISH = {"length": StopReason.MAX_TOKENS, "content_filter": StopReason.REFUSED}
_CONTEXT_MARKERS = ("context length", "context_length", "maximum context", "context size",
                    "context window", "prompt is too long", "too many tokens")
PING_TOOL = ToolSpec("connection_ping", "Call this tool to confirm that tool calls work.", {
    "type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]})


class OpenAICompatibleProvider:
    kind = "openai_compatible"
    capabilities = ProviderCapabilities(tools=True, parallel_tools=True)

    def __init__(self, connection, *, http_client: httpx.Client | None = None):
        self.config = connection
        self._http_client = http_client  # tests pass an httpx.MockTransport client

    def stream(self, request: ModelRequest):
        model = self._chat(request)
        if request.tools:
            model = model.bind_tools([_tool_to_openai(tool) for tool in request.tools])
        try:
            yield from _translate_stream(model.stream(to_langchain(request)))
        except Exception as error:
            raise _as_provider_error(error) from error

    def list_models(self) -> list[ModelInfo]:
        try:
            page = self._client().models.list()
            return sorted((ModelInfo(item.id) for item in page), key=lambda info: info.id)
        except Exception as error:
            raise _as_provider_error(error) from error

    def check(self) -> ConnectionCheck:
        model = self.config.default_model
        if not model:
            return ConnectionCheck(False, "Choose a default model before testing.")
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
        events = list(self.stream(request))
        return events[-1].message

    def _chat(self, request: ModelRequest) -> ChatOpenAI:
        config, params = self.config, dict(request.params)
        extra = {**config.extra, **params.get("extra", {})}
        return ChatOpenAI(
            model=request.model or config.default_model, base_url=config.base_url or None,
            api_key=config.api_key or NO_KEY, timeout=config.timeout_s, max_retries=0,
            max_tokens=request.max_output_tokens or config.max_output_tokens,
            temperature=params.get("temperature", config.temperature),
            extra_body=extra or None, stream_usage=True, use_responses_api=False,
            http_client=self._http_client,
        )

    def _client(self) -> openai.OpenAI:
        config = self.config
        return openai.OpenAI(api_key=config.api_key or NO_KEY, base_url=config.base_url or None,
                             timeout=config.timeout_s, max_retries=0,
                             http_client=self._http_client)


def _check_request(model: str, *, with_tool: bool) -> ModelRequest:
    ask = "Call the connection_ping tool with ok set to true." if with_tool else "Reply with OK."
    return ModelRequest(model=model, system=[SystemPart("You are testing a connection.")],
                        messages=[Message("user", [TextBlock(ask)])],
                        tools=[PING_TOOL] if with_tool else [])


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _tool_to_openai(tool: ToolSpec) -> dict:
    return {"type": "function", "function": {
        "name": tool.name, "description": tool.description, "parameters": dict(tool.input_schema)}}


def to_langchain(request: ModelRequest) -> list:
    """Canonical request to LangChain messages: one system message, then the history."""
    messages = []
    system = "\n\n".join(part.text for part in request.system if part.text)
    if system:
        messages.append(SystemMessage(system))
    for message in request.messages:
        messages.extend(_assistant(message) if message.role == "assistant" else _user(message))
    return messages


def _user(message: Message) -> list:
    out = [ToolMessage(content=("Error: " if block.is_error else "") + block.content,
                       tool_call_id=block.tool_use_id)
           for block in message.content if isinstance(block, ToolResultBlock)]
    text = text_of(message)
    return out + [HumanMessage(text)] if text else out


def _assistant(message: Message) -> list:
    uses = tool_uses(message)
    return [AIMessage(
        content=text_of(message),
        tool_calls=[{"type": "tool_call", "id": use.id, "name": use.name, "args": dict(use.input)}
                    for use in uses if use.invalid_arguments is None],
        invalid_tool_calls=[{"type": "invalid_tool_call", "id": use.id, "name": use.name,
                             "args": use.invalid_arguments, "error": None}
                            for use in uses if use.invalid_arguments is not None],
    )]


def _translate_stream(chunks):
    aggregate, started = None, set()
    for chunk in chunks:
        aggregate = chunk if aggregate is None else aggregate + chunk
        text = _text(chunk.content)
        if text:
            yield TextDelta(text)
        for part in chunk.tool_call_chunks:
            key = part.get("index") if part.get("index") is not None else part.get("id")
            if part.get("id") and part.get("name") and key not in started:
                started.add(key)
                yield ToolUseStarted(part["id"], part["name"])
    yield _completed(aggregate)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content
                   if isinstance(part, dict) and part.get("type") == "text")


def _completed(aggregate) -> Completed:
    if aggregate is None:
        return Completed(Message("assistant", ()), StopReason.END, Usage())
    text = _text(aggregate.content)
    blocks = ([TextBlock(text)] if text else []) + [
        _tool_use(part) for part in aggregate.tool_call_chunks]
    finish = aggregate.response_metadata.get("finish_reason")
    has_tools = any(isinstance(block, ToolUseBlock) for block in blocks)
    stop = _FINISH.get(finish) or (StopReason.TOOL_USE if has_tools else StopReason.END)
    return Completed(Message("assistant", blocks), stop, _usage(aggregate.usage_metadata))


def _tool_use(part) -> ToolUseBlock:
    raw = part.get("args") or ""
    call_id = part.get("id") or f"call_{uuid.uuid4().hex[:12]}"
    try:
        parsed = json.loads(raw) if raw.strip() else {}
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        return ToolUseBlock(call_id, part.get("name") or "", parsed)
    return ToolUseBlock(call_id, part.get("name") or "", {}, invalid_arguments=raw)


def _usage(metadata) -> Usage:
    if not metadata:
        return Usage()
    details = metadata.get("input_token_details") or {}
    return Usage(metadata.get("input_tokens") or 0, metadata.get("output_tokens") or 0,
                 details.get("cache_read") or 0, details.get("cache_creation") or 0)


def _as_provider_error(error: Exception) -> Exception:
    """Map a provider exception to ProviderError (SPEC 6.5); leave anything else alone."""
    if isinstance(error, ProviderError):
        return error
    kind = _error_kind(error)
    return ProviderError(kind, _error_message(error)) if kind else error


def _error_kind(error: Exception) -> Kind | None:
    if isinstance(error, ContextOverflowError) or (
            isinstance(error, openai.APIError) and _mentions_context(error)):
        return Kind.CONTEXT_TOO_LONG
    if isinstance(error, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return Kind.AUTH
    if isinstance(error, openai.RateLimitError):
        return Kind.RATE_LIMIT
    if isinstance(error, openai.APIStatusError):
        return Kind.UNAVAILABLE if error.status_code >= 500 or error.status_code == 408 \
            else Kind.BAD_REQUEST
    if isinstance(error, (openai.APIError, httpx.HTTPError)):
        return Kind.UNAVAILABLE  # connection errors, timeouts, errors sent mid-stream
    return None


def _detail(error: Exception) -> str:
    body = getattr(error, "body", None)
    if isinstance(body, dict) and body.get("message"):
        return str(body["message"])
    if isinstance(body, str) and body:
        return body
    return str(getattr(error, "message", "") or error) or type(error).__name__


def _mentions_context(error: Exception) -> bool:
    text = f"{_detail(error)} {getattr(error, 'code', '') or ''}".lower()
    return any(marker in text for marker in _CONTEXT_MARKERS)


def _error_message(error: Exception) -> str:
    status = getattr(error, "status_code", None)
    prefix = f"The provider returned {status}: " if status else "The provider failed: "
    return redact(prefix + _detail(error))
