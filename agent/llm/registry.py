"""Provider kinds, presets, and the bridge from an ``LLMConnection`` row (SPEC 6.1, 6.4).

Adding a provider is one adapter file and one line in ``_FACTORIES``. The runtime gets a
provider for a run with ``build_provider(conversation.connection, timeout_s=...)``. Tests
plug in a fake with ``register_kind`` (see ``agent.tests.support.install_fake_provider``).
"""

import threading
from dataclasses import dataclass
from typing import Callable

from agent.conf import agent_conf
from agent.security import crypto
from agent.security.url_policy import check_connection_url

from .base import ConnectionConfig, LLMProvider
from .anthropic_compat import AnthropicCompatibleProvider
from .google_genai import GoogleProvider
from .openai_compat import OpenAICompatibleProvider

Factory = Callable[[ConnectionConfig], LLMProvider]

_FACTORIES: dict[str, Factory] = {
    OpenAICompatibleProvider.kind: OpenAICompatibleProvider,
    AnthropicCompatibleProvider.kind: AnthropicCompatibleProvider,
    GoogleProvider.kind: GoogleProvider,
}
KIND_LABELS = {
    OpenAICompatibleProvider.kind: "OpenAI-compatible",
    AnthropicCompatibleProvider.kind: "Anthropic-compatible",
    GoogleProvider.kind: "Google API",
}
_lock = threading.Lock()


class UnknownProviderKind(LookupError):
    pass


@dataclass(frozen=True)
class Preset:
    """A ready-made connection, grouped in the form by ``kind``. The model is optional:
    the connection's models are fetched from the server."""

    name: str
    kind: str
    base_url: str
    needs_api_key: bool


DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
PRESETS = (
    Preset("OpenRouter", "openai_compatible", DEFAULT_BASE_URL, True),
    Preset("OpenAI", "openai_compatible", "https://api.openai.com/v1", True),
    Preset("LM Studio", "openai_compatible", "http://localhost:1234/v1", False),
    Preset("Ollama", "openai_compatible", "http://localhost:11434/v1", False),
    Preset("Anthropic", "anthropic_compatible", "https://api.anthropic.com", True),
    Preset("Google Gemini", "google", "https://generativelanguage.googleapis.com", True),
)


def provider_kinds() -> tuple[str, ...]:
    return tuple(_FACTORIES)


def provider_factory(kind: str) -> Factory:
    try:
        return _FACTORIES[kind]
    except KeyError:
        raise UnknownProviderKind(f"Unknown provider kind {kind!r}") from None


def register_kind(kind: str, factory: Factory) -> Callable[[], None]:
    """Add a provider kind; return a function that removes it again."""
    with _lock:
        if kind in _FACTORIES:
            raise ValueError(f"Provider kind {kind!r} is already registered")
        _FACTORIES[kind] = factory

    def undo():
        with _lock:
            _FACTORIES.pop(kind, None)

    return undo


def _optional(value, cast):
    return None if value in (None, "") else cast(value)


def connection_config(connection, *, timeout_s: float | None = None) -> ConnectionConfig:
    """A ConnectionConfig for the row: URL policy checked, API key decrypted.

    ``max_output_tokens`` and ``context_window`` fall back to
    ``agent_conf.DEFAULT_MAX_OUTPUT_TOKENS`` and ``DEFAULT_CONTEXT_WINDOW`` (the only place
    those defaults apply), so they are never None. Raises UrlPolicyError and
    crypto.DecryptionError.
    """
    base_url = connection.base_url
    if base_url or connection.provider == OpenAICompatibleProvider.kind:
        base_url = check_connection_url(base_url)
    params = connection.params or {}
    return ConnectionConfig(
        kind=connection.provider,
        base_url=base_url,
        api_key=crypto.decrypt(connection.encrypted_api_key),
        default_model=connection.model_for(),
        max_output_tokens=(_optional(params.get("max_output_tokens"), int)
                           or agent_conf.DEFAULT_MAX_OUTPUT_TOKENS),
        context_window=(_optional(params.get("context_window"), int)
                        or agent_conf.DEFAULT_CONTEXT_WINDOW),
        temperature=_optional(params.get("temperature"), float),
        extra=dict(params.get("extra") or {}),
        timeout_s=timeout_s if timeout_s is not None else agent_conf.LIMITS["model_timeout_s"],
        connection_id=connection.pk,
        name=connection.name,
    )


def build_provider(connection, *, timeout_s: float | None = None) -> LLMProvider:
    factory = provider_factory(connection.provider)
    return factory(connection_config(connection, timeout_s=timeout_s))
