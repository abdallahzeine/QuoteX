"""Tool contract (SPEC 8.1)."""

from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from agent.llm.types import ToolSpec
from agent.tools.base import (
    ObjectRef,
    Risk,
    Tool,
    ToolContext,
    ToolResult,
    mcp_source,
    render_content,
)


def _handler(ctx, args):
    return ToolResult(content=args)


def _tool(**overrides):
    values = dict(
        name="tax_list", description="List taxes.", input_schema={"type": "object"},
        risk=Risk.READ, source="erp", handler=_handler,
    )
    values.update(overrides)
    return Tool(**values)


class ToolTests(SimpleTestCase):
    def test_risk_values(self):
        self.assertEqual(
            [risk.value for risk in Risk], ["read", "write", "destructive", "external"]
        )

    def test_name_pattern_is_enforced(self):
        for name in ("tax_list", "abc", "a" * 64, "mcp__files__read_file"):
            with self.subTest(name=name):
                _tool(name=name)
        for name in ("ab", "Tax_list", "1tax", "tax-list", "a" * 65, ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _tool(name=name)

    def test_source_and_risk_are_checked(self):
        with self.assertRaises(ValueError):
            _tool(source="shell")
        with self.assertRaises(ValueError):
            _tool(risk="read")
        _tool(source=mcp_source("files"), risk=Risk.EXTERNAL)

    def test_taints_follows_external_risk(self):
        self.assertFalse(_tool().taints)
        self.assertTrue(_tool(risk=Risk.EXTERNAL, source="web").taints)

    def test_spec_is_what_the_model_sees(self):
        spec = _tool(uses=("taxes.list_taxes",)).spec()
        self.assertEqual(spec, ToolSpec("tax_list", "List taxes.", {"type": "object"}))

    def test_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            _tool().name = "other"


class ResultTests(SimpleTestCase):
    def test_defaults(self):
        result = ToolResult(content={"id": 1})
        self.assertFalse(result.is_error)
        self.assertEqual(result.summary, "")
        self.assertEqual(result.refs, ())
        self.assertFalse(result.tainted)

    def test_error_helper(self):
        result = ToolResult.error("Tax not found.", details={"id": ["bad"]})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, {"error": "Tax not found.", "details": {"id": ["bad"]}})
        self.assertEqual(result.summary, "Tax not found.")
        self.assertEqual(ToolResult.error("x").content, {"error": "x"})

    def test_refs_are_a_tuple(self):
        result = ToolResult(content=None, refs=[ObjectRef("tax", 1, "VAT")])
        self.assertEqual(result.refs, (ObjectRef("tax", 1, "VAT"),))

    def test_object_ref_json(self):
        self.assertEqual(
            ObjectRef("quote", 12, "Quote #12", "/quotes/12/").to_json(),
            {"kind": "quote", "id": 12, "label": "Quote #12", "url": "/quotes/12/"},
        )

    def test_render_content(self):
        self.assertEqual(render_content("plain"), "plain")
        self.assertEqual(render_content({"b": 1, "a": "é"}), '{"b": 1, "a": "é"}')
        self.assertEqual(render_content(None), "null")


class ContextTests(SimpleTestCase):
    def test_cancelled_defaults_to_false(self):
        ctx = ToolContext(user=None, conversation_id=1, run_id=2, tool_call_id=3)
        self.assertFalse(ctx.cancelled())
