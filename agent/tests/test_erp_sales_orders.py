"""Sales order tools: conversion from a quote, status changes and the cascading revert."""

import json
from datetime import timedelta

from django.utils import timezone

from backend.payloads.quotes import quote_detail_payload
from backend.payloads.sales_orders import sales_order_detail_payload, sales_order_list_payload
from backend.services import customers, delivery_notes, invoices, quotes, sales_orders

from agent.tests.erp_support import DocumentTestCase, ref, tool_names
from agent.tools.base import ObjectRef

DUPLICATE = "Quote already converted to a sales order."


class SalesOrderReadTests(DocumentTestCase):
    def check_list(self, args, *service_args):
        result = self.call("sales_order_list", args)
        self.assert_page(result, sales_orders.list_sales_orders(*service_args),
                         sales_order_list_payload, "sales_order", "sales order",
                         lambda row: row["order_number"])
        return result

    def test_list_pages_with_one_ref_per_row(self):
        for _ in range(11):
            self.create_order()
        first = self.check_list({}, "", "", None, None, 1)
        self.assertEqual((first.content["count"], len(first.content["results"])), (11, 10))
        self.assertTrue(first.content["has_next"])
        self.check_list({"page": 2}, "", "", None, None, 2)
        self.check_list({"page": 99}, "", "", None, None, 99)
        self.assert_uses({"sales_order_list": ("sales_orders.list_sales_orders",)})

    def test_list_filters_by_customer_name_status_and_date(self):
        other = customers.create_customer({"name": "Zed Trading"})
        self.create_order()
        fulfilled = self.create_order(self.create_quote(customer=other.id))
        sales_orders.set_sales_order_status(fulfilled.id, "fulfilled")
        by_name = self.check_list({"customer_name": "zed"}, "zed", "", None, None, 1)
        self.assertEqual([row["id"] for row in by_name.content["results"]], [fulfilled.id])
        by_status = self.check_list({"status": "fulfilled"}, "", "fulfilled", None, None, 1)
        self.assertEqual(by_status.content["count"], 1)
        confirmed = self.check_list({"status": "confirmed"}, "", "confirmed", None, None, 1)
        self.assertEqual(confirmed.content["count"], 1)
        today = timezone.localdate()
        tomorrow = (today + timedelta(days=1)).isoformat()
        self.assertEqual(self.check_list({"date_from": today.isoformat()}, "", "",
                                         today.isoformat(), None, 1).content["count"], 2)
        self.assertEqual(self.check_list({"date_from": tomorrow}, "", "", tomorrow,
                                         None, 1).content["count"], 0)
        yesterday = (today - timedelta(days=1)).isoformat()
        self.assertEqual(self.check_list({"date_to": yesterday}, "", "", None,
                                         yesterday, 1).content["count"], 0)

    def test_get_returns_the_detail_with_tool_side_names(self):
        note = self.create_note()
        order = sales_orders.get_sales_order(note.sales_order_id)
        result = self.call("sales_order_get", {"sales_order_id": order.id})
        payload = sales_order_detail_payload(order)
        self.assert_record(result, payload, "sales_order", order.order_number,
                           summary=(order.order_number,))
        self.assertEqual(result.refs[0].url, f"/sales-orders/{order.id}/")
        self.assertEqual(result.content["items"][0]["product"]["manufacturer"], "Maker")
        self.assertNotIn("manfacturer", json.dumps(result.content))
        self.assertEqual(result.content["delivery_notes"][0]["id"], note.id)
        self.assertEqual((result.content["subtotal"], result.content["total"]),
                         ("25.00", "28.75"))
        self.assert_uses({"sales_order_get": ("sales_orders.get_sales_order",)})

    def test_get_unknown_order(self):
        self.assert_missing(self.call("sales_order_get", {"sales_order_id": 999999}),
                            "SalesOrder")


class SalesOrderCreateTests(DocumentTestCase):
    def test_converts_a_quote_and_locks_it(self):
        quote = self.create_quote()
        result = self.call("sales_order_create", {"quote_id": quote.id})
        order = sales_orders.get_sales_order(result.content["id"])
        self.assert_record(result, sales_order_detail_payload(order), "sales_order",
                           order.order_number, summary=("Created", order.order_number))
        self.assertEqual(order.quote_id, quote.id)
        self.assertEqual(result.content["quote"]["id"], quote.id)
        self.assertEqual(result.content["status"], "confirmed")
        self.assertEqual((result.content["subtotal"], result.content["total"]),
                         ("25.00", "28.75"))
        line, = order.items.all()
        self.assertEqual((line.product_id, line.quantity, str(line.unit_price)),
                         (self.product.id, 2, "12.50"))
        self.assertEqual(quotes.get_quote(quote.id).sales_order.id, order.id)
        locked = self.call("quote_update", {**self.quote_args(), "quote_id": quote.id})
        self.assert_error(locked, "Quote is locked because it has been converted. "
                                  "Revert the linked documents to edit it.")
        self.assert_uses({"sales_order_create":
                          ("sales_orders.create_sales_order_from_quote",)})

    def test_second_conversion_reports_the_existing_order(self):
        quote = self.create_quote()
        order = self.create_order(quote)
        result = self.call("sales_order_create", {"quote_id": quote.id})
        self.assert_error(result, DUPLICATE, fields={"sales_order": order.id})
        self.assertEqual(sales_orders.list_sales_orders().count, 1)

    def test_unknown_quote(self):
        self.assert_missing(self.call("sales_order_create", {"quote_id": 999999}), "Quote")
        self.assertEqual(sales_orders.list_sales_orders().count, 0)


class SalesOrderStatusTests(DocumentTestCase):
    def test_fulfils_and_confirms_again(self):
        order = self.create_order()
        done = self.call("sales_order_set_status", {"sales_order_id": order.id,
                                                    "status": "fulfilled"})
        self.assert_record(done, sales_order_detail_payload(
            sales_orders.get_sales_order(order.id)), "sales_order", order.order_number,
            summary=(order.order_number, "fulfilled"))
        self.assertEqual(sales_orders.get_sales_order(order.id).status, "fulfilled")
        back = self.call("sales_order_set_status", {"sales_order_id": order.id,
                                                    "status": "confirmed"})
        self.assert_success(back, order.order_number, "confirmed")
        self.assertEqual(back.content["status"], "confirmed")
        self.assertEqual(sales_orders.get_sales_order(order.id).status, "confirmed")
        self.assert_uses({"sales_order_set_status": ("sales_orders.set_sales_order_status",)})

    def test_setting_the_current_status_is_a_rule_violation(self):
        order = self.create_order()
        self.assert_error(self.call("sales_order_set_status", {
            "sales_order_id": order.id, "status": "confirmed"}),
            "Sales order is already confirmed.")
        sales_orders.set_sales_order_status(order.id, "fulfilled")
        self.assert_error(self.call("sales_order_set_status", {
            "sales_order_id": order.id, "status": "fulfilled"}),
            "Sales order is already fulfilled.")

    def test_unknown_order(self):
        result = self.call("sales_order_set_status", {"sales_order_id": 999999,
                                                      "status": "fulfilled"})
        self.assert_missing(result, "SalesOrder")


class SalesOrderRevertTests(DocumentTestCase):
    def test_revert_removes_the_order_and_unlocks_the_quote(self):
        quote = self.create_quote()
        order = self.create_order(quote)
        result = self.call("sales_order_revert", {"sales_order_id": order.id})
        reverted = quotes.get_quote(quote.id)
        self.assert_success(result, "Reverted", order.order_number)
        self.assertEqual(result.content, {
            "reverted": {"kind": "sales_order", "id": order.id, "label": order.order_number},
            "quote": tool_names(quote_detail_payload(reverted))})
        self.assertIsNone(result.content["quote"]["sales_order"])
        # No url for the order: it no longer exists. The quote ref links to the quote.
        self.assertEqual(result.refs, (ObjectRef("sales_order", order.id, order.order_number, ""),
                                       ref("quote", quote.id, f"Quote #{quote.id}")))
        self.assert_gone(sales_orders.get_sales_order, order.id)
        self.assertEqual(quotes.update_quote(quote.id, self.quote_data()).id, quote.id)
        self.assert_uses({"sales_order_revert": ("sales_orders.get_sales_order",
                                                 "sales_orders.revert_sales_order")})

    def test_revert_also_deletes_delivery_notes_and_invoices(self):
        order = self.create_order()
        note = self.create_note(order)
        invoice = self.create_invoice(order, note)
        result = self.call("sales_order_revert", {"sales_order_id": order.id})
        self.assertFalse(result.is_error, result.content)
        self.assert_gone(sales_orders.get_sales_order, order.id)
        self.assert_gone(delivery_notes.get_delivery_note, note.id)
        self.assert_gone(invoices.get_invoice, invoice.id)
        self.assertEqual(result.content["quote"]["delivery_notes"], [])
        self.assertEqual(result.content["quote"]["invoices"], [])

    def test_reverted_quote_can_be_converted_again(self):
        order = self.create_order()
        self.call("sales_order_revert", {"sales_order_id": order.id})
        again = self.call("sales_order_create", {"quote_id": order.quote_id})
        self.assertFalse(again.is_error, again.content)
        self.assertNotEqual(again.content["id"], order.id)

    def test_unknown_order(self):
        self.assert_missing(self.call("sales_order_revert", {"sales_order_id": 999999}),
                            "SalesOrder")
