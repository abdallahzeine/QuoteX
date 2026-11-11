"""Delivery note tools: both sources, both status directions and the revert cascade."""

import json
from datetime import timedelta

from django.utils import timezone

from backend.payloads.delivery_notes import (delivery_note_detail_payload,
                                             delivery_note_list_payload)
from backend.services import customers, delivery_notes, invoices, sales_orders

from agent.tests.erp_support import DocumentTestCase


class DeliveryNoteReadTests(DocumentTestCase):
    def check_list(self, args, *service_args):
        result = self.call("delivery_note_list", args)
        self.assert_page(result, delivery_notes.list_delivery_notes(*service_args),
                         delivery_note_list_payload, "delivery_note", "delivery note",
                         lambda row: row["delivery_number"])
        return result

    def test_list_pages_with_one_ref_per_row(self):
        for _ in range(11):
            self.create_note()
        first = self.check_list({}, "", "", None, None, 1)
        self.assertEqual((first.content["count"], len(first.content["results"])), (11, 10))
        self.assertTrue(first.content["has_next"])
        self.check_list({"page": 2}, "", "", None, None, 2)
        self.check_list({"page": 99}, "", "", None, None, 99)
        self.assert_uses({"delivery_note_list": ("delivery_notes.list_delivery_notes",)})

    def test_list_filters_by_customer_status_and_date_for_both_sources(self):
        other = customers.create_customer({"name": "Zed Trading"})
        from_order = self.create_note()
        from_quote = delivery_notes.create_delivery_note_from_quote(
            self.create_quote(customer=other.id).id)
        delivery_notes.mark_delivered(from_quote.id, "Sam")
        by_order_customer = self.check_list({"customer_name": "acme"}, "acme", "", None, None, 1)
        self.assertEqual([row["id"] for row in by_order_customer.content["results"]],
                         [from_order.id])
        by_quote_customer = self.check_list({"customer_name": "zed"}, "zed", "", None, None, 1)
        self.assertEqual([row["id"] for row in by_quote_customer.content["results"]],
                         [from_quote.id])
        delivered = self.check_list({"status": "delivered"}, "", "delivered", None, None, 1)
        self.assertEqual([row["id"] for row in delivered.content["results"]], [from_quote.id])
        pending = self.check_list({"status": "pending"}, "", "pending", None, None, 1)
        self.assertEqual([row["id"] for row in pending.content["results"]], [from_order.id])
        today = timezone.localdate()
        tomorrow = (today + timedelta(days=1)).isoformat()
        yesterday = (today - timedelta(days=1)).isoformat()
        self.assertEqual(self.check_list({"date_from": today.isoformat()}, "", "",
                                         today.isoformat(), None, 1).content["count"], 2)
        self.assertEqual(self.check_list({"date_from": tomorrow}, "", "", tomorrow, None,
                                         1).content["count"], 0)
        self.assertEqual(self.check_list({"date_to": yesterday}, "", "", None, yesterday,
                                         1).content["count"], 0)

    def test_get_returns_the_detail_with_tool_side_names(self):
        note = self.create_note()
        invoice = invoices.create_invoice_from_delivery_note(note.id)
        result = self.call("delivery_note_get", {"delivery_note_id": note.id})
        payload = delivery_note_detail_payload(delivery_notes.get_delivery_note(note.id))
        self.assert_record(result, payload, "delivery_note", note.delivery_number,
                           summary=(note.delivery_number,))
        self.assertEqual(result.refs[0].url, f"/delivery-notes/{note.id}/")
        self.assertEqual(result.content["items"][0]["product"]["manufacturer"], "Maker")
        self.assertNotIn("manfacturer", json.dumps(result.content))
        self.assertEqual(result.content["invoices"][0]["id"], invoice.id)
        self.assertEqual(result.content["status"], "pending")
        self.assert_uses({"delivery_note_get": ("delivery_notes.get_delivery_note",)})

    def test_get_unknown_note(self):
        self.assert_missing(self.call("delivery_note_get", {"delivery_note_id": 999999}),
                            "DeliveryNote")


class DeliveryNoteCreateTests(DocumentTestCase):
    def test_creates_from_a_sales_order(self):
        order = self.create_order()
        result = self.call("delivery_note_create", {"source": "sales_order",
                                                    "source_id": order.id})
        note = delivery_notes.get_delivery_note(result.content["id"])
        self.assert_record(result, delivery_note_detail_payload(note), "delivery_note",
                           note.delivery_number, summary=("Created", note.delivery_number))
        self.assertEqual(note.sales_order_id, order.id)
        self.assertIsNone(note.quote_id)
        self.assertEqual(result.content["sales_order"],
                         {"id": order.id, "order_number": order.order_number})
        self.assertIsNone(result.content["quote"])
        self.assertEqual(result.content["status"], "pending")
        line, = note.items.all()
        self.assertEqual((line.product_id, line.quantity), (self.product.id, 2))
        self.assertEqual(sales_orders.get_sales_order(order.id).delivery_notes.get().id,
                         note.id)
        self.assert_uses({"delivery_note_create": (
            "delivery_notes.create_delivery_note_from_sales_order",
            "delivery_notes.create_delivery_note_from_quote")})

    def test_creates_directly_from_a_quote(self):
        quote = self.create_quote()
        result = self.call("delivery_note_create", {"source": "quote", "source_id": quote.id})
        note = delivery_notes.get_delivery_note(result.content["id"])
        self.assert_record(result, delivery_note_detail_payload(note), "delivery_note",
                           note.delivery_number, summary=("Created", note.delivery_number))
        self.assertEqual(note.quote_id, quote.id)
        self.assertIsNone(note.sales_order_id)
        self.assertEqual(result.content["quote"], {"id": quote.id})
        self.assertIsNone(result.content["sales_order"])
        self.assertEqual(result.content["customer"]["name"], "Acme")
        self.assertEqual(note.items.get().quantity, 2)

    def test_unknown_sales_order(self):
        result = self.call("delivery_note_create", {"source": "sales_order",
                                                    "source_id": 999999})
        self.assert_missing(result, "SalesOrder")
        self.assertEqual(delivery_notes.list_delivery_notes().count, 0)

    def test_unknown_quote(self):
        result = self.call("delivery_note_create", {"source": "quote", "source_id": 999999})
        self.assert_missing(result, "Quote")
        self.assertEqual(delivery_notes.list_delivery_notes().count, 0)


class DeliveryNoteStatusTests(DocumentTestCase):
    def set_status(self, note, status, **fields):
        return self.call("delivery_note_set_status", {"delivery_note_id": note.id,
                                                      "status": status, **fields})

    def test_marks_delivered_with_a_trimmed_receiver(self):
        note = self.create_note()
        result = self.set_status(note, "delivered", received_by="  Sam  ")
        saved = delivery_notes.get_delivery_note(note.id)
        self.assert_record(result, delivery_note_detail_payload(saved), "delivery_note",
                           note.delivery_number, summary=(note.delivery_number, "delivered"))
        self.assertEqual((saved.status, saved.received_by), ("delivered", "Sam"))
        self.assertEqual(result.content["received_by"], "Sam")
        self.assertEqual(result.content["delivery_date"], saved.delivery_date.isoformat())
        self.assert_uses({"delivery_note_set_status": ("delivery_notes.mark_delivered",
                                                        "delivery_notes.mark_undelivered")})

    def test_delivered_without_a_receiver_stores_an_empty_one(self):
        note = self.create_note()
        result = self.set_status(note, "delivered")
        self.assertFalse(result.is_error, result.content)
        self.assertEqual(result.content["received_by"], "")
        self.assertEqual(delivery_notes.get_delivery_note(note.id).status, "delivered")

    def test_back_to_pending_clears_date_and_receiver(self):
        note = self.create_note()
        delivery_notes.mark_delivered(note.id, "Sam")
        result = self.set_status(note, "pending")
        saved = delivery_notes.get_delivery_note(note.id)
        self.assert_record(result, delivery_note_detail_payload(saved), "delivery_note",
                           note.delivery_number, summary=(note.delivery_number, "pending"))
        self.assertEqual((saved.status, saved.received_by, saved.delivery_date),
                         ("pending", "", None))
        self.assertIsNone(result.content["delivery_date"])

    def test_received_by_is_ignored_when_going_back_to_pending(self):
        note = self.create_note()
        delivery_notes.mark_delivered(note.id, "Sam")
        result = self.set_status(note, "pending", received_by="Someone else")
        self.assertFalse(result.is_error, result.content)
        self.assertEqual(result.content["received_by"], "")
        self.assertEqual(delivery_notes.get_delivery_note(note.id).received_by, "")

    def test_delivering_twice_is_a_rule_violation_that_keeps_the_first_receiver(self):
        note = self.create_note()
        delivery_notes.mark_delivered(note.id, "Sam")
        result = self.set_status(note, "delivered", received_by="Other")
        self.assert_error(result, "Delivery note already delivered.")
        self.assertEqual(delivery_notes.get_delivery_note(note.id).received_by, "Sam")

    def test_pending_note_cannot_be_set_pending(self):
        note = self.create_note()
        self.assert_error(self.set_status(note, "pending"),
                          "Delivery note is already pending.")

    def test_unknown_note(self):
        result = self.call("delivery_note_set_status", {"delivery_note_id": 999999,
                                                        "status": "delivered"})
        self.assert_missing(result, "DeliveryNote")


class DeliveryNoteRevertTests(DocumentTestCase):
    def test_revert_deletes_the_note_and_its_invoices_but_keeps_the_order(self):
        order = self.create_order()
        note = self.create_note(order)
        invoice = invoices.create_invoice_from_delivery_note(note.id)
        result = self.call("delivery_note_revert", {"delivery_note_id": note.id})
        self.assert_deleted(result, "delivery_note", note.id, note.delivery_number, verb=None)
        self.assert_gone(delivery_notes.get_delivery_note, note.id)
        self.assert_gone(invoices.get_invoice, invoice.id)
        kept = sales_orders.get_sales_order(order.id)
        self.assertEqual(list(kept.delivery_notes.all()), [])
        self.assert_uses({"delivery_note_revert": ("delivery_notes.get_delivery_note",
                                                   "delivery_notes.revert_delivery_note")})

    def test_revert_deletes_a_paid_invoice_linked_to_the_note(self):
        note = self.create_note()
        invoice = invoices.create_invoice_from_delivery_note(note.id)
        invoices.mark_invoice_paid(invoice.id)
        self.call("delivery_note_revert", {"delivery_note_id": note.id})
        self.assert_gone(invoices.get_invoice, invoice.id)

    def test_revert_keeps_the_order_invoice_that_names_no_delivery_note(self):
        order = self.create_order()
        note = self.create_note(order)
        invoice = invoices.create_invoice_from_sales_order(order.id)
        self.call("delivery_note_revert", {"delivery_note_id": note.id})
        self.assertEqual(invoices.get_invoice(invoice.id).id, invoice.id)

    def test_revert_a_delivered_note_created_from_a_quote(self):
        quote = self.create_quote()
        note = delivery_notes.create_delivery_note_from_quote(quote.id)
        delivery_notes.mark_delivered(note.id, "Sam")
        result = self.call("delivery_note_revert", {"delivery_note_id": note.id})
        self.assert_deleted(result, "delivery_note", note.id, note.delivery_number, verb=None)
        self.assertEqual(delivery_notes.list_delivery_notes().count, 0)

    def test_unknown_note(self):
        self.assert_missing(self.call("delivery_note_revert", {"delivery_note_id": 999999}),
                            "DeliveryNote")
