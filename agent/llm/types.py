"""The canonical message format the runtime speaks (SPEC 6.3).

Every adapter translates to and from these types. ``Message.content`` in the database
holds ``content_to_json(blocks)``; ``content_from_json`` reads it back. The JSON shapes:

    {"type": "text", "text": str}
    {"type": "tool_use", "id": str, "name": str, "input": dict, "invalid_arguments"?: str}
    {"type": "tool_result", "tool_use_id": str, "content": str, "is_error": bool}
    {"type": "opaque", "provider": str, "data": dict}

``"attachment"`` is reserved for files in chat (SPEC 1.2) and is rejected in version 1.
"""

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping, Sequence, Union

ROLES = ("user", "assistant")
RESERVED_BLOCK_TYPES = ("attachment",)


def _freeze(instance, name, cast):
    object.__setattr__(instance, name, cast(getattr(instance, name)))


@dataclass(frozen=True)
class TextBlock:
    text: str


@dataclass(frozen=True)
class ToolUseBlock:
    """A tool call requested by the model.

    ``invalid_arguments`` holds the raw argument text when the model sent arguments that
    are not a JSON object (SPEC 6.4). ``input`` is then ``{}``. The dispatcher answers such
    a call with an error result quoting the raw text, without running the tool; adapters
    replay the call with ``{}`` as its arguments, never the raw text.
    """

    id: str
    name: str
    input: Mapping[str, Any]
    invalid_arguments: str | None = None


@dataclass(frozen=True)
class ToolResultBlock:
    tool_use_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class OpaqueBlock:
    """Provider-specific content, replayed only to the same provider kind."""

    provider: str
    data: Mapping[str, Any]


Block = Union[TextBlock, ToolUseBlock, ToolResultBlock, OpaqueBlock]


@dataclass(frozen=True)
class Message:
    role: str
    content: Sequence[Block]

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"Message role must be one of {ROLES}, not {self.role!r}")
        _freeze(self, "content", tuple)


@dataclass(frozen=True)
class SystemPart:
    text: str
    stable: bool = True  # hint: rarely changes, so it may be cached where supported


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: Mapping[str, Any]


@dataclass(frozen=True)
class ModelRequest:
    """One model call. ``params`` may hold ``temperature`` and ``extra`` (a dict passed
    to the provider untouched); they override the connection's values."""

    model: str
    system: Sequence[SystemPart]
    messages: Sequence[Message]
    tools: Sequence[ToolSpec] = ()
    max_output_tokens: int | None = None
    params: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        for name in ("system", "messages", "tools"):
            _freeze(self, name, tuple)
        _freeze(self, "params", lambda value: MappingProxyType(dict(value)))


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(*(a + b for a, b in zip(self._values(), other._values())))

    def _values(self):
        return (self.input_tokens, self.output_tokens,
                self.cache_read_tokens, self.cache_write_tokens)

    def to_json(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any] | None) -> "Usage":
        data = data or {}
        return cls(**{key: int(data.get(key) or 0) for key in cls().to_json()})


class StopReason(str, Enum):
    END = "end"
    TOOL_USE = "tool_use"
    MAX_TOKENS = "max_tokens"
    REFUSED = "refused"


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolUseStarted:
    id: str
    name: str


@dataclass(frozen=True)
class Completed:
    message: Message
    stop_reason: StopReason
    usage: Usage


StreamEvent = Union[TextDelta, ToolUseStarted, Completed]


def block_to_json(block: Block) -> dict:
    if isinstance(block, TextBlock):
        return {"type": "text", "text": block.text}
    if isinstance(block, ToolUseBlock):
        data = {"type": "tool_use", "id": block.id, "name": block.name, "input": dict(block.input)}
        if block.invalid_arguments is not None:
            data["invalid_arguments"] = block.invalid_arguments
        return data
    if isinstance(block, ToolResultBlock):
        return {"type": "tool_result", "tool_use_id": block.tool_use_id,
                "content": block.content, "is_error": block.is_error}
    if isinstance(block, OpaqueBlock):
        return {"type": "opaque", "provider": block.provider, "data": dict(block.data)}
    raise TypeError(f"Not a content block: {block!r}")


def block_from_json(data: Any) -> Block:
    kind = data.get("type") if isinstance(data, Mapping) else None
    if kind == "text":
        return TextBlock(data["text"])
    if kind == "tool_use":
        return ToolUseBlock(data["id"], data["name"], dict(data.get("input") or {}),
                            data.get("invalid_arguments"))
    if kind == "tool_result":
        return ToolResultBlock(data["tool_use_id"], data["content"], bool(data.get("is_error")))
    if kind == "opaque":
        return OpaqueBlock(data["provider"], dict(data.get("data") or {}))
    raise ValueError(f"Unknown content block type: {kind!r}")


def content_to_json(blocks: Sequence[Block]) -> list[dict]:
    return [block_to_json(block) for block in blocks]


def content_from_json(data: Sequence[Any]) -> tuple[Block, ...]:
    return tuple(block_from_json(item) for item in data)


def message_to_json(message: Message) -> dict:
    return {"role": message.role, "content": content_to_json(message.content)}


def message_from_json(data: Mapping[str, Any]) -> Message:
    return Message(data["role"], content_from_json(data["content"]))


def text_of(message: Message) -> str:
    return "".join(block.text for block in message.content if isinstance(block, TextBlock))


def tool_uses(message: Message) -> tuple[ToolUseBlock, ...]:
    return tuple(block for block in message.content if isinstance(block, ToolUseBlock))
