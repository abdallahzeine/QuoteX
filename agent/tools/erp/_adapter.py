"""Shared plumbing for ERP tools (SPEC 8.3).

The one place that knows service errors, wire field names and record URLs. Every ERP
toolset declares its tools with ``erp_tool``; handlers call services directly and let
``ServiceError`` propagate, and ``erp_tool`` turns it into an error result.
"""

import dataclasses
import functools
import re
from typing import Any, Callable, Mapping

from backend.payloads.common import page_envelope
from backend.services.errors import (Conflict, NotFound, RuleViolation, ServiceError,
                                     ValidationFailed)

from agent.tools.base import ObjectRef, Risk, Tool, ToolContext, ToolResult

# Spelling fixed everywhere between tool names (left) and service wire names (right).
SPELLING = {"manufacturer": "manfacturer"}

# SPA path of each record kind ({id} is the record id).
RECORD_URLS = {
    "tax": "/taxes/",
    "customer": "/customers/{id}/",
    "company": "/companies/{id}/",
    "product": "/products/{id}/",
    "quote": "/quotes/{id}/",
    "sales_order": "/sales-orders/{id}/",
    "delivery_note": "/delivery-notes/{id}/",
    "invoice": "/invoices/{id}/",
    "print_template": "/settings/print-templates/",
    "dashboard": "/",
}

PAGE_ARG = {"type": "integer", "minimum": 1,
            "description": "Page number, starting at 1. Ask for the next page when has_next "
                           "is true; do not try to fetch everything."}
DATE_ARG = {"type": "string", "format": "date", "description": "A date as YYYY-MM-DD."}
INVALID_DATA = "Some fields are not valid. Correct them and call the tool again."


def id_arg(record: str) -> dict:
    return {"type": "integer", "minimum": 1, "description": f"The id of the {record}."}


def text_arg(description: str, max_length: int | None = None) -> dict:
    schema = {"type": "string", "description": description}
    if max_length:
        schema["maxLength"] = max_length
    return schema


def record_ref(kind: str, record_id: int, label: str) -> ObjectRef:
    return ObjectRef(kind, record_id, label, RECORD_URLS.get(kind, "").format(id=record_id))


def quote_label(quote_id: int) -> str:
    return f"Quote #{quote_id}"


def quote_ref(quote_id: int) -> ObjectRef:
    return record_ref("quote", quote_id, quote_label(quote_id))


# --------------------------------------------------------------------------- names

def _rename(value: Any, names: Mapping[str, str]) -> Any:
    if isinstance(value, Mapping):
        return {names.get(key, key): _rename(item, names) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_rename(item, names) for item in value]
    return value


def to_wire(args: Mapping, renames: Mapping[str, str] | None = None, *,
            exclude: tuple[str, ...] = ()) -> dict:
    """Tool arguments to a service ``data`` dict: drop ``exclude`` (ids passed as
    positional arguments), apply ``renames`` (tool name to wire name) and SPELLING, at
    every depth."""
    kept = {key: value for key, value in args.items() if key not in exclude}
    return _rename(kept, {**SPELLING, **(renames or {})})


def to_tool_names(value: Any, renames: Mapping[str, str] | None = None) -> Any:
    """Service output (payloads, error details) with wire names turned back."""
    names = {**SPELLING, **(renames or {})}
    return _rename(value, {wire: name for name, wire in names.items()})


# --------------------------------------------------------------------------- results

def record_result(payload: Mapping, *, ref: ObjectRef, summary: str,
                  renames: Mapping[str, str] | None = None) -> ToolResult:
    """One record: the payload with wire names turned back (``renames`` and SPELLING)."""
    return ToolResult(content=to_tool_names(payload, renames), summary=summary, refs=(ref,))


def page_result(page, row: Callable, *, kind: str, noun: str, plural: str | None = None,
                label: Callable[[Mapping], str] = lambda item: item["name"],
                renames: Mapping[str, str] | None = None) -> ToolResult:
    """A list tool's result: the service's page envelope with wire names turned back, a
    count summary ("1 company", "3 companies"; ``plural`` defaults to ``noun + "s"``) and
    one ref per row."""
    envelope = to_tool_names(page_envelope(page, row), renames)
    word = noun if envelope["count"] == 1 else (plural or f"{noun}s")
    summary = (f"{envelope['count']} {word} "
               f"(page {envelope['page']} of {envelope['num_pages']}).")
    refs = [record_ref(kind, item["id"], label(item)) for item in envelope["results"]]
    return ToolResult(content=envelope, summary=summary, refs=refs)


def deleted_result(ref: ObjectRef, summary: str, *, kind: str | None = None) -> ToolResult:
    """A deletion. The ref has no url: the record is gone, so there is no page to open.

    ``kind`` overrides the content's kind when the ref points at a parent that still
    exists (a customer action's ref is its customer); that ref keeps its url.
    """
    content = {"deleted": True, "kind": kind or ref.kind, "id": ref.id, "label": ref.label}
    if kind is None:
        ref = dataclasses.replace(ref, url="")
    return ToolResult(content=content, summary=summary, refs=(ref,))


# Django model class name a service raises NotFound with -> the record kind (the same names
# refs use). The model names are the database's, some misspelled, and never shown.
MODEL_KINDS = {"Coustomer": "customer", "CustomerAction": "customer_action",
               "Tax": "tax", "Company": "company", "Product": "product", "Quote": "quote",
               "SalesOrder": "sales_order", "DeliveryNote": "delivery_note",
               "Invoice": "invoice"}
NOUNS = {"tax": "tax profile"}


def _missing_result(error: NotFound) -> ToolResult:
    kind = MODEL_KINDS.get(error.model_name) or re.sub(
        r"(?<!^)(?=[A-Z])", "_", error.model_name).lower()
    noun = NOUNS.get(kind, kind.replace("_", " "))
    return ToolResult.error(f"No {noun} matches that id.", details={"kind": kind})


def error_result(error: ServiceError, renames: Mapping[str, str] | None = None) -> ToolResult:
    if isinstance(error, NotFound):
        return _missing_result(error)
    if isinstance(error, ValidationFailed):
        message = error.message if error.include_message else INVALID_DATA
        return ToolResult.error(message, details=to_tool_names(error.errors, renames))
    details = to_tool_names(dict(error.extra), renames) if error.extra else None
    if isinstance(error, Conflict):
        details = {"code": error.code, **(details or {})}
    if isinstance(error, RuleViolation) or details:
        return ToolResult.error(error.message, details=details)
    return ToolResult.error(error.message)


# --------------------------------------------------------------------------- declaration

def _guarded(handler: Callable, renames: Mapping[str, str] | None) -> Callable:
    @functools.wraps(handler)
    def run(ctx: ToolContext, args: dict) -> ToolResult:
        try:
            return handler(ctx, args)
        except ServiceError as error:
            return error_result(error, renames)
    return run


def erp_tool(name: str, description: str, *, risk: Risk, uses: tuple[str, ...],
             handler: Callable[[ToolContext, dict], ToolResult],
             properties: Mapping[str, dict] | None = None, required: tuple[str, ...] = (),
             renames: Mapping[str, str] | None = None,
             min_properties: int | None = None) -> Tool:
    """Declare an ERP tool: a closed object schema, source "erp", service errors guarded.

    ``renames`` maps tool argument names to wire names; error details are mapped back.
    """
    schema = {"type": "object", "properties": dict(properties or {}),
              "required": list(required), "additionalProperties": False}
    if min_properties is not None:
        schema["minProperties"] = min_properties
    return Tool(name=name, description=description, input_schema=schema, risk=risk,
                source="erp", handler=_guarded(handler, renames), uses=tuple(uses))
