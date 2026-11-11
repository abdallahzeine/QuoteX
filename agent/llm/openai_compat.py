"""Adapter for OpenAI-compatible Chat Completions endpoints, over ``ChatOpenAI`` (SPEC 6.4).

Covers OpenAI, OpenRouter, Ollama, LM Studio and similar. Messages and streams are
translated by ``langchain_bridge``; no LangChain type leaves ``llm/``. The adapter does
not retry (``max_retries=0``); ``runtime.model_step`` owns retries (SPEC 6.5). Requests
always ask for usage in the stream (``stream_options.include_usage``) and send the output
limit as ``max_completion_tokens``; a server that needs ``max_tokens`` can be given it in
the connection's ``params.extra``.
"""

import time

import httpx
import openai
from langchain_core.exceptions import ContextOverflowError
from langchain_openai import ChatOpenAI

from agent.security.redact import redact

from .base import ConnectionCheck, ModelInfo, ProviderCapabilities, ProviderError
from .base import ProviderErrorKind as Kind
from .langchain_bridge import to_langchain, translate_stream
from .types import Message, ModelRequest, StopReason, SystemPart, TextBlock, ToolSpec, tool_uses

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
            yield from translate_stream(model.stream(to_langchain(request)), _FINISH)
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
