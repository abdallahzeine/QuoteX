"""Adapter for the Google Gemini API, over ``ChatGoogleGenerativeAI``.

``list_models`` keeps the models that can generate content, with their input and output
token limits and whether they think. Gemini 3 models take a thinking level
(``details.thinking_style == "level"``: low or high, never off); earlier thinking models take
a token budget, where 0 turns thinking off on the models that allow it (not the Pro models).
Function-call thought signatures are kept and replayed by ``chat_base``.
"""

from . import thinking as th
from .base import ModelInfo
from .chat_base import ChatModelProvider, as_provider_error
from .types import ModelRequest, StopReason

DEFAULT_URL = "https://generativelanguage.googleapis.com"


class GoogleProvider(ChatModelProvider):
    kind = "google"
    _FINISH = {"MAX_TOKENS": StopReason.MAX_TOKENS, "SAFETY": StopReason.REFUSED,
               "RECITATION": StopReason.REFUSED, "PROHIBITED_CONTENT": StopReason.REFUSED,
               "BLOCKLIST": StopReason.REFUSED, "SPII": StopReason.REFUSED}

    def _chat(self, request: ModelRequest):
        from langchain_google_genai import ChatGoogleGenerativeAI

        config, params = self.config, dict(request.params)
        options = _thinking_options(th.requested(params), params.get("thinking_style"))
        temperature = params.get("temperature", config.temperature)
        if temperature is not None:
            options["temperature"] = temperature
        extra = {**config.extra, **params.get("extra", {})}
        return ChatGoogleGenerativeAI(
            model=request.model or config.default_model, google_api_key=config.api_key or None,
            base_url=_base(config.base_url),
            max_output_tokens=request.max_output_tokens or config.max_output_tokens,
            timeout=config.timeout_s, max_retries=0, include_thoughts=False,
            model_kwargs=extra, **options)

    def list_models(self) -> list[ModelInfo]:
        from google import genai

        config = self.config
        try:
            client = genai.Client(api_key=config.api_key, http_options={
                "base_url": _base(config.base_url), "timeout": int(config.timeout_s * 1000)})
            rows = [row.model_dump(mode="json", exclude_none=True)
                    for row in client.models.list(config={"page_size": 1000})]
        except Exception as error:
            raise as_provider_error(error) from error
        infos = (_model_info(row) for row in rows
                 if "generateContent" in (row.get("supported_actions") or []))
        return sorted((info for info in infos if info.id), key=lambda info: info.id)


def _base(url: str) -> str:
    return (url or DEFAULT_URL).rstrip("/")


def _thinking_options(level: str, style: str | None) -> dict:
    if not level:
        return {}
    if style == "level":
        return {"thinking_level": "low" if level in (th.OFF, th.LOW) else "high"}
    return {"thinking_budget": 0 if level == th.OFF else th.BUDGETS[level]}


def _model_info(row: dict) -> ModelInfo:
    model = str(row.get("name") or "").removeprefix("models/")
    details = {k: v for k, v in row.items() if k != "name"}
    levels = []
    if row.get("thinking"):
        if model.startswith("gemini-3"):
            details["thinking_style"] = "level"
            levels = [th.LOW, th.HIGH]
        else:
            details["thinking_style"] = "budget"
            levels = th.levels(can_disable="pro" not in model)
    return ModelInfo(model, str(row.get("display_name") or ""),
                     th.positive_int(row.get("input_token_limit")),
                     th.positive_int(row.get("output_token_limit")), True, levels, details)
