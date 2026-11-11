"""Invoice tools: every source, payment in both directions and the revert."""

import json
from datetime import timedelta

from django.utils import timezone

from backend.payloads.invoices import invoice_detail_payload, invoice_list_payload
from backend.services import customers, delivery_notes, invoices, sales_orders

from agent.tests.erp_support import DocumentTestCase

DUPLICATE = "Source document already has an invoice."


class InvoiceReadTests(DocumentTestCase):
    def check_list(self, args, *service_args):
        result = self.call("invoice_list", args)
        self.assert_page(result, invoices.list_invoices(*service_args), invoice_list_payload,
                         "invoice", "invoice", lambda row: row["invoice_number"])
        return result

    def test_list_pages_with_one_ref_per_row(self):
        for _ in range(11):
            self.create_invoice()
        first = self.check_list({}, "", "", None, None, 1)
        self.assertEqual((first.content["count"], len(first.content["results"])), (11, 10))
        self.assertTrue(first.content["has_next"])
        self.check_list({"page": 2}, "", "", None, None, 2)
        self.check_list({"page": 99}, "", "", None, None, 99)
        self.assert_uses({"invoice_list": ("invoices.list_invoices",)})

    def test_list_filters_by_customer_status_and_date(self):
        other = customers.create_customer({"name": "Zed Trading"})
        self.create_invoice()
        paid = invoices.create_invoice_from_quote(self.create_quote(customer=other.id).id)
        invoices.mark_invoice_paid(paid.id)
        by_name = self.check_list({"customer_name": "zed"}, "zed", "", None, None, 1)
        self.assertEqual([row["id"] for row in by_name.content["results"]], [paid.id])
        by_paid = self.check_list({"status": "paid"}, "", "paid", None, None, 1)
        self.assertEqual([row["id"] for row in by_paid.content["results"]], [paid.id])
        unpaid = self.check_list({"status": "unpaid"}, "", "unpaid", None, None, 1)
        self.assertEqual(unpaid.content["count"], 1)
        today = timezone.localdate()
        tomorrow = (today + timedelta(days=1)).isoformat()
        yesterday = (today - timedelta(days=1)).isoformat()
        self.assertEqual(self.check_list({"date_from": today.isoformat()}, "", "",
                                         today.isoformat(), None, 1).content["count"], 2)
        self.assertEqual(self.check_list({"date_from": tomorrow}, "", "", tomorrow, None,
                                         1).content["count"], 0)
        self.assertEqual(self.check_list({"date_to": yesterday}, "", "", None, yesterday,
                                         1).content["count"], 0)

    def test_get_returns_detail_totals_and_payment_fields(self):
        invoice = self.create_invoice()
        result = self.call("invoice_get", {"invoice_id": invoice.id})
        payload = invoice_detail_payload(invoices.get_invoice(invoice.id))
        self.assert_record(result, payload, "invoice", invoice.invoice_number,
                           summary=(invoice.invoice_number,))
        self.assertEqual(result.refs[0].url, f"/invoices/{invoice.id}/")
        self.assertEqual((result.content["subtotal"], result.content["tax_amount"],
                          result.content["total"]), ("25.00", "3.75", "28.75"))
        self.assertEqual((result.content["status"], result.content["paid_at"],
                          result.content["payment_method"]), ("unpaid", None, ""))
        self.assertEqual(result.content["items"][0]["product"]["manufacturer"], "Maker")
        self.assertNotIn("manfacturer", json.dumps(result.content))
        self.assert_uses({"invoice_get": ("invoices.get_invoice",)})

    def test_get_unknown_invoice(self):
        self.assert_missing(self.call("invoice_get", {"invoice_id": 999999}), "Invoice")


class InvoiceCreateTests(DocumentTestCase):
    def create(self, source, source_id, **fields):
        return self.call("invoice_create", {"source": source, "source_id": source_id,
                                            **fields})

    def assert_created(self, result):
        invoice = invoices.get_invoice(result.content["id"])
        self.assert_record(result, invoice_detail_payload(invoice), "invoice",
                           invoice.invoice_number, summary=("Created", invoice.invoice_number))
        self.assertEqual((result.content["status"], result.content["total"]),
                         ("unpaid", "28.75"))
        self.assertEqual(invoice.items.get().quantity, 2)
        return invoice

    def test_from_a_sales_order(self):
        order = self.create_order()
        invoice = self.assert_created(self.create("sales_order", order.id))
        self.assertEqual(invoice.sales_order_id, order.id)
        self.assertIsNone(invoice.delivery_note_id)
        self.assertIsNone(self.call("invoice_get", {"invoice_id": invoice.id})
                          .content["delivery_note"])
        self.assert_uses({"invoice_create": ("invoices.create_invoice_from_sales_order",
                                             "invoices.create_invoice_from_delivery_note",
                                             "invoices.create_invoice_from_quote")})

    def test_from_a_sales_order_for_one_of_its_delivery_notes(self):
        order = self.create_order()
        note = self.create_note(order)
        result = self.create("sales_order", order.id, delivery_note_id=note.id)
        invoice = self.assert_created(result)
        self.assertEqual(invoice.delivery_note_id, note.id)
        self.assertEqual(result.content["delivery_note"],
                         {"id": note.id, "delivery_number": note.delivery_number})
        self.assertEqual(result.content["sales_order"],
                         {"id": order.id, "order_number": order.order_number})

    def test_a_delivery_note_of_another_order_is_refused(self):
        order, other_note = self.create_order(), self.create_note()
        result = self.create("sales_order", order.id, delivery_note_id=other_note.id)
        self.assert_error(result, "Delivery note does not belong to this sales order.")
        self.assertEqual(invoices.list_invoices().count, 0)

    def test_from_a_delivery_note_of_a_sales_order(self):
        order = self.create_order()
        note = self.create_note(order)
        result = self.create("delivery_note", note.id)
        invoice = self.assert_created(result)
        self.assertEqual((invoice.delivery_note_id, invoice.sales_order_id),
                         (note.id, order.id))
        self.assertIsNone(result.content["quote"])

    def test_from_a_delivery_note_made_directly_from_a_quote(self):
        quote = self.create_quote()
        note = delivery_notes.create_delivery_note_from_quote(quote.id)
        result = self.create("delivery_note", note.id)
        invoice = self.assert_created(result)
        self.assertEqual((invoice.delivery_note_id, invoice.quote_id), (note.id, quote.id))
        self.assertEqual(result.content["quote"], {"id": quote.id})
        self.assertIsNone(result.content["sales_order"])

    def test_from_a_quote(self):
        quote = self.create_quote()
        result = self.create("quote", quote.id)
        invoice = self.assert_created(result)
        self.assertEqual(invoice.quote_id, quote.id)
        self.assertIsNone(invoice.sales_order_id)
        self.assertEqual(result.content["quote"], {"id": quote.id})
        self.assertEqual(result.content["customer"]["name"], "Acme")

    def test_a_delivery_note_id_is_an_error_for_the_other_sources(self):
        # The schema cannot express this (see report); the handler must refuse it.
        quote = self.create_quote()
        note = delivery_notes.create_delivery_note_from_quote(quote.id)
        for source, source_id in (("quote", quote.id), ("delivery_note", note.id)):
            result = self.create(source, source_id, delivery_note_id=note.id)
            self.assertTrue(result.is_error)
            self.assertIn("delivery_note_id", result.content["error"])
            self.assertEqual(result.refs, ())
        self.assertEqual(invoices.list_invoices().count, 0)

    def test_a_source_is_invoiced_once_and_the_error_names_the_invoice(self):
        order = self.create_order()
        first = self.assert_created(self.create("sales_order", order.id))
        again = self.create("sales_order", order.id)
        self.assert_error(again, DUPLICATE, fields={"invoice": first.id})
        self.assertEqual(invoices.list_invoices().count, 1)

    def test_a_quote_whose_order_was_invoiced_is_a_duplicate(self):
        order = self.create_order()
        first = self.create_invoice(order)
        result = self.create("quote", order.quote_id)
        self.assert_error(result, DUPLICATE, fields={"invoice": first.id})

    def test_a_delivery_note_whose_order_was_invoiced_is_a_duplicate(self):
        order = self.create_order()
        note = self.create_note(order)
        first = self.create_invoice(order)
        result = self.create("delivery_note", note.id)
        self.assert_error(result, DUPLICATE, fields={"invoice": first.id})

    def test_a_second_delivery_note_of_the_same_order_is_a_duplicate(self):
        order = self.create_order()
        first_note, second_note = self.create_note(order), self.create_note(order)
        first = self.assert_created(self.create("delivery_note", first_note.id))
        result = self.create("delivery_note", second_note.id)
        self.assert_error(result, DUPLICATE, fields={"invoice": first.id})

    def test_an_order_made_from_an_invoiced_quote_is_a_duplicate(self):
        quote = self.create_quote()
        first = self.assert_created(self.create("quote", quote.id))
        order = self.create_order(quote)
        result = self.create("sales_order", order.id)
        self.assert_error(result, DUPLICATE, fields={"invoice": first.id})

    def test_unknown_sources(self):
        for source, model in (("sales_order", "SalesOrder"), ("delivery_note", "DeliveryNote"),
                              ("quote", "Quote")):
            self.assert_missing(self.create(source, 999999), model)
        self.assertEqual(invoices.list_invoices().count, 0)


class InvoicePaymentTests(DocumentTestCase):
    def pay(self, invoice, paid=True, **fields):
        return self.call("invoice_set_payment", {"invoice_id": invoice.id, "paid": paid,
                                                 **fields})

    def test_marks_paid_with_method_and_reference(self):
        invoice = self.create_invoice()
        result = self.pay(invoice, payment_method="bank transfer", payment_reference="TR-9")
        saved = invoices.get_invoice(invoice.id)
        self.assert_record(result, invoice_detail_payload(saved), "invoice",
                           invoice.invoice_number, summary=(invoice.invoice_number, "paid"))
        self.assertEqual((saved.status, saved.payment_method, saved.payment_reference),
                         ("paid", "bank transfer", "TR-9"))
        self.assertIsNotNone(saved.paid_at)
        self.assertEqual(result.content["paid_at"], saved.paid_at.isoformat())
        self.assert_uses({"invoice_set_payment": ("invoices.mark_invoice_paid",
                                                  "invoices.mark_invoice_unpaid")})

    def test_marks_paid_without_payment_details(self):
        invoice = self.create_invoice()
        result = self.pay(invoice)
        self.assertFalse(result.is_error, result.content)
        self.assertEqual((result.content["status"], result.content["payment_method"],
                          result.content["payment_reference"]), ("paid", "", ""))

    def test_an_empty_string_clears_a_payment_field(self):
        invoice = self.create_invoice()
        result = self.pay(invoice, payment_method="cash", payment_reference="")
        self.assertEqual((result.content["payment_method"], result.content["payment_reference"]),
                         ("cash", ""))
        saved = invoices.get_invoice(invoice.id)
        self.assertEqual((saved.payment_method, saved.payment_reference), ("cash", ""))

    def test_marks_unpaid_and_clears_date_and_payment_details(self):
        invoice = self.create_invoice()
        invoices.mark_invoice_paid(invoice.id, "cash", "R-1")
        result = self.pay(invoice, paid=False)
        saved = invoices.get_invoice(invoice.id)
        self.assert_record(result, invoice_detail_payload(saved), "invoice",
                           invoice.invoice_number, summary=(invoice.invoice_number, "unpaid"))
        self.assertEqual((saved.status, saved.paid_at, saved.payment_method,
                          saved.payment_reference), ("unpaid", None, "", ""))
        self.assertEqual((result.content["paid_at"], result.content["payment_method"]),
                         (None, ""))

    def test_payment_fields_sent_with_paid_false_are_ignored(self):
        invoice = self.create_invoice()
        invoices.mark_invoice_paid(invoice.id, "cash", "R-1")
        result = self.pay(invoice, paid=False, payment_method="card", payment_reference="X")
        self.assertFalse(result.is_error, result.content)
        saved = invoices.get_invoice(invoice.id)
        self.assertEqual((saved.payment_method, saved.payment_reference), ("", ""))

    def test_paid_unpaid_paid_again_takes_the_new_details(self):
        invoice = self.create_invoice()
        self.pay(invoice, payment_method="cash")
        self.pay(invoice, paid=False)
        result = self.pay(invoice, payment_method="card", payment_reference="C-7")
        self.assertEqual((result.content["status"], result.content["payment_method"],
                          result.content["payment_reference"]), ("paid", "card", "C-7"))

    def test_paying_twice_is_a_rule_violation_that_keeps_the_details(self):
        invoice = self.create_invoice()
        invoices.mark_invoice_paid(invoice.id, "cash", "R-1")
        self.assert_error(self.pay(invoice, payment_method="card"), "Invoice is already paid.")
        self.assertEqual(invoices.get_invoice(invoice.id).payment_method, "cash")

    def test_unpaying_an_unpaid_invoice_is_a_rule_violation(self):
        invoice = self.create_invoice()
        self.assert_error(self.pay(invoice, paid=False), "Invoice is already unpaid.")

    def test_unknown_invoice(self):
        for paid in (True, False):
            result = self.call("invoice_set_payment", {"invoice_id": 999999, "paid": paid})
            self.assert_missing(result, "Invoice")


class InvoiceRevertTests(DocumentTestCase):
    def test_revert_deletes_the_invoice_and_frees_its_source(self):
        order = self.create_order()
        invoice = self.create_invoice(order)
        result = self.call("invoice_revert", {"invoice_id": invoice.id})
        self.assert_deleted(result, "invoice", invoice.id, invoice.invoice_number, verb=None)
        self.assert_gone(invoices.get_invoice, invoice.id)
        self.assertEqual(sales_orders.get_sales_order(order.id).id, order.id)
        self.assertEqual(invoices.create_invoice_from_sales_order(order.id).sales_order_id,
                         order.id)
        self.assert_uses({"invoice_revert": ("invoices.get_invoice",
                                             "invoices.revert_invoice")})

    def test_revert_a_paid_invoice(self):
        invoice = self.create_invoice()
        invoices.mark_invoice_paid(invoice.id, "cash")
        result = self.call("invoice_revert", {"invoice_id": invoice.id})
        self.assert_deleted(result, "invoice", invoice.id, invoice.invoice_number, verb=None)
        self.assertEqual(invoices.list_invoices().count, 0)

    def test_unknown_invoice(self):
        self.assert_missing(self.call("invoice_revert", {"invoice_id": 999999}), "Invoice")
