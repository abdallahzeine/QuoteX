"""The provider protocol and the plain values adapters exchange (SPEC 6.2, 6.5).

Adapters never see Django models: ``agent.llm.registry`` builds a ``ConnectionConfig``
from an ``LLMConnection`` row, with the API key already decrypted.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar, Iterator, Mapping, Protocol, runtime_checkable

from .types import ModelRequest, StreamEvent


@dataclass(frozen=True)
class ProviderCapabilities:
    tools: bool = True
    parallel_tools: bool = True
    prompt_cache: bool = False
    vision: bool = False


@dataclass(frozen=True)
class ConnectionConfig:
    """Everything an adapter needs to reach a provider.

    ``extra`` is passed to the provider request body untouched. ``timeout_s`` bounds one
    request (``LIMITS["model_timeout_s"]``). Adapters do not retry; ``model_step`` does.
    """

    kind: str
    base_url: str = ""
    api_key: str = ""
    default_model: str = ""
    max_output_tokens: int | None = None
    context_window: int | None = None
    temperature: float | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)
    timeout_s: float = 120.0
    connection_id: int | None = None
    name: str = ""


@dataclass(frozen=True)
class ModelInfo:
    """One model a server lists, with what its metadata says about it.

    ``supports_tools`` is None when the server does not say. ``thinking`` lists the
    thinking levels (``agent.llm.thinking.LEVELS``) advertised for the model, empty when it does
    not reason or the server does not say. ``details`` keeps the server's other fields.
    """

    id: str
    label: str = ""
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_tools: bool | None = None
    thinking: list[str] = field(default_factory=list)
    details: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ConnectionCheck:
    """The result of "Test connection" (SPEC 6.1). ``supports_tools`` is None when the
    check could not get far enough to tell."""

    ok: bool
    message: str
    supports_tools: bool | None = None
    model: str = ""
    latency_ms: int | None = None


class ProviderErrorKind(str, Enum):
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    UNAVAILABLE = "unavailable"
    BAD_REQUEST = "bad_request"
    CONTEXT_TOO_LONG = "context_too_long"


RETRYABLE_KINDS = frozenset({ProviderErrorKind.RATE_LIMIT, ProviderErrorKind.UNAVAILABLE})


class ProviderError(Exception):
    """A provider failure, already classified. ``message`` is safe to show the user."""

    def __init__(self, kind: ProviderErrorKind | str, message: str,
                 retryable: bool | None = None):
        self.kind = ProviderErrorKind(kind)
        self.message = message
        self.retryable = self.kind in RETRYABLE_KINDS if retryable is None else retryable
        super().__init__(message)

    def __repr__(self):
        return f"ProviderError({self.kind.value!r}, {self.message!r}, retryable={self.retryable})"


@runtime_checkable
class LLMProvider(Protocol):
    kind: ClassVar[str]
    capabilities: ProviderCapabilities

    def __init__(self, connection: ConnectionConfig): ...

    def stream(self, request: ModelRequest) -> Iterator[StreamEvent]:
        """Yield TextDelta and ToolUseStarted events, then exactly one Completed.

        Raises ProviderError for every provider failure, before or during the stream.
        """

    def list_models(self) -> list[ModelInfo]:
        """The models the endpoint offers. Raises ProviderError."""

    def check(self) -> ConnectionCheck:
        """One small request: reachability, auth and tool support. Never raises
        ProviderError; failures are reported in the result."""
