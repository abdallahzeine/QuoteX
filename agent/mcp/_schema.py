"""Whether an MCP tool's input schema can be used by the dispatcher's validator."""

from typing import Any, Mapping

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

PERMISSIVE_SCHEMA: Mapping[str, Any] = {"type": "object"}


def _refs(node: Any):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _refs(item)


def _usable(schema: Any) -> bool:
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return False
    Draft202012Validator.check_schema(schema)  # unknown types, bad patterns, bad keywords
    resolver = Registry().resolver_with_root(
        Resource.from_contents(schema, default_specification=DRAFT202012))
    for ref in _refs(schema):
        resolver.lookup(ref)  # a reference that cannot be resolved fails here, not at call time
    return True


def usable_schema(schema: Any) -> Mapping[str, Any]:
    """``schema`` when ``validate_arguments`` can run it, else a permissive object schema
    (the server checks its own arguments)."""
    try:
        return schema if _usable(schema) else PERMISSIVE_SCHEMA
    except Exception:  # SchemaError, Unresolvable, re.error, RecursionError ...
        return PERMISSIVE_SCHEMA
