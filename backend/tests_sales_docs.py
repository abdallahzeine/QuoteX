import re
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import (
    Coustomer,
    DeliveryNote,
    DocumentCounter,
    Invoice,
    Product,
    Quote,
    QuoteItem,
    SalesOrder,
    Tax,
)


class SalesOrderDocBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="dave", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.customer = Coustomer.objects.create(name="Acme", phone="555-1")
        self.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"), is_active=True)
        self.product = Product.objects.create(
            name="Widget",
            description="A widget",
            product_type="Hardware",
            manfacturer="ACME",
            model_number="W-1",
            cost_price=Decimal("10.00"),
            selling_price=Decimal("20.00"),
        )

    def _make_quote(self, unit_price="20.00", quantity=2):
        quote = Quote.objects.create(
            customer_profile=self.customer,
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        unit = Decimal(unit_price)
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=unit,
            cost_price=self.product.cost_price,
            quantity=quantity,
            total_price=unit * quantity,
        )
        return quote

    def _accept(self, quote):
        return self.client.post(reverse("api_quote_accept", args=[quote.id]))

    def _convert(self, quote):
        return self.client.post(
            reverse("api_quote_convert_to_sales_order", args=[quote.id])
        )

    def _make_order(self):
        quote = self._make_quote()
        self._accept(quote)
        response = self._convert(quote)
        assert response.status_code == 201, response.json()
        return quote, response.json()


class SalesOrderConversionTests(SalesOrderDocBase):
    def test_accept_then_convert_happy_path(self):
        quote = self._make_quote()

        accept = self._accept(quote)
        self.assertEqual(accept.status_code, 200)
        self.assertEqual(accept.json()["status"], "accepted")

        response = self._convert(quote)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["order_number"], r"^SO-\d{4}-\d{4}$")
        self.assertEqual(data["status"], "confirmed")
        self.assertEqual(data["quote"]["id"], quote.id)
        self.assertEqual(data["customer"]["id"], self.customer.id)
        self.assertEqual(data["customer"]["name"], "Acme")
        self.assertEqual(data["tax_profile"]["id"], self.tax.id)

        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["product"]["id"], self.product.id)
        self.assertEqual(item["product"]["manfacturer"], "ACME")
        self.assertEqual(item["unit_price"], "20.00")
        self.assertEqual(item["quantity"], 2)
        self.assertEqual(item["total_price"], "40.00")

        # Totals equal the quote's totals (tax profile rate applied)
        self.assertEqual(data["subtotal"], "40.00")
        self.assertEqual(data["tax_amount"], "6.00")
        self.assertEqual(data["total"], "46.00")

        order = SalesOrder.objects.get(id=data["id"])
        self.assertEqual(order.quote_id, quote.id)
        self.assertEqual(order.customer_profile_id, self.customer.id)
        self.assertEqual(order.tax_profile_id, self.tax.id)
        self.assertEqual(order.items.get().cost_price, Decimal("10.00"))

        # Quote detail now links back to the sales order
        detail = self.client.get(reverse("api_quote_detail", args=[quote.id]))
        self.assertEqual(detail.status_code, 200)
        payload = detail.json()
        self.assertEqual(payload["status"], "accepted")
        self.assertEqual(
            payload["sales_order"],
            {"id": data["id"], "order_number": data["order_number"]},
        )

    def test_accept_is_idempotent(self):
        quote = self._make_quote()
        first = self._accept(quote)
        second = self._accept(quote)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["status"], "accepted")

    def test_quote_detail_shows_null_sales_order_before_conversion(self):
        quote = self._make_quote()
        detail = self.client.get(reverse("api_quote_detail", args=[quote.id]))
        self.assertEqual(detail.json()["status"], "active")
        self.assertIsNone(detail.json()["sales_order"])

    def test_convert_without_accept_succeeds_free_chain(self):
        """Free chain: an active (unaccepted) quote can be converted directly."""
        quote = self._make_quote()
        response = self._convert(quote)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "confirmed")
        self.assertEqual(SalesOrder.objects.count(), 1)

    def test_unaccept_toggles_back_to_active(self):
        quote = self._make_quote()
        self._accept(quote)
        quote.refresh_from_db()
        self.assertEqual(quote.status, "accepted")

        response = self.client.post(reverse("api_quote_unaccept", args=[quote.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "active")
        quote.refresh_from_db()
        self.assertEqual(quote.status, "active")

        # Un-accepting twice is harmless
        again = self.client.post(reverse("api_quote_unaccept", args=[quote.id]))
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["status"], "active")

    def test_double_convert_returns_400_with_sales_order_id(self):
        quote = self._make_quote()
        self._accept(quote)
        first = self._convert(quote)
        self.assertEqual(first.status_code, 201)

        second = self._convert(quote)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(
            second.json()["detail"], "Quote already converted to a sales order."
        )
        self.assertEqual(second.json()["sales_order"], first.json()["id"])
        self.assertEqual(SalesOrder.objects.count(), 1)

    def test_sequential_numbers_in_same_year(self):
        _, first = self._make_order()
        _, second = self._make_order()
        first_seq = int(first["order_number"].rsplit("-", 1)[1])
        second_seq = int(second["order_number"].rsplit("-", 1)[1])
        self.assertEqual(second_seq, first_seq + 1)


class SalesOrderPriceLockTests(SalesOrderDocBase):
    def test_put_patch_delete_return_405(self):
        _, order = self._make_order()
        url = reverse("api_sales_order_detail", args=[order["id"]])
        self.assertEqual(self.client.put(url, {}, format="json").status_code, 405)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)

    def test_no_generic_post_on_list(self):
        response = self.client.post(
            reverse("api_sales_order_list"), {}, format="json"
        )
        self.assertEqual(response.status_code, 405)


class SalesOrderFulfillTests(SalesOrderDocBase):
    def test_fulfill_then_second_fulfill_400(self):
        _, order = self._make_order()
        url = reverse("api_sales_order_fulfill", args=[order["id"]])

        ok = self.client.post(url)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["status"], "fulfilled")

        again = self.client.post(url)
        self.assertEqual(again.status_code, 400)

    def test_unfulfill_returns_to_confirmed(self):
        _, order = self._make_order()
        self.client.post(reverse("api_sales_order_fulfill", args=[order["id"]]))

        response = self.client.post(
            reverse("api_sales_order_unfulfill", args=[order["id"]])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "confirmed")

        again = self.client.post(
            reverse("api_sales_order_unfulfill", args=[order["id"]])
        )
        self.assertEqual(again.status_code, 400)


class SalesOrderRevertTests(SalesOrderDocBase):
    def test_revert_to_quote_deletes_downstream_documents(self):
        quote, order = self._make_order()
        # Build the full downstream chain: DN + invoice
        note = self.client.post(
            reverse("api_sales_order_create_delivery_note", args=[order["id"]])
        ).json()
        self.client.post(
            reverse("api_sales_order_create_invoice", args=[order["id"]]),
            {"delivery_note": note["id"]},
            format="json",
        )

        response = self.client.post(
            reverse("api_sales_order_revert_to_quote", args=[order["id"]])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], quote.id)

        self.assertEqual(SalesOrder.objects.count(), 0)
        self.assertEqual(DeliveryNote.objects.count(), 0)
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertTrue(Quote.objects.filter(id=quote.id).exists())

        # Quote is usable again: it can be converted once more
        again = self.client.post(
            reverse("api_quote_convert_to_sales_order", args=[quote.id])
        )
        self.assertEqual(again.status_code, 201)


class ConvertedQuoteDeleteTests(SalesOrderDocBase):
    def test_cannot_delete_converted_quote(self):
        quote, _ = self._make_order()
        response = self.client.delete(
            reverse("api_quote_detail", args=[quote.id])
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Quote.objects.filter(id=quote.id).exists())

    def test_can_delete_unconverted_quote(self):
        quote = self._make_quote()
        response = self.client.delete(
            reverse("api_quote_detail", args=[quote.id])
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Quote.objects.filter(id=quote.id).exists())


class SalesOrderListTests(SalesOrderDocBase):
    def test_list_filters(self):
        _, order_one = self._make_order()
        quote_two = Quote.objects.create(
            customer_profile=Coustomer.objects.create(name="Beta"),
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        QuoteItem.objects.create(
            quote=quote_two,
            product=self.product,
            unit_price=Decimal("20.00"),
            cost_price=Decimal("10.00"),
            quantity=1,
            total_price=Decimal("20.00"),
        )
        self._accept(quote_two)
        order_two = self._convert(quote_two).json()
        self.client.post(
            reverse("api_sales_order_fulfill", args=[order_two["id"]])
        )

        url = reverse("api_sales_order_list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["page_size"], 10)
        self.assertEqual(
            {r["order_number"] for r in data["results"]},
            {order_one["order_number"], order_two["order_number"]},
        )
        result = data["results"][0]
        self.assertIn("quote", result)
        self.assertIn("customer", result)
        self.assertIn("status", result)
        self.assertIn("total", result)

        by_customer = self.client.get(url, {"customer": "beta"}).json()
        self.assertEqual(by_customer["count"], 1)
        self.assertEqual(by_customer["results"][0]["customer"]["name"], "Beta")
        self.assertEqual(by_customer["customer"], "beta")

        by_status = self.client.get(url, {"status": "confirmed"}).json()
        self.assertEqual(by_status["count"], 1)
        self.assertEqual(by_status["results"][0]["status"], "confirmed")
        self.assertEqual(by_status["status"], "confirmed")

        today = order_one["created_at"][:10]
        by_date = self.client.get(
            url, {"date_from": today, "date_to": today}
        ).json()
        self.assertEqual(by_date["count"], 2)
        self.assertEqual(by_date["date_from"], today)
        self.assertEqual(by_date["date_to"], today)

    def test_detail_endpoint_shape(self):
        quote, order = self._make_order()
        response = self.client.get(
            reverse("api_sales_order_detail", args=[order["id"]])
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["order_number"], order["order_number"])
        self.assertEqual(data["quote"]["id"], quote.id)
        self.assertIn("quote_date", data["quote"])
        self.assertIn("effective_tax_rate", data)
        self.assertIn("tax_display_name", data)
        self.assertNotIn("cost_price", data["items"][0])


class DeliveryNoteTests(SalesOrderDocBase):
    def _create_dn(self, order_id):
        return self.client.post(
            reverse("api_sales_order_create_delivery_note", args=[order_id])
        )

    def test_create_from_so(self):
        _, order = self._make_order()
        response = self._create_dn(order["id"])
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["delivery_number"], r"^DN-\d{4}-\d{4}$")
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["sales_order"]["id"], order["id"])
        self.assertEqual(data["customer"]["name"], "Acme")
        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["product"]["id"], self.product.id)
        self.assertEqual(item["quantity"], 2)
        self.assertNotIn("unit_price", item)
        self.assertNotIn("total_price", item)

    def test_multiple_notes_per_so(self):
        _, order = self._make_order()
        r1 = self._create_dn(order["id"])
        r2 = self._create_dn(order["id"])
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertNotEqual(r1.json()["id"], r2.json()["id"])

    def test_deliver_with_received_by(self):
        _, order = self._make_order()
        dn = self._create_dn(order["id"]).json()
        url = reverse("api_delivery_note_deliver", args=[dn["id"]])
        response = self.client.post(url, {"received_by": "Jane Doe"}, format="json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "delivered")
        self.assertIsNotNone(data["delivery_date"])
        self.assertEqual(data["received_by"], "Jane Doe")

    def test_deliver_twice_returns_400(self):
        _, order = self._make_order()
        dn = self._create_dn(order["id"]).json()
        url = reverse("api_delivery_note_deliver", args=[dn["id"]])
        self.client.post(url, {"received_by": "Jane"}, format="json")
        again = self.client.post(url, {"received_by": "Jane"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["detail"], "Delivery note already delivered.")

    def test_list_filter_by_status_and_customer(self):
        _, order = self._make_order()
        self._create_dn(order["id"])
        url = reverse("api_delivery_note_list")
        by_status = self.client.get(url, {"status": "pending"}).json()
        self.assertEqual(by_status["count"], 1)
        by_customer = self.client.get(url, {"customer": "acme"}).json()
        self.assertEqual(by_customer["count"], 1)
        no_match = self.client.get(url, {"customer": "zzz"}).json()
        self.assertEqual(no_match["count"], 0)

    def test_unauthenticated_post_returns_403(self):
        _, order = self._make_order()
        anon = APIClient()
        response = anon.post(
            reverse("api_sales_order_create_delivery_note", args=[order["id"]])
        )
        self.assertEqual(response.status_code, 403)

    def test_so_detail_includes_delivery_notes(self):
        _, order = self._make_order()
        dn = self._create_dn(order["id"]).json()
        detail = self.client.get(
            reverse("api_sales_order_detail", args=[order["id"]])
        ).json()
        self.assertIn("delivery_notes", detail)
        self.assertEqual(len(detail["delivery_notes"]), 1)
        self.assertEqual(
            detail["delivery_notes"][0]["delivery_number"], dn["delivery_number"]
        )


class InvoiceTests(SalesOrderDocBase):
    def _create_dn(self, order_id):
        return self.client.post(
            reverse("api_sales_order_create_delivery_note", args=[order_id])
        )

    def _create_invoice_from_so(self, order_id, delivery_note=None):
        data = {}
        if delivery_note is not None:
            data["delivery_note"] = delivery_note
        return self.client.post(
            reverse("api_sales_order_create_invoice", args=[order_id]),
            data,
            format="json",
        )

    def _create_invoice_from_dn(self, note_id):
        return self.client.post(
            reverse("api_delivery_note_create_invoice", args=[note_id]),
            {},
            format="json",
        )

    def _make_manual_order(self):
        quote = Quote.objects.create(
            customer_profile=self.customer,
            tax_rate=Decimal("0.0750"),
        )
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=Decimal("20.00"),
            cost_price=Decimal("10.00"),
            quantity=2,
            total_price=Decimal("40.00"),
        )
        self._accept(quote)
        response = self._convert(quote)
        self.assertEqual(response.status_code, 201, response.json())
        return quote, response.json()

    def test_create_from_sales_order_uses_profile_tax_math(self):
        quote, order = self._make_order()

        response = self._create_invoice_from_so(order["id"])
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["invoice_number"], r"^INV-\d{4}-\d{4}$")
        self.assertEqual(data["status"], "unpaid")
        self.assertIsNone(data["delivery_note"])
        self.assertEqual(data["tax_profile"]["id"], self.tax.id)
        self.assertEqual(data["tax_rate"], "0.1500")
        self.assertEqual(data["subtotal"], "40.00")
        self.assertEqual(data["tax_amount"], "6.00")
        self.assertEqual(data["total"], "46.00")
        self.assertEqual(Decimal(data["tax_amount"]), quote.tax_amount())
        self.assertEqual(Decimal(data["total"]), quote.total())
        self.assertEqual(data["items"][0]["unit_price"], "20.00")
        self.assertEqual(data["items"][0]["quantity"], 2)
        self.assertNotIn("cost_price", data["items"][0])

        invoice = Invoice.objects.get(id=data["id"])
        self.assertEqual(invoice.sales_order_id, order["id"])
        self.assertEqual(invoice.items.get().cost_price, Decimal("10.00"))

        order_detail = self.client.get(
            reverse("api_sales_order_detail", args=[order["id"]])
        ).json()
        self.assertEqual(
            order_detail["invoice"],
            {
                "id": data["id"],
                "invoice_number": data["invoice_number"],
                "status": "unpaid",
            },
        )

    def test_create_from_sales_order_uses_manual_tax_math(self):
        quote, order = self._make_manual_order()

        response = self._create_invoice_from_so(order["id"])
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertIsNone(data["tax_profile"])
        self.assertEqual(data["tax_rate"], "0.0750")
        self.assertEqual(data["effective_tax_rate"], "0.0750")
        self.assertEqual(data["subtotal"], "40.00")
        self.assertEqual(data["tax_amount"], "3.00")
        self.assertEqual(data["total"], "43.00")
        self.assertEqual(Decimal(data["tax_amount"]), quote.tax_amount())
        self.assertEqual(Decimal(data["total"]), quote.total())

    def test_create_from_delivery_note_links_note_and_preserves_totals(self):
        _, order = self._make_order()
        note = self._create_dn(order["id"]).json()

        response = self._create_invoice_from_dn(note["id"])
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["delivery_note"]["id"], note["id"])
        self.assertEqual(data["subtotal"], order["subtotal"])
        self.assertEqual(data["tax_amount"], order["tax_amount"])
        self.assertEqual(data["total"], order["total"])

        note_detail = self.client.get(
            reverse("api_delivery_note_detail", args=[note["id"]])
        ).json()
        self.assertEqual(
            note_detail["invoices"],
            [
                {
                    "id": data["id"],
                    "invoice_number": data["invoice_number"],
                    "status": "unpaid",
                }
            ],
        )

    def test_duplicate_from_sales_order_returns_existing_invoice(self):
        _, order = self._make_order()
        first = self._create_invoice_from_so(order["id"])
        second = self._create_invoice_from_so(order["id"])

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(
            second.json(),
            {
                "detail": "Source document already has an invoice.",
                "invoice": first.json()["id"],
            },
        )

    def test_duplicate_from_delivery_note_returns_existing_invoice(self):
        _, order = self._make_order()
        note = self._create_dn(order["id"]).json()
        first = self._create_invoice_from_dn(note["id"])
        second = self._create_invoice_from_dn(note["id"])

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(second.json()["invoice"], first.json()["id"])

    def test_creation_paths_share_one_invoice_per_sales_order(self):
        _, order = self._make_order()
        note = self._create_dn(order["id"]).json()
        first = self._create_invoice_from_so(order["id"], note["id"])
        second = self._create_invoice_from_dn(note["id"])

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(second.json()["invoice"], first.json()["id"])

    def test_delivery_note_from_different_sales_order_is_rejected(self):
        _, first_order = self._make_order()
        _, second_order = self._make_order()
        other_note = self._create_dn(second_order["id"]).json()

        response = self._create_invoice_from_so(
            first_order["id"], other_note["id"]
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"],
            "Delivery note does not belong to this sales order.",
        )
        self.assertEqual(Invoice.objects.count(), 0)

    def test_mark_paid_and_mark_unpaid_transitions(self):
        _, order = self._make_order()
        invoice = self._create_invoice_from_so(order["id"]).json()
        paid_url = reverse("api_invoice_mark_paid", args=[invoice["id"]])
        unpaid_url = reverse("api_invoice_mark_unpaid", args=[invoice["id"]])

        paid = self.client.post(
            paid_url,
            {"payment_method": "bank", "payment_reference": "TX-123"},
            format="json",
        )
        self.assertEqual(paid.status_code, 200)
        self.assertEqual(paid.json()["status"], "paid")
        self.assertIsNotNone(paid.json()["paid_at"])
        self.assertEqual(paid.json()["payment_method"], "bank")
        self.assertEqual(paid.json()["payment_reference"], "TX-123")

        repeat_paid = self.client.post(paid_url, {}, format="json")
        self.assertEqual(repeat_paid.status_code, 400)

        unpaid = self.client.post(unpaid_url, {}, format="json")
        self.assertEqual(unpaid.status_code, 200)
        self.assertEqual(unpaid.json()["status"], "unpaid")
        self.assertIsNone(unpaid.json()["paid_at"])

        repeat_unpaid = self.client.post(unpaid_url, {}, format="json")
        self.assertEqual(repeat_unpaid.status_code, 400)

    def test_invoice_is_immutable_through_api(self):
        _, order = self._make_order()
        invoice = self._create_invoice_from_so(order["id"]).json()
        url = reverse("api_invoice_detail", args=[invoice["id"]])

        self.assertEqual(self.client.put(url, {}, format="json").status_code, 405)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)

    def test_unauthenticated_invoice_creation_returns_403(self):
        _, order = self._make_order()
        anon = APIClient()

        response = anon.post(
            reverse("api_sales_order_create_invoice", args=[order["id"]]),
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_invoice_numbering_is_independent_from_so_and_dn(self):
        _, first_order = self._make_order()
        _, second_order = self._make_order()
        self._create_dn(first_order["id"])
        self._create_dn(second_order["id"])

        first_invoice = self._create_invoice_from_so(second_order["id"])
        self.assertEqual(first_invoice.status_code, 201)
        self.assertRegex(first_invoice.json()["invoice_number"], r"INV-\d{4}-0001$")

        _, third_order = self._make_order()
        second_invoice = self._create_invoice_from_so(third_order["id"])
        self.assertEqual(second_invoice.status_code, 201)
        self.assertRegex(second_invoice.json()["invoice_number"], r"INV-\d{4}-0002$")

        self.assertEqual(DocumentCounter.objects.get(doc_type="SO").last_seq, 3)
        self.assertEqual(DocumentCounter.objects.get(doc_type="DN").last_seq, 2)
        self.assertEqual(DocumentCounter.objects.get(doc_type="INV").last_seq, 2)

    def test_invoice_list_filters_and_detail_shape(self):
        _, order = self._make_order()
        invoice = self._create_invoice_from_so(order["id"]).json()
        url = reverse("api_invoice_list")
        date = invoice["created_at"][:10]

        response = self.client.get(
            url,
            {
                "customer": "acme",
                "status": "unpaid",
                "date_from": date,
                "date_to": date,
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["customer"], "acme")
        self.assertEqual(data["status"], "unpaid")
        self.assertEqual(data["date_from"], date)
        self.assertEqual(data["date_to"], date)
        self.assertEqual(data["results"][0]["invoice_number"], invoice["invoice_number"])

        detail = self.client.get(
            reverse("api_invoice_detail", args=[invoice["id"]])
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["sales_order"]["id"], order["id"])
        self.assertIn("effective_tax_rate", detail.json())
        self.assertIn("tax_display_name", detail.json())


class FreeChainJumpTests(SalesOrderDocBase):
    """Jump between any stages: quote -> DN, quote -> invoice, revert each."""

    def _create_dn(self, order_id):
        return self.client.post(
            reverse("api_sales_order_create_delivery_note", args=[order_id])
        )

    def test_convert_quote_directly_to_delivery_note(self):
        quote = self._make_quote()
        response = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote.id])
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["delivery_number"], r"^DN-\d{4}-\d{4}$")
        self.assertIsNone(data["sales_order"])
        self.assertEqual(data["quote"]["id"], quote.id)
        self.assertEqual(data["customer"]["name"], "Acme")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["quantity"], 2)

        note = DeliveryNote.objects.get(id=data["id"])
        self.assertIsNone(note.sales_order)
        self.assertEqual(note.quote_id, quote.id)

        # Quote detail exposes the direct delivery note
        detail = self.client.get(reverse("api_quote_detail", args=[quote.id])).json()
        self.assertEqual(len(detail["delivery_notes"]), 1)
        self.assertEqual(
            detail["delivery_notes"][0]["delivery_number"], data["delivery_number"]
        )

    def test_convert_quote_directly_to_invoice(self):
        quote = self._make_quote()
        response = self.client.post(
            reverse("api_quote_convert_to_invoice", args=[quote.id])
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["invoice_number"], r"^INV-\d{4}-\d{4}$")
        self.assertIsNone(data["sales_order"])
        self.assertEqual(data["quote"]["id"], quote.id)
        self.assertEqual(data["subtotal"], "40.00")
        self.assertEqual(data["tax_amount"], "6.00")
        self.assertEqual(data["total"], "46.00")

        invoice = Invoice.objects.get(id=data["id"])
        self.assertIsNone(invoice.sales_order)
        self.assertEqual(invoice.quote_id, quote.id)

        # Duplicate direct invoice is rejected
        second = self.client.post(
            reverse("api_quote_convert_to_invoice", args=[quote.id])
        )
        self.assertEqual(second.status_code, 400)

    def test_invoice_from_quote_sourced_delivery_note(self):
        quote = self._make_quote()
        note = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote.id])
        ).json()
        response = self.client.post(
            reverse("api_delivery_note_create_invoice", args=[note["id"]]),
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertIsNone(data["sales_order"])
        self.assertEqual(data["quote"]["id"], quote.id)
        self.assertEqual(data["delivery_note"]["id"], note["id"])
        self.assertEqual(data["total"], "46.00")

    def test_revert_delivery_note_deletes_attached_invoice(self):
        quote = self._make_quote()
        note = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote.id])
        ).json()
        self.client.post(
            reverse("api_delivery_note_create_invoice", args=[note["id"]]),
            {},
            format="json",
        )

        response = self.client.post(
            reverse("api_delivery_note_revert", args=[note["id"]])
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(DeliveryNote.objects.count(), 0)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_revert_invoice(self):
        quote = self._make_quote()
        invoice = self.client.post(
            reverse("api_quote_convert_to_invoice", args=[quote.id])
        ).json()
        response = self.client.post(
            reverse("api_invoice_revert", args=[invoice["id"]])
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(Invoice.objects.count(), 0)

        # Quote can be converted again after the invoice is gone
        again = self.client.post(
            reverse("api_quote_convert_to_invoice", args=[quote.id])
        )
        self.assertEqual(again.status_code, 201)

    def test_undeliver_returns_to_pending(self):
        _, order = self._make_order()
        note = self._create_dn(order["id"]).json()
        self.client.post(
            reverse("api_delivery_note_deliver", args=[note["id"]]),
            {"received_by": "Jane"},
            format="json",
        )
        response = self.client.post(
            reverse("api_delivery_note_undeliver", args=[note["id"]])
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "pending")
        self.assertIsNone(data["delivery_date"])
        self.assertEqual(data["received_by"], "")

    def test_free_chain_full_cycle(self):
        """Quote -> DN + invoice -> revert DN -> quote -> SO -> revert SO -> quote."""
        quote = self._make_quote()

        # Jump forward: quote -> DN and quote -> invoice (no SO involved)
        note = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote.id])
        ).json()
        invoice = self.client.post(
            reverse("api_quote_convert_to_invoice", args=[quote.id])
        ).json()
        self.assertEqual(DeliveryNote.objects.count(), 1)
        self.assertEqual(Invoice.objects.count(), 1)

        # Jump backward: delete both independently
        self.client.post(reverse("api_delivery_note_revert", args=[note["id"]]))
        self.client.post(reverse("api_invoice_revert", args=[invoice["id"]]))
        self.assertEqual(DeliveryNote.objects.count(), 0)
        self.assertEqual(Invoice.objects.count(), 0)

        # Now the classic path: quote -> SO -> revert SO -> quote
        order = self.client.post(
            reverse("api_quote_convert_to_sales_order", args=[quote.id])
        ).json()
        self.client.post(
            reverse("api_sales_order_revert_to_quote", args=[order["id"]])
        )
        self.assertEqual(SalesOrder.objects.count(), 0)
        self.assertTrue(Quote.objects.filter(id=quote.id).exists())
