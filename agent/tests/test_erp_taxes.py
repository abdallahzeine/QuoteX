"""The taxes toolset: the reference ERP domain (SPEC 8.3).

One happy path and one error path per tool, against the test database. Records are
set up through the tools themselves where possible, and otherwise through
``backend.services`` (tests may use the public service surface; see test_boundaries).
"""

from decimal import Decimal

from django.test import TestCase
from jsonschema import ValidationError

from agent.tools.base import ObjectRef, Risk
from agent.tools.erp import taxes as tax_tools
from agent.tests.support import call_tool, find_tool, make_user
from backend.services import customers, products, quotes


def create_tax(name="VAT", rate="0.15", **fields):
    return call_tool("tax_create", {"name": name, "rate": rate, **fields}).content


class DeclarationTests(TestCase):
    def test_tools_risks_and_service_functions(self):
        declared = {tool.name: (tool.risk, tool.uses) for tool in tax_tools.TOOLS}
        self.assertEqual(declared, {
            "tax_list": (Risk.READ, ("taxes.list_taxes",)),
            "tax_create": (Risk.WRITE, ("taxes.create_tax",)),
            "tax_update": (Risk.WRITE, ("taxes.get_tax", "taxes.update_tax")),
            "tax_set_active": (Risk.WRITE, ("taxes.set_tax_active",)),
            "tax_delete": (Risk.DESTRUCTIVE, ("taxes.get_tax", "taxes.delete_tax")),
        })
        self.assertEqual({tool.source for tool in tax_tools.TOOLS}, {"erp"})


class TaxListTests(TestCase):
    def test_lists_a_page_with_refs(self):
        create_tax("VAT", "0.15")
        create_tax("Zero rated", "0", is_active=False)
        result = call_tool("tax_list", {"search": "vat", "page": 1})
        self.assertFalse(result.is_error)
        self.assertEqual(result.content["count"], 1)
        self.assertEqual(result.content["results"][0]["rate"], "0.1500")
        self.assertEqual(result.summary, "1 tax profile (page 1 of 1).")
        tax_id = result.content["results"][0]["id"]
        self.assertEqual(result.refs, (ObjectRef("tax", tax_id, "VAT", "/taxes/"),))

    def test_rejects_a_page_below_one(self):
        with self.assertRaises(ValidationError):
            call_tool("tax_list", {"page": 0})


class TaxCreateTests(TestCase):
    def test_creates_an_active_tax(self):
        result = call_tool("tax_create", {"name": "VAT", "rate": "0.15"})
        self.assertFalse(result.is_error)
        self.assertEqual(result.content["name"], "VAT")
        self.assertTrue(result.content["is_active"])
        self.assertEqual(result.content["percentage"], 15.0)
        self.assertEqual(result.summary, 'Created tax profile "VAT" (15%).')
        self.assertEqual(result.refs, (ObjectRef("tax", result.content["id"], "VAT", "/taxes/"),))

    def test_invalid_rate_returns_field_errors(self):
        result = call_tool("tax_create", {"name": "Too high", "rate": "1.5"})
        self.assertTrue(result.is_error)
        self.assertIn("rate", result.content["details"])
        self.assertEqual(result.refs, ())


class TaxUpdateTests(TestCase):
    def test_omitted_fields_keep_their_values(self):
        tax = create_tax("VAT", "0.15", description="Standard")
        result = call_tool("tax_update", {"tax_id": tax["id"], "rate": "0.2"})
        self.assertFalse(result.is_error)
        # The payload echoes the saved instance, so the rate is not padded to four places.
        self.assertEqual(Decimal(result.content["rate"]), Decimal("0.2"))
        self.assertEqual(result.content["name"], "VAT")
        self.assertEqual(result.content["description"], "Standard")
        self.assertEqual(result.summary, 'Updated tax profile "VAT" (20%).')

    def test_unknown_tax_is_an_error_result(self):
        result = call_tool("tax_update", {"tax_id": 999, "name": "Ghost"})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, {"error": "No tax profile matches that id.",
                                          "details": {"kind": "tax"}})

    def test_needs_a_field_to_change(self):
        with self.assertRaises(ValidationError):
            call_tool("tax_update", {"tax_id": 1})


class TaxSetActiveTests(TestCase):
    def test_sets_an_explicit_value(self):
        tax = create_tax()
        result = call_tool("tax_set_active", {"tax_id": tax["id"], "active": False})
        self.assertFalse(result.content["is_active"])
        self.assertEqual(result.summary, 'Deactivated tax profile "VAT".')
        again = call_tool("tax_set_active", {"tax_id": tax["id"], "active": False})
        self.assertFalse(again.content["is_active"])
        self.assertEqual(call_tool("tax_set_active", {"tax_id": tax["id"], "active": True})
                         .summary, 'Activated tax profile "VAT".')

    def test_unknown_tax_is_an_error_result(self):
        result = call_tool("tax_set_active", {"tax_id": 999, "active": True})
        self.assertTrue(result.is_error)


class TaxDeleteTests(TestCase):
    def test_deletes_and_reports_what_was_deleted(self):
        tax = create_tax()
        result = call_tool("tax_delete", {"tax_id": tax["id"]})
        self.assertFalse(result.is_error)
        self.assertEqual(result.content, {"deleted": True, "kind": "tax", "id": tax["id"],
                                          "label": "VAT"})
        self.assertEqual(result.summary, 'Deleted tax profile "VAT".')
        self.assertEqual(result.refs[0].url, "")  # the deleted record has no page
        self.assertEqual(call_tool("tax_list", {}).content["count"], 0)

    def test_a_tax_used_on_quotes_is_refused_with_the_rule(self):
        tax = create_tax()
        customer = customers.create_customer({"name": "Client"})
        product = products.create_product(
            {"name": "Widget", "cost_price": "1.00", "selling_price": "2.00"})
        quotes.create_quote({"customer": customer.id, "tax_profile": tax["id"], "items": [
            {"product": product.id, "unit_price": "2.00", "quantity": 1}]})
        result = call_tool("tax_delete", {"tax_id": tax["id"]})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content["error"],
                         'Cannot delete tax profile "VAT" because it is used on quotes.')
        self.assertEqual(call_tool("tax_list", {}).content["count"], 1)

    def test_unknown_tax_is_an_error_result(self):
        self.assertTrue(call_tool("tax_delete", {"tax_id": 999}).is_error)


class AdapterTests(TestCase):
    def test_find_tool_lists_the_erp_catalogue(self):
        self.assertEqual(find_tool("tax_list").name, "tax_list")
        with self.assertRaises(LookupError):
            find_tool("nope")

    def test_user_is_passed_through_the_context(self):
        result = call_tool("tax_list", {}, user=make_user())
        self.assertFalse(result.is_error)
