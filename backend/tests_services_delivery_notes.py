from decimal import Decimal

from django.test import TestCase

from backend.models import Coustomer, DeliveryNote, Invoice, Product, Quote, QuoteItem, SalesOrder, SalesOrderItem
from backend.services import delivery_notes
from backend.services.errors import NotFound, RuleViolation


class DocumentServiceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        customer = Coustomer.objects.create(name="Direct Customer")
        cls.product = Product.objects.create(
            name="Widget", cost_price=Decimal("2.00"), selling_price=Decimal("5.00"),
        )
        cls.quote = Quote.objects.create(customer_profile=customer, tax_rate=Decimal("0.15"))
        values = {
            "product": cls.product,
            "unit_price": Decimal("5.00"),
            "cost_price": Decimal("2.00"),
            "quantity": 2,
            "total_price": Decimal("10.00"),
        }
        QuoteItem.objects.create(quote=cls.quote, **values)
        cls.order = SalesOrder.objects.create(
            quote=cls.quote,
            order_number="SO-test",
            customer_profile=customer,
            tax_rate=cls.quote.tax_rate,
        )
        SalesOrderItem.objects.create(sales_order=cls.order, **values)


class DeliveryNoteServiceTests(DocumentServiceTestCase):
    def test_create_from_sales_order_and_quote(self):
        order_note = delivery_notes.create_delivery_note_from_sales_order(self.order.pk)
        quote_note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)

        self.assertEqual(order_note.sales_order_id, self.order.pk)
        self.assertEqual(quote_note.quote_id, self.quote.pk)
        self.assertNotEqual(quote_note.delivery_number, order_note.delivery_number)
        for note in (order_note, quote_note):
            self.assertEqual(note.status, "pending")
            item = note.items.get()
            self.assertEqual((item.product_id, item.quantity), (self.product.pk, 2))

    def test_get_and_list_notes(self):
        order_note = delivery_notes.create_delivery_note_from_sales_order(self.order.pk)
        quote_note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        delivery_notes.mark_delivered(quote_note.pk)

        self.assertEqual(delivery_notes.get_delivery_note(order_note.pk), order_note)
        page = delivery_notes.list_delivery_notes(
            customer="direct", status="pending", date_from="invalid", page="invalid"
        )
        self.assertEqual(page.items, (order_note,))
        self.assertEqual(page.count, 1)
        self.assertEqual(delivery_notes.list_delivery_notes(date_to="2000-01-01").count, 0)
        with self.assertRaises(NotFound):
            delivery_notes.get_delivery_note(9999)

    def test_mark_delivered_validates_recipient_and_pending_status(self):
        note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        with self.assertRaisesMessage(RuleViolation, "received_by must be a string."):
            delivery_notes.mark_delivered(note.pk, 123)
        with self.assertRaisesMessage(RuleViolation, "received_by must be at most 100 characters."):
            delivery_notes.mark_delivered(note.pk, "x" * 101)

        delivered = delivery_notes.mark_delivered(note.pk, "  Alex  ")
        self.assertEqual((delivered.status, delivered.received_by), ("delivered", "Alex"))
        self.assertIsNotNone(delivered.delivery_date)
        with self.assertRaisesMessage(RuleViolation, "Delivery note already delivered."):
            delivery_notes.mark_delivered(note.pk)

    def test_mark_undelivered_clears_delivery_fields(self):
        note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        delivery_notes.mark_delivered(note.pk, "Alex")

        pending = delivery_notes.mark_undelivered(note.pk)
        self.assertEqual((pending.status, pending.received_by, pending.delivery_date), ("pending", "", None))
        with self.assertRaisesMessage(RuleViolation, "Delivery note is already pending."):
            delivery_notes.mark_undelivered(note.pk)

    def test_f8_delivery_transitions_report_missing_notes(self):
        for transition in (delivery_notes.mark_delivered, delivery_notes.mark_undelivered):
            with self.subTest(transition=transition.__name__):
                with self.assertRaises(NotFound) as error:
                    transition(9999)
                self.assertEqual(error.exception.model_name, "DeliveryNote")

    def test_revert_delivery_note_deletes_its_invoice(self):
        note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        invoice = Invoice.objects.create(
            quote=self.quote,
            customer_profile=self.quote.customer_profile,
            invoice_number="INV-test",
            delivery_note=note,
        )

        delivery_notes.revert_delivery_note(note.pk)

        self.assertFalse(DeliveryNote.objects.filter(pk=note.pk).exists())
        self.assertFalse(Invoice.objects.filter(pk=invoice.pk).exists())
        self.assertTrue(Quote.objects.filter(pk=self.quote.pk).exists())
