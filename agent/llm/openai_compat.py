"""Adapter for OpenAI-compatible Chat Completions endpoints, over ``ChatOpenAI`` (SPEC 6.4).

Covers OpenAI, OpenRouter, Ollama, LM Studio and similar. Messages and streams are
translated by ``langchain_bridge``; no LangChain type leaves ``llm/``. The adapter does
not retry (``max_retries=0``); ``runtime.model_step`` owns retries (SPEC 6.5). Requests
always ask for usage in the stream (``stream_options.include_usage``) and send the output
limit as ``max_completion_tokens``; a server that needs ``max_tokens`` can be given it in
the connection's ``params.extra``.

``list_models`` reads ``/models`` and keeps every field the server sends. OpenRouter's
rows already carry context length, output limit and supported parameters; for local
servers the list is enriched from LM Studio's ``/api/v0/models``, Ollama's
``/api/tags`` + ``/api/show``, or llama.cpp's per-model ``/props`` (best effort).
Advertised llama.cpp servers are also supported behind remote/reverse-proxy URLs.
Embedding models and, where the server says so, models without tool calling are left out:
the agent cannot use them. A thinking level becomes ``reasoning_effort`` (OpenRouter:
``reasoning``) in the request body.
"""

import ipaddress
import time
from urllib.parse import urlsplit

import httpx
import openai
from langchain_core.exceptions import ContextOverflowError
from langchain_openai import ChatOpenAI

from agent.security.redact import redact

from . import thinking as th
from . import llamacpp_thinking as llama_thinking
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
            rows = [item.model_dump() for item in self._client().models.list()]
        except Exception as error:
            raise _as_provider_error(error) from error
        local = {} if rows and all(row.get("owned_by") == "llamacpp" for row in rows) else self._local_metadata()
        local.update(self._llamacpp_metadata(rows, local))
        infos = [_model_info(row, local.get(row.get("id"), {})) for row in rows
                 if isinstance(row.get("id"), str)]
        return sorted((info for info in infos if info), key=lambda info: info.id)

    def _llamacpp_metadata(self, rows: list[dict], known: dict) -> dict[str, dict]:
        """Read advertised efforts without loading router models or changing server state.

        Only probe remote servers that identify as llama.cpp. Local unknown servers can
        answer /props too; known LM Studio/Ollama metadata needs no extra probe.
        """
        root = (self.config.base_url or "").rstrip("/")
        if not root:
            return {}
        root = root.removesuffix("/v1")
        local = bool(_server_root(self.config.base_url))
        headers = {"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {}
        found = {}
        with self._http(timeout=5.0) as http:
            for row in rows:
                model = row.get("id")
                if (not isinstance(model, str) or model in known
                        or llama_thinking.efforts(row.get("chat_template_caps"))
                        or (not local and row.get("owned_by") != "llamacpp")):
                    continue
                try:
                    response = http.get(f"{root}/props", headers=headers,
                                        params={"model": model, "autoload": "false"})
                    props = response.json() if response.status_code == 200 else {}
                    if isinstance(props, dict) and (isinstance(props.get("chat_template_caps"), dict)
                            or any(isinstance(props.get(key), str) for key in llama_thinking.TEMPLATES)):
                        found[model] = {"llamacpp": llama_thinking.metadata(props)}
                except Exception:  # one unavailable/malformed model must not lose the catalogue
                    continue
        return found

    def _local_metadata(self) -> dict[str, dict]:
        """Extra metadata from LM Studio or Ollama native endpoints, keyed by model id."""
        root = _server_root(self.config.base_url)
        if not root:
            return {}
        try:
            with self._http(timeout=5.0) as http:
                studio = http.get(f"{root}/api/v0/models")
                if studio.status_code == 200:
                    return {row["id"]: {"lm_studio": row}
                            for row in studio.json().get("data", [])
                            if isinstance(row, dict) and isinstance(row.get("id"), str)}
                tags = http.get(f"{root}/api/tags")
                if tags.status_code != 200:
                    return {}
                found = {}
                for row in tags.json().get("models", []):
                    name = row.get("name") if isinstance(row, dict) else None
                    if isinstance(name, str):
                        shown = http.post(f"{root}/api/show", json={"model": name})
                        found[name] = {"ollama": shown.json() if shown.status_code == 200 else {}}
                return found
        except Exception:  # enrichment only; the /models list stands without it
            return {}

    def _http(self, *, timeout: float):
        if self._http_client is not None:
            return _Borrowed(self._http_client)
        return httpx.Client(timeout=timeout)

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
        events = list(self.stream(request))
        return events[-1].message

    def _chat(self, request: ModelRequest) -> ChatOpenAI:
        config, params = self.config, dict(request.params)
        thinking = _thinking_body(th.requested(params), config.base_url, params.get("thinking_style"))
        if "chat_template_kwargs" in thinking:
            saved = config.extra.get("chat_template_kwargs")
            thinking["chat_template_kwargs"] = {
                **(saved if isinstance(saved, dict) else {}), **thinking["chat_template_kwargs"]}
        extra = {**config.extra, **thinking, **params.get("extra", {})}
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


class _Borrowed:
    """A test's client, used in a ``with`` block without closing it."""

    def __init__(self, client):
        self._client = client

    def __enter__(self):
        return self._client

    def __exit__(self, *exc):
        return False


def _server_root(base_url: str) -> str:
    """The root of a local server's native API (LM Studio, Ollama), or "" for a remote one."""
    url = (base_url or "").rstrip("/")
    host = urlsplit(url).hostname or ""
    if not url.endswith("/v1") or not _is_local(host):
        return ""
    return url[:-3]


def _is_local(host: str) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_private             or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.endswith(".local")


def _is_openrouter(base_url: str) -> bool:
    return (urlsplit(base_url or "").hostname or "").endswith("openrouter.ai")


def _thinking_body(level: str, base_url: str, style: str | None = None) -> dict:
    if not level:
        return {}
    if style == llama_thinking.BUDGET_STYLE:
        return llama_thinking.budget_body(level)
    if _is_openrouter(base_url):
        return {"reasoning": {"enabled": False} if level == th.OFF else {"effort": level}}
    return {"reasoning_effort": "none" if level == th.OFF else level}


def _model_info(row: dict, local: dict) -> ModelInfo | None:
    """The model's metadata, or None for a model the agent cannot use (embeddings, or a
    server that says the model cannot call tools)."""
    supported = row.get("supported_parameters")
    top = row.get("top_provider") if isinstance(row.get("top_provider"), dict) else {}
    context = th.positive_int(row.get("context_length"))
    output = th.positive_int(top.get("max_completion_tokens"))
    supports_tools, reasoning, can_disable = None, False, False
    if isinstance(supported, list):  # OpenRouter
        supports_tools = "tools" in supported
        reasoning = can_disable = "reasoning" in supported or "include_reasoning" in supported
    label = str(row.get("name") or "")
    details = {k: v for k, v in row.items() if k not in ("id", "object")}
    studio = local.get("lm_studio")
    if isinstance(studio, dict):
        if studio.get("type") in ("embeddings", "embedding"):
            return None
        caps = studio.get("capabilities")
        if isinstance(caps, list):
            supports_tools = "tool_use" in caps or None
            reasoning = any("reason" in str(c) or "think" in str(c) for c in caps)
        context = th.positive_int(studio.get("max_context_length")) or context
        details["lm_studio"] = studio
    shown = local.get("ollama")
    if isinstance(shown, dict) and shown:
        caps = shown.get("capabilities")
        if isinstance(caps, list) and caps:
            if "completion" not in caps:
                return None
            supports_tools = "tools" in caps
            reasoning = can_disable = "thinking" in caps
        info = shown.get("model_info") if isinstance(shown.get("model_info"), dict) else {}
        context = next((th.positive_int(v) for k, v in info.items()
                        if k.endswith(".context_length") and th.positive_int(v)), context)
        details["ollama"] = {k: shown[k] for k in ("details", "capabilities") if k in shown}
    if supports_tools is False or ("embed" in row["id"].lower() and not supports_tools):
        return None
    levels = th.levels(can_disable=can_disable) if reasoning else []
    props = local.get("llamacpp")
    caps = props.get("chat_template_caps") if isinstance(props, dict) else row.get("chat_template_caps")
    if row.get("owned_by") == "llamacpp" or isinstance(caps, dict) or isinstance(props, dict):
        props = props if isinstance(props, dict) else row
        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
        context = th.positive_int(meta.get("n_ctx_train")) or context
        caps = caps if isinstance(caps, dict) else {}
        levels, style = llama_thinking.controls(props)
        if style:
            details["thinking_style"] = style
        if style == llama_thinking.BUDGET_STYLE:
            details["thinking_budget_presets"] = dict(llama_thinking.BUDGETS)
        if caps.get("supports_tools") is False or caps.get("supports_tool_calls") is False:
            return None
        if caps.get("supports_tools") is True:
            supports_tools = True
        settings = props.get("default_generation_settings")
        if isinstance(settings, dict):
            context = th.positive_int(settings.get("n_ctx")) or context
        details["llamacpp"] = llama_thinking.metadata(props)
    return ModelInfo(row["id"], label, context, output, supports_tools, levels, details)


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
