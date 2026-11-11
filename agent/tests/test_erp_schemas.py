"""ERP tool schemas agree with what the services accept and return (SPEC 8.3)."""

from django.test import SimpleTestCase
from jsonschema import ValidationError

from agent.tests.support import find_tool
from agent.tools.base import validate_arguments


class ProductSchemaTests(SimpleTestCase):
    REQUIRED = {"name", "cost_price", "selling_price"}

    def test_create_requires_both_prices_like_the_product_form(self):
        self.assertEqual(set(find_tool("product_create").input_schema["required"]), self.REQUIRED)
        items = find_tool("product_bulk_create").input_schema["properties"]["products"]["items"]
        self.assertEqual(set(items["required"]), self.REQUIRED)
        self.assertEqual(find_tool("product_update").input_schema["required"], ["product_id"])

    def test_descriptions_promise_only_what_the_service_does(self):
        # list_products matches name, manufacturer and model number, not the type.
        self.assertNotIn("type", find_tool("product_search").description.lower())
        # delete_products returns counts (deleted, blocked, not_found), not a list.
        description = find_tool("product_delete").description.lower()
        self.assertNotIn("lists", description)
        self.assertIn("not_found", description)


class CompanySchemaTests(SimpleTestCase):
    def test_name_length_matches_the_company_model(self):
        for name in ("company_create", "company_update"):
            with self.subTest(tool=name):
                schema = find_tool(name).input_schema["properties"]["name"]
                self.assertEqual(schema["maxLength"], 200)


class CustomerActionSchemaTests(SimpleTestCase):
    def test_due_date_can_be_cleared_with_null(self):
        tool = find_tool("customer_action_update")
        validate_arguments(tool.input_schema,
                           {"customer_id": 1, "action_id": 2, "due_date": None})
        validate_arguments(tool.input_schema,
                           {"customer_id": 1, "action_id": 2, "due_date": "2026-12-31"})
        with self.assertRaises(ValidationError):
            validate_arguments(tool.input_schema,
                               {"customer_id": 1, "action_id": 2, "due_date": "31/12/2026"})


class DocumentDescriptionTests(SimpleTestCase):
    """What the descriptions promise matches what the services return."""

    def text(self, name):
        return " ".join(find_tool(name).description.lower().split())

    def test_quote_get_lists_only_what_is_made_directly_from_the_quote(self):
        # quote_detail_payload: the sales order, and the delivery notes and invoices whose
        # quote is this quote. Documents made from the order show up on the order.
        description = self.text("quote_get")
        self.assertIn("sales order", description)
        self.assertIn("directly from the quote", description)
        self.assertIn("sales_order_get", description)

    def test_destructive_descriptions_state_their_consequences(self):
        self.assertIn("follow-up actions", self.text("customer_delete"))
        self.assertIn("paid invoices", self.text("sales_order_revert"))
        self.assertIn("paid", self.text("delivery_note_revert"))
        self.assertIn("even if paid", self.text("invoice_revert"))

    def test_delivery_note_revert_names_exactly_the_invoices_it_deletes(self):
        # revert_delivery_note deletes invoices whose delivery_note is the note: made from
        # the note, or from its order naming it. An order invoice naming no note stays.
        description = self.text("delivery_note_revert")
        self.assertIn("linked to it", description)
        self.assertIn("names no delivery note", description)

    def test_invoice_create_says_the_whole_chain_shares_one_invoice(self):
        # _existing_source_invoice: a quote, its sales order and every delivery note of
        # either share a single invoice.
        description = self.text("invoice_create")
        for part in ("quote", "sales order", "delivery notes", "one invoice"):
            self.assertIn(part, description)
        self.assertNotIn("each source is invoiced once", description)

    def test_invoice_set_payment_describes_each_direction(self):
        # paid=true keeps an omitted field and clears an empty one; paid=false clears the
        # date, method and reference and ignores any field sent.
        description = self.text("invoice_set_payment")
        self.assertIn("paid=true", description)
        self.assertIn("paid=false", description)
        self.assertIn("ignored", description)
        self.assertIn("paid date", description)

    def test_product_bulk_create_says_error_indexes_start_at_zero(self):
        # The rows are indexed from 0 (test_bulk_create_invalid_row_is_atomic...), unlike
        # quote item errors, which say "Item 1" for the first line.
        self.assertIn("0-based", self.text("product_bulk_create"))

