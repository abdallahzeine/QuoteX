"""ERP tool plumbing: names, errors and results (SPEC 8.3)."""

from django.test import SimpleTestCase

from agent.tools.base import ObjectRef, Risk, ToolResult
from agent.tools.erp import _adapter as adapter
from agent.tests.support import tool_context
from backend.services.errors import Conflict, NotFound, RuleViolation, ValidationFailed


class WireNameTests(SimpleTestCase):
    def test_to_wire_renames_excludes_and_fixes_spelling_recursively(self):
        args = {"quote_id": 3, "customer_id": 4, "items": [
            {"product_id": 1, "unit_price": "2.00", "manufacturer": "Acme"}]}
        data = adapter.to_wire(args, {"customer_id": "customer", "product_id": "product"},
                               exclude=("quote_id",))
        self.assertEqual(data, {"customer": 4, "items": [
            {"product": 1, "unit_price": "2.00", "manfacturer": "Acme"}]})

    def test_to_tool_names_reverses_both(self):
        payload = {"customer": 4, "rows": [{"manfacturer": "Acme", "product": 1}]}
        self.assertEqual(adapter.to_tool_names(payload, {"customer_id": "customer"}),
                         {"customer_id": 4, "rows": [{"manufacturer": "Acme", "product": 1}]})


class ErrorTests(SimpleTestCase):
    def test_validation_failed_carries_field_errors_in_tool_names(self):
        error = ValidationFailed({"customer": ["Please select a customer."],
                                  "manfacturer": ["Too long."]})
        result = adapter.error_result(error, {"customer_id": "customer"})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content["details"], {
            "customer_id": ["Please select a customer."], "manufacturer": ["Too long."]})
        self.assertIn("not valid", result.content["error"])

    def test_validation_failed_with_its_own_message(self):
        error = ValidationFailed({"x": ["bad"]}, message="Invalid print template configuration.")
        self.assertEqual(adapter.error_result(error).content["error"],
                         "Invalid print template configuration.")

    def test_not_found_and_rule_violation_carry_the_message(self):
        self.assertEqual(adapter.error_result(NotFound("Tax")).content,
                         {"error": "No Tax matches the given query."})
        result = adapter.error_result(RuleViolation("Already converted.", extra={"sales_order": 5}))
        self.assertEqual(result.content, {"error": "Already converted.",
                                          "details": {"sales_order": 5}})
        conflict = adapter.error_result(Conflict("Linked.", code="restricted", extra={"stats": {}}))
        self.assertEqual(conflict.content["details"], {"code": "restricted", "stats": {}})

    def test_handlers_never_leak_service_errors(self):
        def handler(ctx, args):
            raise NotFound("Quote")

        tool = adapter.erp_tool("quote_get", "Get a quote.", risk=Risk.READ,
                                uses=("quotes.get_quote",), handler=handler,
                                properties={"quote_id": adapter.id_arg("quote")},
                                required=("quote_id",))
        result = tool.handler(tool_context(), {"quote_id": 1})
        self.assertEqual(result, ToolResult.error("No Quote matches the given query."))

    def test_other_exceptions_propagate_to_the_dispatcher(self):
        def handler(ctx, args):
            raise KeyError("bug")

        tool = adapter.erp_tool("dashboard_get", "d", risk=Risk.READ, uses=(), handler=handler)
        with self.assertRaises(KeyError):
            tool.handler(tool_context(), {})


class DeclarationTests(SimpleTestCase):
    def test_erp_tool_builds_a_closed_object_schema(self):
        tool = adapter.erp_tool("tax_get", "Get.", risk=Risk.READ, uses=("taxes.get_tax",),
                                handler=lambda ctx, args: None,
                                properties={"tax_id": adapter.id_arg("tax profile")},
                                required=("tax_id",), min_properties=1)
        self.assertEqual(tool.source, "erp")
        self.assertEqual(tool.input_schema, {
            "type": "object", "properties": {"tax_id": adapter.id_arg("tax profile")},
            "required": ["tax_id"], "additionalProperties": False, "minProperties": 1})

    def test_record_refs_use_spa_urls(self):
        self.assertEqual(adapter.record_ref("quote", 12, "Q-12"),
                         ObjectRef("quote", 12, "Q-12", "/quotes/12/"))
        self.assertEqual(adapter.record_ref("sales_order", 3, "SO").url, "/sales-orders/3/")
        self.assertEqual(adapter.record_ref("tax", 3, "VAT").url, "/taxes/")
        self.assertEqual(adapter.record_ref("unknown_kind", 3, "x").url, "")
