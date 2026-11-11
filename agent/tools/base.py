"""The tool contract (SPEC 8.1).

A tool is a frozen declaration plus a handler ``(ToolContext, dict) -> ToolResult``. The
dispatcher validates arguments against ``input_schema`` before the handler runs, so a
handler may index required arguments directly. Handlers return error results for expected
failures; anything they raise is caught by the dispatcher and reported as "internal error".

Taint (SPEC 8.5): a run becomes tainted after any call of a tool whose ``taints`` is true
(every EXTERNAL tool), whatever its outcome, or after any result with ``tainted=True``.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from django.db import models
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from agent.llm.types import ToolSpec

TOOL_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
STATIC_SOURCES = ("erp", "web", "memory", "skill")
MCP_SOURCE_PREFIX = "mcp:"


class Risk(models.TextChoices):
    READ = "read", "Read"
    WRITE = "write", "Write"
    DESTRUCTIVE = "destructive", "Destructive"
    EXTERNAL = "external", "External"


def mcp_source(slug: str) -> str:
    return f"{MCP_SOURCE_PREFIX}{slug}"


def _never() -> bool:
    return False


@dataclass(frozen=True)
class ObjectRef:
    """A record a tool read or changed. ``url`` is the record's SPA path, e.g. /quotes/12/."""

    kind: str
    id: int | str
    label: str = ""
    url: str = ""

    def to_json(self) -> dict:
        return {"kind": self.kind, "id": self.id, "label": self.label, "url": self.url}


@dataclass(frozen=True)
class ToolContext:
    user: Any
    conversation_id: int
    run_id: int
    tool_call_id: int
    cancelled: Callable[[], bool] = _never


@dataclass(frozen=True)
class ToolResult:
    content: Any  # JSON-serialisable; rendered to text for the model
    is_error: bool = False
    summary: str = ""  # one line for the UI and the audit trail
    refs: tuple[ObjectRef, ...] = ()
    tainted: bool = False  # set when the content came from outside the workspace

    def __post_init__(self):
        object.__setattr__(self, "refs", tuple(self.refs))

    @classmethod
    def error(cls, message: str, *, details: Any = None, summary: str = "") -> "ToolResult":
        content = {"error": message}
        if details is not None:
            content["details"] = details
        return cls(content=content, is_error=True, summary=summary or message)


@dataclass(frozen=True)
class Tool:
    name: str  # ^[a-z][a-z0-9_]{2,63}$
    description: str  # written for the model: when to use it, what it returns
    input_schema: Mapping[str, Any]  # JSON Schema
    risk: Risk
    source: str  # "erp", "web", "memory", "skill" or "mcp:<slug>"
    handler: Callable[[ToolContext, dict], ToolResult] = field(compare=False)
    uses: tuple[str, ...] = ()  # "<domain>.<function>" service functions (ERP tools only)

    def __post_init__(self):
        if not TOOL_NAME_PATTERN.match(self.name):
            raise ValueError(f"Invalid tool name {self.name!r}")
        if not isinstance(self.risk, Risk):
            raise ValueError(f"Tool {self.name} risk must be a Risk, not {self.risk!r}")
        if self.source not in STATIC_SOURCES and not self.source.startswith(MCP_SOURCE_PREFIX):
            raise ValueError(f"Tool {self.name} has unknown source {self.source!r}")
        object.__setattr__(self, "uses", tuple(self.uses))

    @property
    def taints(self) -> bool:
        return self.risk == Risk.EXTERNAL

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.input_schema)


def validate_arguments(schema: Mapping[str, Any], args: Any) -> None:
    """Check ``args`` against a tool's ``input_schema`` the way the dispatcher does: JSON
    Schema draft 2020-12 with format checking (``date``, ``email``, ``uri`` ...). Raises
    ``jsonschema.ValidationError`` (the best match) for the first problem."""
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    error = best_match(validator.iter_errors(args))
    if error is not None:
        raise error


def render_content(content: Any) -> str:
    """The text the model receives for a result's content (before truncation)."""
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, default=str)
