from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase

from backend.models import Coustomer, DeliveryNote, DocumentCounter, Invoice, Product, Quote, SalesOrder, Tax
from backend.services import quotes, sales_orders
from backend.services.errors import NotFound, RuleViolation


class SalesOrderServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = Coustomer.objects.create(name="Acme")
        cls.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"), is_active=True)
        cls.product = Product.objects.create(
            name="Valve", cost_price=Decimal("8.50"), selling_price=Decimal("12.50"),
        )

    def create_quote(self):
        return quotes.create_quote({
            "customer": self.customer.id,
            "tax_profile": self.tax.id,
            "items": [{"product": self.product.id, "unit_price": "12.50", "quantity": 2}],
        })

    def test_create_sales_order_from_quote_freezes_prices_and_tax(self):
        quote = self.create_quote()
        order = sales_orders.create_sales_order_from_quote(quote.id)
        self.assertEqual(quote.status, "active")
        self.assertEqual(order.status, "confirmed")
        self.assertEqual(order.quote, quote)
        self.assertEqual(order.tax_rate, Decimal("0.15"))
        self.assertTrue(order.order_number.startswith("SO-"))
        self.assertEqual(order.items.get().cost_price, Decimal("8.50"))
        self.assertEqual(order.items.get().total_price, Decimal("25.00"))

    def test_second_conversion_reports_existing_order(self):
        quote = self.create_quote()
        order = sales_orders.create_sales_order_from_quote(quote.id)
        with self.assertRaisesMessage(RuleViolation, "Quote already converted to a sales order.") as caught:
            sales_orders.create_sales_order_from_quote(quote.id)
        self.assertEqual(caught.exception.extra, {"sales_order": order.id})

    def test_f11_conversion_collision_reports_winner_and_rolls_back_counter(self):
        quote = self.create_quote()
        winner = sales_orders.create_sales_order_from_quote(quote.id)
        counter = DocumentCounter.objects.get(doc_type="SO")

        # Hide the winner from the initial check, then hit the real database constraint.
        with patch.object(Quote, "sales_order", None):
            with self.assertRaises(RuleViolation) as error:
                sales_orders.create_sales_order_from_quote(quote.id)
        self.assertEqual(error.exception.extra, {"sales_order": winner.pk})
        self.assertEqual(DocumentCounter.objects.get(pk=counter.pk).last_seq, counter.last_seq)
        self.assertEqual(SalesOrder.objects.count(), 1)

    def test_f11_unrelated_conversion_integrity_error_propagates(self):
        quote = self.create_quote()
        failure = IntegrityError("unrelated item constraint")
        with patch.object(sales_orders, "_copy_quote_items", side_effect=failure):
            with self.assertRaises(IntegrityError) as error:
                sales_orders.create_sales_order_from_quote(quote.id)
        self.assertIs(error.exception, failure)
        self.assertFalse(SalesOrder.objects.exists())
        self.assertFalse(DocumentCounter.objects.filter(doc_type="SO").exists())

    def test_get_sales_order_raises_for_missing_id(self):
        order = sales_orders.create_sales_order_from_quote(self.create_quote().id)
        self.assertEqual(sales_orders.get_sales_order(order.id), order)
        with self.assertRaises(NotFound) as caught:
            sales_orders.get_sales_order(999)
        self.assertEqual(caught.exception.model_name, "SalesOrder")

    def test_list_sales_orders_combines_filters(self):
        order = sales_orders.create_sales_order_from_quote(self.create_quote().id)
        sales_orders.create_sales_order_from_quote(self.create_quote().id)
        sales_orders.set_sales_order_status(order.id, "fulfilled")
        page = sales_orders.list_sales_orders(
            customer="cme", status="fulfilled", date_from="2000-01-01", date_to="bad",
        )
        self.assertEqual(page.items, (order,))
        self.assertEqual(sales_orders.list_sales_orders(date_to="2000-01-01").count, 0)

    def test_set_sales_order_status_requires_state_transition(self):
        order = sales_orders.create_sales_order_from_quote(self.create_quote().id)
        self.assertEqual(sales_orders.set_sales_order_status(order.id, "fulfilled").status, "fulfilled")
        with self.assertRaisesMessage(RuleViolation, "Sales order is already fulfilled."):
            sales_orders.set_sales_order_status(order.id, "fulfilled")
        self.assertEqual(sales_orders.set_sales_order_status(order.id, "confirmed").status, "confirmed")
        with self.assertRaisesMessage(RuleViolation, "Sales order is already confirmed."):
            sales_orders.set_sales_order_status(order.id, "confirmed")

    def test_f8_sales_order_transitions_report_missing_orders(self):
        for status in ("fulfilled", "confirmed"):
            with self.subTest(status=status):
                with self.assertRaises(NotFound) as error:
                    sales_orders.set_sales_order_status(9999, status)
                self.assertEqual(error.exception.model_name, "SalesOrder")

    def test_revert_sales_order_removes_its_downstream_documents(self):
        quote = self.create_quote()
        order = sales_orders.create_sales_order_from_quote(quote.id)
        note = DeliveryNote.objects.create(sales_order=order, delivery_number="DN-1")
        Invoice.objects.create(
            sales_order=order, delivery_note=note, invoice_number="INV-1",
            customer_profile=self.customer,
        )
        Invoice.objects.create(
            delivery_note=note, invoice_number="INV-2", customer_profile=self.customer,
        )
        unrelated_note = DeliveryNote.objects.create(quote=quote, delivery_number="DN-2")

        self.assertEqual(sales_orders.revert_sales_order(order.id), quote)
        self.assertFalse(SalesOrder.objects.exists())
        self.assertFalse(Invoice.objects.exists())
        self.assertEqual(list(DeliveryNote.objects.all()), [unrelated_note])
