"""Adapter for Anthropic-compatible Messages endpoints, over ``ChatAnthropic``.

Covers Anthropic itself and servers that speak its Messages API. ``list_models`` keeps
the Models API metadata: context window, output limit and the thinking capability (which
thinking types and effort levels the model accepts). A thinking level becomes adaptive
thinking with that effort, or, for a model without adaptive thinking
(``details.thinking_style == "budget"``), a token budget; ``off`` disables thinking.
With thinking on, temperature is left out (the API rejects it) and ``max_tokens`` is raised
above the budget.
"""

import anthropic

from . import thinking as th
from .base import ModelInfo
from .chat_base import ChatModelProvider, as_provider_error
from .types import ModelRequest, StopReason

NO_KEY = "not-needed"
DEFAULT_URL = "https://api.anthropic.com"


class AnthropicCompatibleProvider(ChatModelProvider):
    kind = "anthropic_compatible"
    _FINISH = {"max_tokens": StopReason.MAX_TOKENS, "refusal": StopReason.REFUSED}

    def _chat(self, request: ModelRequest):
        from langchain_anthropic import ChatAnthropic

        config, params = self.config, dict(request.params)
        max_tokens = request.max_output_tokens or config.max_output_tokens
        options = dict(_thinking_options(th.requested(params), params.get("thinking_style")))
        if "budget_tokens" in options.get("thinking", {}):
            max_tokens = max(max_tokens or 0, options["thinking"]["budget_tokens"] + 4096)
        temperature = params.get("temperature", config.temperature)
        if temperature is not None and not _thinks(options):
            options["temperature"] = temperature
        extra = {**config.extra, **params.get("extra", {})}
        return ChatAnthropic(
            model=request.model or config.default_model, api_key=config.api_key or NO_KEY,
            base_url=_base(config.base_url), max_tokens=max_tokens,
            timeout=config.timeout_s, max_retries=0, stream_usage=True,
            model_kwargs=extra, **options)

    def list_models(self) -> list[ModelInfo]:
        try:
            rows = [row.model_dump(mode="json") for row in self._client().models.list(limit=1000)]
        except Exception as error:
            raise as_provider_error(error) from error
        return sorted((_model_info(row) for row in rows if isinstance(row.get("id"), str)),
                      key=lambda info: info.id)

    def _client(self) -> anthropic.Anthropic:
        config = self.config
        return anthropic.Anthropic(api_key=config.api_key or NO_KEY, base_url=_base(config.base_url),
                                   timeout=config.timeout_s, max_retries=0,
                                   http_client=self._http_client)


def _base(url: str) -> str:
    url = (url or DEFAULT_URL).rstrip("/")
    return url[:-3] if url.endswith("/v1") else url  # the SDK adds /v1 itself


def _thinks(options: dict) -> bool:
    return options.get("thinking", {}).get("type") in ("enabled", "adaptive")


def _thinking_options(level: str, style: str | None) -> dict:
    if not level:
        return {}
    if level == th.OFF:
        return {"thinking": {"type": "disabled"}}
    if style == "budget":
        return {"thinking": {"type": "enabled", "budget_tokens": th.BUDGETS[level]}}
    return {"thinking": {"type": "adaptive"}, "reasoning_effort": level}


def _supported(node, *path) -> bool:
    for key in path:
        node = node.get(key) if isinstance(node, dict) else None
    return bool(node.get("supported")) if isinstance(node, dict) else False


def _model_info(row: dict) -> ModelInfo:
    caps = row.get("capabilities") if isinstance(row.get("capabilities"), dict) else {}
    details = {k: v for k, v in row.items() if k not in ("id", "type")}
    levels = []
    if _supported(caps, "thinking"):
        adaptive = _supported(caps, "thinking", "types", "adaptive")
        details["thinking_style"] = "adaptive" if adaptive else "budget"
        efforts = [level for level in th.EFFORTS if _supported(caps, "effort", level)] \
            if adaptive and _supported(caps, "effort") else th.EFFORTS
        levels = th.levels(can_disable=_supported(caps, "thinking", "types", "disabled"),
                           efforts=efforts)
    return ModelInfo(row["id"], str(row.get("display_name") or ""),
                     th.positive_int(row.get("max_input_tokens")),
                     th.positive_int(row.get("max_tokens")), True, levels, details)
