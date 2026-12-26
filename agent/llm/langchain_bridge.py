"""Canonical types to and from LangChain messages, for adapters built on LangChain chat
models (SPEC 6.3, 6.4). Nothing here is specific to one provider.

``to_langchain`` turns a request into one system message and the history. Tool results
become ``ToolMessage``s placed before any text of the same user message; a result flagged
``is_error`` gets ``status="error"`` and an ``Error:`` prefix, for providers that have no
error flag. ``translate_stream`` turns ``AIMessageChunk``s into TextDelta and
ToolUseStarted events and one final Completed.

Tool arguments are parsed strictly with ``json.loads`` (LangChain's own parsing accepts
partial JSON). Arguments that are not a JSON object become
``ToolUseBlock(input={}, invalid_arguments=<raw text>)``. Such a call is replayed with
``{}`` as its arguments, in block order with the valid ones: some local servers parse every
earlier tool call's arguments as JSON and reject the whole request otherwise. The raw text
reaches the model through the call's error tool result (``runtime.dispatcher``).

Adapters that pass ``provider`` keep what that provider needs replayed verbatim (thinking
blocks with their signatures, Gemini function-call thought signatures) as one
``OpaqueBlock`` per assistant message; ``to_langchain`` replays it only to the same
provider kind and drops it for any other.
"""

import json
import uuid
from typing import Iterable, Iterator, Mapping

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from .types import (Completed, Message, ModelRequest, OpaqueBlock, StopReason, StreamEvent,
                    TextBlock, TextDelta, ToolResultBlock, ToolUseBlock, ToolUseStarted, Usage,
                    text_of, tool_uses)

_REPLAYED_PARTS = ("thinking", "redacted_thinking")
_REPLAYED_KWARGS = ("__gemini_function_call_thought_signatures__",)


def to_langchain(request: ModelRequest, provider: str | None = None) -> list:
    """One system message (the parts joined by blank lines), then the history.
    ``provider`` selects which ``OpaqueBlock``s are replayed."""
    messages = []
    system = "\n\n".join(part.text for part in request.system if part.text)
    if system:
        messages.append(SystemMessage(system))
    for message in request.messages:
        messages.extend(_assistant(message, provider) if message.role == "assistant"
                        else _user(message))
    return messages


def _user(message: Message) -> list:
    out = [ToolMessage(content=("Error: " if block.is_error else "") + block.content,
                       tool_call_id=block.tool_use_id,
                       status="error" if block.is_error else "success")
           for block in message.content if isinstance(block, ToolResultBlock)]
    text = text_of(message)
    return out + [HumanMessage(text)] if text else out


def _assistant(message: Message, provider: str | None) -> list:
    parts, kwargs = [], {}
    for block in message.content:
        if isinstance(block, OpaqueBlock) and provider and block.provider == provider:
            parts.extend(block.data.get("content") or [])
            kwargs.update(block.data.get("additional_kwargs") or {})
    text = text_of(message)
    content = [*parts, *([{"type": "text", "text": text}] if text else [])] if parts else text
    return [AIMessage(
        content=content, additional_kwargs=kwargs,
        tool_calls=[{"type": "tool_call", "id": use.id, "name": use.name,
                     "args": {} if use.invalid_arguments is not None else dict(use.input)}
                    for use in tool_uses(message)],
    )]


def translate_stream(chunks: Iterable, finish_reasons: Mapping[str, StopReason],
                     provider: str | None = None) -> Iterator[StreamEvent]:
    """Events for a stream of AIMessageChunks. ``finish_reasons`` maps the provider's
    finish reason to a stop reason; unmapped reasons give TOOL_USE when the message has
    tool uses, else END. Tool-call ids are unique within the message (``_CallIds``).
    With ``provider``, replay-only content is kept as an ``OpaqueBlock`` of that kind."""
    aggregate, ids = None, _CallIds()
    for chunk in chunks:
        aggregate = chunk if aggregate is None else aggregate + chunk
        text = _text(chunk.content)
        if text:
            yield TextDelta(text)
        for part in chunk.tool_call_chunks:
            key = _key(part)
            if part.get("name") and key is not None and key not in ids:
                yield ToolUseStarted(ids.assign(key, part.get("id")), part["name"])
    yield _completed(aggregate, finish_reasons, ids, provider)


class _CallIds:
    """One id per tool call of a message. A missing id, or one an earlier call of the same
    message already uses, is replaced by a generated ``call_<12 hex>`` id; some servers send
    no id or the same id for every call."""

    def __init__(self):
        self._by_key, self._used = {}, set()

    def __contains__(self, key) -> bool:
        return key in self._by_key

    def assign(self, key, wanted: str | None) -> str:
        if key not in self._by_key:
            call_id = wanted if wanted and wanted not in self._used else _new_id()
            self._by_key[key] = call_id
            self._used.add(call_id)
        return self._by_key[key]


def _new_id() -> str:
    return f"call_{uuid.uuid4().hex[:12]}"


def _key(part, position: int | None = None):
    """Chunks of one call share an index; without one, its id; else its position."""
    if part.get("index") is not None:
        return ("index", part["index"])
    if part.get("id"):
        return ("id", part["id"])
    return None if position is None else ("position", position)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content
                   if isinstance(part, dict) and part.get("type") == "text")


def _completed(aggregate, finish_reasons, ids: _CallIds, provider: str | None = None
               ) -> Completed:
    if aggregate is None:
        return Completed(Message("assistant", ()), StopReason.END, Usage())
    text = _text(aggregate.content)
    opaque = _opaque(aggregate, provider) if provider else None
    blocks = ([opaque] if opaque else []) + ([TextBlock(text)] if text else []) + [
        _tool_use(part, ids.assign(_key(part, position), part.get("id")))
        for position, part in enumerate(aggregate.tool_call_chunks)]
    metadata = aggregate.response_metadata
    finish = metadata.get("finish_reason") or metadata.get("stop_reason")
    has_tools = any(isinstance(block, ToolUseBlock) for block in blocks)
    stop = finish_reasons.get(finish) or (StopReason.TOOL_USE if has_tools else StopReason.END)
    return Completed(Message("assistant", blocks), stop, _usage(aggregate.usage_metadata))


def _opaque(aggregate, provider: str) -> OpaqueBlock | None:
    content = aggregate.content if isinstance(aggregate.content, list) else []
    parts = [{k: v for k, v in part.items() if k != "index"} for part in content
             if isinstance(part, dict) and part.get("type") in _REPLAYED_PARTS]
    kwargs = {key: aggregate.additional_kwargs[key] for key in _REPLAYED_KWARGS
              if aggregate.additional_kwargs.get(key)}
    if not parts and not kwargs:
        return None
    return OpaqueBlock(provider, {"content": parts, "additional_kwargs": kwargs})


def _tool_use(part, call_id: str) -> ToolUseBlock:
    raw = part.get("args") or ""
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
