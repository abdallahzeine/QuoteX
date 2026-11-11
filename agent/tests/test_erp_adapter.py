"""ERP tool plumbing: names, errors and results (SPEC 8.3)."""

from types import SimpleNamespace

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
                         {"error": "No tax profile matches that id.",
                          "details": {"kind": "tax"}})
        result = adapter.error_result(RuleViolation("Already converted.", extra={"sales_order": 5}))
        self.assertEqual(result.content, {"error": "Already converted.",
                                          "details": {"sales_order": 5}})
        conflict = adapter.error_result(Conflict("Linked.", code="restricted", extra={"stats": {}}))
        self.assertEqual(conflict.content["details"], {"code": "restricted", "stats": {}})

    def test_not_found_names_the_record_in_plain_words_not_the_model_class(self):
        # The service raises NotFound with Django model names, some of them misspelled.
        names = {"Coustomer": ("customer", "customer"),
                 "CustomerAction": ("customer_action", "customer action"),
                 "SalesOrder": ("sales_order", "sales order"),
                 "DeliveryNote": ("delivery_note", "delivery note")}
        for model, (kind, noun) in names.items():
            with self.subTest(model=model):
                self.assertEqual(
                    adapter.error_result(NotFound(model)).content,
                    {"error": f"No {noun} matches that id.", "details": {"kind": kind}})

    def test_an_unlisted_model_still_gets_a_readable_message(self):
        self.assertEqual(adapter.error_result(NotFound("PrintPreset")).content,
                         {"error": "No print preset matches that id.",
                          "details": {"kind": "print_preset"}})

    def test_deleted_result_has_no_url_for_the_deleted_record(self):
        result = adapter.deleted_result(adapter.record_ref("customer", 5, "Acme"), "Gone.")
        self.assertEqual(result.refs, (ObjectRef("customer", 5, "Acme", ""),))
        self.assertEqual(result.content, {"deleted": True, "kind": "customer", "id": 5,
                                          "label": "Acme"})

    def test_deleted_result_keeps_the_url_of_a_parent_that_still_exists(self):
        parent = adapter.record_ref("customer", 5, "7")
        result = adapter.deleted_result(parent, "Gone.", kind="customer_action")
        self.assertEqual(result.refs, (parent,))
        self.assertEqual(result.refs[0].url, "/customers/5/")

    def test_handlers_never_leak_service_errors(self):
        def handler(ctx, args):
            raise NotFound("Quote")

        tool = adapter.erp_tool("quote_get", "Get a quote.", risk=Risk.READ,
                                uses=("quotes.get_quote",), handler=handler,
                                properties={"quote_id": adapter.id_arg("quote")},
                                required=("quote_id",))
        result = tool.handler(tool_context(), {"quote_id": 1})
        self.assertEqual(result, ToolResult.error("No quote matches that id.",
                                                  details={"kind": "quote"}))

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


def _page(items):
    """A one-page service page (the attributes ``page_envelope`` reads)."""
    return SimpleNamespace(items=tuple(items), count=len(items), page=1, num_pages=1,
                           page_size=10, has_next=False, has_previous=False, start_index=1,
                           end_index=len(items))


class ResultTests(SimpleTestCase):
    COMPANY = {"id": 3, "name": "Acme", "add_no": "1234"}

    def test_record_result_names_fields_for_the_tool(self):
        result = adapter.record_result(self.COMPANY, ref=adapter.record_ref("company", 3, "Acme"),
                                       summary="Created.", renames={"additional_number": "add_no"})
        self.assertEqual(result.content, {"id": 3, "name": "Acme", "additional_number": "1234"})

    def test_page_result_names_fields_and_uses_the_plural(self):
        result = adapter.page_result(_page([self.COMPANY, {**self.COMPANY, "id": 4}]),
                                     lambda row: row, kind="company", noun="company",
                                     plural="companies", renames={"additional_number": "add_no"})
        self.assertEqual(result.content["results"][0]["additional_number"], "1234")
        self.assertNotIn("add_no", result.content["results"][0])
        self.assertEqual(result.summary, "2 companies (page 1 of 1).")
        self.assertEqual([ref.url for ref in result.refs], ["/companies/3/", "/companies/4/"])

    def test_page_result_plural_defaults_to_an_s(self):
        one = adapter.page_result(_page([{"id": 1, "name": "VAT"}]), lambda row: row,
                                  kind="tax", noun="tax profile")
        self.assertEqual(one.summary, "1 tax profile (page 1 of 1).")
        none = adapter.page_result(_page([]), lambda row: row, kind="company", noun="company",
                                   plural="companies")
        self.assertEqual(none.summary, "0 companies (page 1 of 1).")
