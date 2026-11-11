"""Quote tools: id name mapping in both directions, replacement updates and locking."""

import json
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from jsonschema import ValidationError

from backend.payloads.quotes import quote_detail_payload, quote_list_payload
from backend.services import companies, customers, delivery_notes, invoices, products, quotes

from agent.tests.erp_support import DocumentTestCase, PRICES

LOCKED = "Quote is locked because it has been converted. Revert the linked documents to edit it."


def label(quote_id):
    return f"Quote #{quote_id}"


class QuoteReadTests(DocumentTestCase):
    def list_page(self, args, *service_args):
        result = self.call("quote_list", args)
        page = quotes.list_quotes(*service_args)
        self.assert_page(result, page, quote_list_payload, "quote", "quote",
                         lambda row: label(row["id"]))
        return result

    def test_list_pages_newest_first_with_one_ref_per_row(self):
        for _ in range(11):
            self.create_quote()
        first = self.call("quote_list", {})
        self.assertEqual(first.content["count"], 11)
        self.assertEqual(len(first.content["results"]), 10)
        self.assertTrue(first.content["has_next"])
        self.list_page({}, "", None, None, 1)
        self.list_page({"page": 2}, "", None, None, 2)
        self.list_page({"page": 99}, "", None, None, 99)
        self.assert_uses({"quote_list": ("quotes.list_quotes",)})

    def test_list_filters_by_customer_name_and_never_exposes_wire_names(self):
        other = customers.create_customer({"name": "Zed Trading"})
        self.create_quote()
        wanted = self.create_quote(customer=other.id)
        result = self.list_page({"customer_name": "zed"}, "zed", None, None, 1)
        self.assertEqual([row["id"] for row in result.content["results"]], [wanted.id])
        self.assertEqual(result.content["results"][0]["customer"]["name"], "Zed Trading")
        self.list_page({"customer_name": "nobody"}, "nobody", None, None, 1)

    def test_list_filters_by_quote_date_range(self):
        self.create_quote()
        today = timezone.localdate()
        tomorrow, yesterday = today + timedelta(days=1), today - timedelta(days=1)
        inside = self.list_page({"date_from": today.isoformat(), "date_to": today.isoformat()},
                                "", today.isoformat(), today.isoformat(), 1)
        self.assertEqual(inside.content["count"], 1)
        late = self.list_page({"date_from": tomorrow.isoformat()}, "", tomorrow.isoformat(),
                              None, 1)
        self.assertEqual(late.content["count"], 0)
        early = self.list_page({"date_to": yesterday.isoformat()}, "", None,
                               yesterday.isoformat(), 1)
        self.assertEqual(early.content["count"], 0)

    def test_get_returns_detail_with_tool_side_names(self):
        quote = self.create_quote()
        result = self.call("quote_get", {"quote_id": quote.id})
        payload = quote_detail_payload(quotes.get_quote(quote.id))
        self.assert_record(result, payload, "quote", label(quote.id), summary=(label(quote.id),))
        item = result.content["items"][0]
        self.assertEqual(item["product"]["manufacturer"], "Maker")
        self.assertNotIn("manfacturer", json.dumps(result.content))
        # Output keeps the payload shape; only input arguments use the *_id names.
        self.assertEqual(result.content["customer"]["name"], "Acme")
        self.assertEqual(result.content["tax_profile"]["name"], "VAT")
        self.assertEqual(result.content["company"]["name"], "Issuer")
        self.assertEqual((result.content["subtotal"], result.content["total"]),
                         ("25.00", "28.75"))
        self.assert_uses({"quote_get": ("quotes.get_quote",)})

    def test_get_lists_the_documents_created_from_the_quote(self):
        order = self.create_order()
        result = self.call("quote_get", {"quote_id": order.quote_id})
        self.assertEqual(result.content["sales_order"],
                         {"id": order.id, "order_number": order.order_number})

    def test_get_unknown_quote(self):
        self.assert_missing(self.call("quote_get", {"quote_id": 999999}), "Quote")


class QuoteCreateTests(DocumentTestCase):
    def test_creates_a_quote_and_summarises_customer_and_total(self):
        result = self.call("quote_create", self.quote_args())
        quote_id = result.content["id"]
        saved = quotes.get_quote(quote_id)
        self.assert_record(result, quote_detail_payload(saved), "quote", label(quote_id),
                           summary=("Created", "Acme", "28.75"))
        self.assertEqual((saved.customer_profile_id, saved.company_profile_id,
                          saved.tax_profile_id), (self.customer.id, self.company.id,
                                                  self.tax.id))
        self.assertEqual(str(saved.tax_rate), "0.1500")
        line, = saved.items.all()
        self.assertEqual((line.product_id, line.quantity, str(line.unit_price),
                          str(line.cost_price), str(line.total_price)),
                         (self.product.id, 2, "12.50", "8.50", "25.00"))
        self.assertEqual(result.content["status"], "active")
        self.assert_uses({"quote_create": ("quotes.create_quote",)})

    def test_company_tax_and_item_cost_are_optional_or_overridable(self):
        args = {"customer_id": self.customer.id, "items": [
            {"product_id": self.product.id, "quantity": 1, "unit_price": "20.00",
             "cost_price": "5.00"}]}
        result = self.call("quote_create", args)
        saved = quotes.get_quote(result.content["id"])
        self.assert_record(result, quote_detail_payload(saved), "quote", label(saved.id),
                           summary=("Created", "20.00"))
        self.assertIsNone(saved.company_profile_id)
        self.assertIsNone(saved.tax_profile_id)
        self.assertEqual(str(saved.items.get().cost_price), "5.00")
        self.assertEqual(result.content["total"], "20.00")

    def test_unknown_customer_error_is_keyed_by_tool_name(self):
        result = self.call("quote_create", self.quote_args(customer_id=999999))
        self.assert_error(result, fields={"customer_id": ["Selected customer not found."]})
        self.assertEqual(quotes.list_quotes().count, 0)

    def test_inactive_company_and_unknown_tax_are_keyed_by_tool_name(self):
        companies.update_company(self.company.id, {"name": "Issuer", "is_active": False})
        result = self.call("quote_create", self.quote_args())
        self.assert_error(result, fields={
            "company_id": ["Selected company not found or inactive."]})
        args = {"customer_id": self.customer.id, "tax_id": 999999, "items": [
            {"product_id": self.product.id, "quantity": 1, "unit_price": "1.00"}]}
        result = self.call("quote_create", args)
        self.assert_error(result, fields={
            "tax_id": ["Selected tax profile not found or inactive."]})
        self.assertEqual(quotes.list_quotes().count, 0)

    def test_unknown_product_is_an_item_error_and_saves_nothing(self):
        args = self.quote_args(items=[{"product_id": 999999, "quantity": 1,
                                       "unit_price": "1.00"}])
        result = self.call("quote_create", args)
        self.assert_error(result, fields={"items": ["Item 1: product or prices are invalid."]})
        self.assertEqual(quotes.list_quotes().count, 0)

    def test_negative_price_is_an_item_error(self):
        args = self.quote_args(items=[{"product_id": self.product.id, "quantity": 1,
                                       "unit_price": "-1"}])
        result = self.call("quote_create", args)
        self.assert_error(result, fields={"items": ["Item 1: Unit price cannot be negative."]})


class QuoteUpdateTests(DocumentTestCase):
    def test_replaces_customer_and_all_items_and_keeps_company_and_tax(self):
        quote = self.create_quote()
        other = customers.create_customer({"name": "Zed"})
        spare = products.create_product({"name": "Spare", **PRICES})
        self.tax.rate = Decimal("0.20")
        self.tax.save()
        args = {"quote_id": quote.id, "customer_id": other.id, "company_id": self.company.id,
                "tax_id": self.tax.id, "items": [
                    {"product_id": spare.id, "quantity": 3, "unit_price": "10.00",
                     "cost_price": "7.00"},
                    {"product_id": self.product.id, "quantity": 1, "unit_price": "12.50",
                     "cost_price": "8.50"}]}
        result = self.call("quote_update", args)
        saved = quotes.get_quote(quote.id)
        self.assert_record(result, quote_detail_payload(saved), "quote", label(quote.id),
                           summary=("Updated", label(quote.id)))
        self.assertEqual(saved.customer_profile_id, other.id)
        self.assertEqual(saved.company_profile_id, self.company.id)
        self.assertEqual(saved.tax_profile_id, self.tax.id)
        self.assertEqual(saved.tax_rate, Decimal("0.20"))  # re-copied from the profile
        self.assertEqual(sorted((i.product_id, i.quantity, i.cost_price)
                                for i in saved.items.all()),
                         sorted([(spare.id, 3, Decimal("7.00")),
                                 (self.product.id, 1, Decimal("8.50"))]))
        self.assertEqual(result.content["total"], "51.00")  # 42.50 plus 20% tax
        self.assert_uses({"quote_update": ("quotes.update_quote",)})

    def test_null_company_and_tax_clear_them(self):
        quote = self.create_quote()
        args = {**self.quote_args(), "quote_id": quote.id, "company_id": None, "tax_id": None}
        self.assertFalse(self.call("quote_update", args).is_error)
        saved = quotes.get_quote(quote.id)
        self.assertIsNone(saved.company_profile_id)
        self.assertIsNone(saved.tax_profile_id)
        self.assertEqual(saved.tax_rate, Decimal("0.00"))

    def test_company_tax_and_item_costs_must_be_stated(self):
        # Leaving them out would silently clear the company and tax, or reset costs.
        quote = self.create_quote()
        full = {**self.quote_args(), "quote_id": quote.id}
        for missing in ("company_id", "tax_id"):
            with self.subTest(missing=missing):
                args = {key: value for key, value in full.items() if key != missing}
                with self.assertRaises(ValidationError):
                    self.call("quote_update", args)
        item = {"product_id": self.product.id, "quantity": 2, "unit_price": "12.50"}
        with self.assertRaises(ValidationError):
            self.call("quote_update", {**full, "items": [item]})
        saved = quotes.get_quote(quote.id)
        self.assertEqual((saved.company_profile_id, saved.tax_profile_id),
                         (self.company.id, self.tax.id))

    def test_create_still_allows_leaving_out_company_tax_and_cost(self):
        args = {"customer_id": self.customer.id, "items": [
            {"product_id": self.product.id, "quantity": 1, "unit_price": "12.50"}]}
        result = self.call("quote_create", args)
        self.assertFalse(result.is_error, result.content)

    def test_converted_quote_is_locked_and_unchanged(self):
        quote = self.create_quote()
        self.create_order(quote)
        args = {**self.quote_args(), "quote_id": quote.id}
        args["items"] = [{"product_id": self.product.id, "quantity": 9, "unit_price": "1.00",
                          "cost_price": "0.50"}]
        self.assert_error(self.call("quote_update", args), LOCKED)
        self.assertEqual(quotes.get_quote(quote.id).items.get().quantity, 2)

    def test_quote_with_only_a_delivery_note_is_locked(self):
        quote = self.create_quote()
        delivery_notes.create_delivery_note_from_quote(quote.id)
        self.assert_error(self.call("quote_update", {**self.quote_args(), "quote_id": quote.id}),
                          LOCKED)

    def test_validation_error_keeps_the_original_quote(self):
        quote = self.create_quote()
        args = {**self.quote_args(), "quote_id": quote.id, "customer_id": 999999}
        result = self.call("quote_update", args)
        self.assert_error(result, fields={"customer_id": ["Selected customer not found."]})
        self.assertEqual(quotes.get_quote(quote.id).customer_profile_id, self.customer.id)
        self.assertEqual(quotes.get_quote(quote.id).items.get().quantity, 2)

    def test_unknown_quote(self):
        args = {**self.quote_args(), "quote_id": 999999}
        self.assert_missing(self.call("quote_update", args), "Quote")


class QuoteStatusTests(DocumentTestCase):
    def test_accepts_and_reopens_a_quote(self):
        quote = self.create_quote()
        accepted = self.call("quote_set_status", {"quote_id": quote.id, "status": "accepted"})
        self.assert_record(accepted, quote_detail_payload(quotes.get_quote(quote.id)), "quote",
                           label(quote.id), summary=(label(quote.id), "accepted"))
        self.assertEqual(quotes.get_quote(quote.id).status, "accepted")
        reopened = self.call("quote_set_status", {"quote_id": quote.id, "status": "active"})
        self.assert_success(reopened, label(quote.id), "active")
        self.assertEqual(reopened.content["status"], "active")
        self.assertEqual(quotes.get_quote(quote.id).status, "active")
        self.assert_uses({"quote_set_status": ("quotes.set_quote_status",)})

    def test_setting_the_current_status_again_is_not_an_error(self):
        quote = self.create_quote()
        result = self.call("quote_set_status", {"quote_id": quote.id, "status": "active"})
        self.assertFalse(result.is_error)

    def test_unknown_quote(self):
        result = self.call("quote_set_status", {"quote_id": 999999, "status": "accepted"})
        self.assert_missing(result, "Quote")


class QuoteDeleteTests(DocumentTestCase):
    def test_deletes_an_unconverted_quote(self):
        quote = self.create_quote()
        result = self.call("quote_delete", {"quote_id": quote.id})
        self.assert_deleted(result, "quote", quote.id, label(quote.id))
        self.assert_gone(quotes.get_quote, quote.id)
        self.assertEqual(result.refs[0].url, "")  # no page for a deleted quote
        self.assert_uses({"quote_delete": ("quotes.delete_quote",)})

    def test_refuses_a_quote_converted_to_a_sales_order(self):
        quote = self.create_quote()
        self.create_order(quote)
        result = self.call("quote_delete", {"quote_id": quote.id})
        self.assert_error(result, "Cannot delete a quote that has been converted to a sales order.")
        self.assertEqual(quotes.get_quote(quote.id).id, quote.id)

    def test_refuses_a_quote_with_a_direct_delivery_note_or_invoice(self):
        message = "Cannot delete a quote that has been converted to a delivery note or invoice."
        with_note = self.create_quote()
        delivery_notes.create_delivery_note_from_quote(with_note.id)
        with_invoice = self.create_quote()
        invoices.create_invoice_from_quote(with_invoice.id)
        for quote in (with_note, with_invoice):
            self.assert_error(self.call("quote_delete", {"quote_id": quote.id}), message)
            self.assertEqual(quotes.get_quote(quote.id).id, quote.id)

    def test_unknown_quote(self):
        self.assert_missing(self.call("quote_delete", {"quote_id": 999999}), "Quote")
