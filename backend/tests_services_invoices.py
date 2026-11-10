from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError

from backend.models import DeliveryNote, DocumentCounter, Invoice, InvoiceItem, SalesOrder
from backend.services import delivery_notes, invoices
from backend.services.errors import NotFound, RuleViolation
from backend.tests_services_delivery_notes import DocumentServiceTestCase


class InvoiceServiceTests(DocumentServiceTestCase):
    def test_create_invoice_from_sales_order_copies_snapshot(self):
        note = delivery_notes.create_delivery_note_from_sales_order(self.order.pk)
        invoice = invoices.create_invoice_from_sales_order(self.order.pk, note.pk)

        self.assertEqual(invoice.sales_order_id, self.order.pk)
        self.assertEqual(invoice.delivery_note_id, note.pk)
        self.assertEqual(invoice.tax_rate, Decimal("0.1500"))
        self.assertEqual(invoice.total(), Decimal("11.50"))
        self.assertEqual(invoice.items.get().cost_price, Decimal("2.00"))

        with self.assertRaisesMessage(RuleViolation, "Source document already has an invoice.") as error:
            invoices.create_invoice_from_sales_order(self.order.pk)
        self.assertEqual(error.exception.extra, {"invoice": invoice.pk})

    def test_sales_order_invoice_rejects_unrelated_delivery_note(self):
        note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        with self.assertRaisesMessage(RuleViolation, "Delivery note does not belong to this sales order."):
            invoices.create_invoice_from_sales_order(self.order.pk, note.pk)
        self.assertFalse(Invoice.objects.exists())

    def test_create_invoice_from_delivery_note_resolves_both_sources(self):
        order_note = delivery_notes.create_delivery_note_from_sales_order(self.order.pk)
        order_invoice = invoices.create_invoice_from_delivery_note(order_note.pk)
        self.assertEqual(order_invoice.sales_order_id, self.order.pk)
        self.assertEqual(order_invoice.delivery_note_id, order_note.pk)
        invoices.revert_invoice(order_invoice.pk)

        quote_note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        quote_invoice = invoices.create_invoice_from_delivery_note(quote_note.pk)
        self.assertEqual(quote_invoice.quote_id, self.quote.pk)
        self.assertEqual(quote_invoice.delivery_note_id, quote_note.pk)
        self.assertEqual(quote_invoice.total(), Decimal("11.50"))

    def test_delivery_note_invoice_rejects_a_missing_source(self):
        note = DeliveryNote.objects.create(delivery_number="DN-source-missing")
        with self.assertRaisesMessage(RuleViolation, "Delivery note has no source document."):
            invoices.create_invoice_from_delivery_note(note.pk)

    def test_create_invoice_from_quote(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        self.assertEqual(invoice.quote_id, self.quote.pk)
        self.assertIsNone(invoice.sales_order_id)
        self.assertEqual(invoice.total(), Decimal("11.50"))
        with self.assertRaises(RuleViolation) as error:
            invoices.create_invoice_from_quote(self.quote.pk)
        self.assertEqual(error.exception.extra, {"invoice": invoice.pk})

    def test_f7_sales_order_invoice_blocks_quote_and_quote_delivery_note_paths(self):
        existing = invoices.create_invoice_from_sales_order(self.order.pk)
        note = delivery_notes.create_delivery_note_from_quote(self.quote.pk)
        for create, source_id in (
            (invoices.create_invoice_from_quote, self.quote.pk),
            (invoices.create_invoice_from_delivery_note, note.pk),
        ):
            with self.subTest(create=create.__name__):
                with self.assertRaises(RuleViolation) as error:
                    create(source_id)
                self.assertEqual(error.exception.extra, {"invoice": existing.pk})
        self.assertEqual(Invoice.objects.count(), 1)

    def test_f7_quote_invoice_blocks_sales_order_and_its_delivery_note_paths(self):
        existing = invoices.create_invoice_from_quote(self.quote.pk)
        note = delivery_notes.create_delivery_note_from_sales_order(self.order.pk)
        for create, source_id in (
            (invoices.create_invoice_from_sales_order, self.order.pk),
            (invoices.create_invoice_from_delivery_note, note.pk),
        ):
            with self.subTest(create=create.__name__):
                with self.assertRaises(RuleViolation) as error:
                    create(source_id)
                self.assertEqual(error.exception.extra, {"invoice": existing.pk})
        self.assertEqual(Invoice.objects.count(), 1)

    def test_f11_invoice_collision_reports_winner_and_rolls_back_counter(self):
        winner = invoices.create_invoice_from_sales_order(self.order.pk)
        counter = DocumentCounter.objects.get(doc_type="INV")

        # Hide the winner from the initial check, then hit the real database constraint.
        with patch.object(invoices, "_existing_source_invoice", return_value=None):
            with self.assertRaises(RuleViolation) as error:
                invoices.create_invoice_from_sales_order(self.order.pk)
        self.assertEqual(error.exception.extra, {"invoice": winner.pk})
        self.assertEqual(DocumentCounter.objects.get(pk=counter.pk).last_seq, counter.last_seq)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_f11_unrelated_invoice_integrity_error_propagates(self):
        failure = IntegrityError("unrelated invoice item constraint")
        with patch.object(invoices, "_copy_invoice_items", side_effect=failure):
            with self.assertRaises(IntegrityError) as error:
                invoices.create_invoice_from_sales_order(self.order.pk)
        self.assertIs(error.exception, failure)
        self.assertFalse(Invoice.objects.exists())
        self.assertFalse(DocumentCounter.objects.filter(doc_type="INV").exists())

    def test_get_and_list_invoices(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        self.assertEqual(invoices.get_invoice(invoice.pk), invoice)
        page = invoices.list_invoices(
            customer="direct", status="unpaid", date_from="invalid", page="invalid"
        )
        self.assertEqual(page.items, (invoice,))
        self.assertEqual(invoices.list_invoices(date_to="2000-01-01").count, 0)
        self.assertEqual(invoices.list_invoices(status="paid").count, 0)
        with self.assertRaises(NotFound):
            invoices.get_invoice(9999)

    def test_mark_paid_validates_payment_values_and_preserves_omitted_fields(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        Invoice.objects.filter(pk=invoice.pk).update(payment_reference="old")
        with self.assertRaisesMessage(RuleViolation, "payment_method must be a string."):
            invoices.mark_invoice_paid(invoice.pk, payment_method=123)
        with self.assertRaisesMessage(RuleViolation, "payment_reference must be at most 100 characters."):
            invoices.mark_invoice_paid(invoice.pk, payment_reference="x" * 101)

        paid = invoices.mark_invoice_paid(invoice.pk, payment_method="bank")
        self.assertEqual((paid.status, paid.payment_method, paid.payment_reference), ("paid", "bank", "old"))
        self.assertIsNotNone(paid.paid_at)
        with self.assertRaisesMessage(RuleViolation, "Invoice is already paid."):
            invoices.mark_invoice_paid(invoice.pk)

    def test_mark_paid_keeps_omitted_and_clears_null_payment_fields(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        Invoice.objects.filter(pk=invoice.pk).update(payment_method="card", payment_reference="old")

        paid = invoices.mark_invoice_paid(invoice.pk, payment_reference=None)

        self.assertEqual((paid.payment_method, paid.payment_reference), ("card", ""))
        invoices.mark_invoice_unpaid(invoice.pk)
        Invoice.objects.filter(pk=invoice.pk).update(payment_method="card", payment_reference="old")
        paid = invoices.mark_invoice_paid(invoice.pk, payment_method="", payment_reference="new")
        self.assertEqual((paid.payment_method, paid.payment_reference), ("", "new"))

    def test_mark_unpaid_clears_payment_fields(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        invoices.mark_invoice_paid(invoice.pk, payment_method="cash", payment_reference="123")

        unpaid = invoices.mark_invoice_unpaid(invoice.pk)
        self.assertEqual((unpaid.status, unpaid.payment_method, unpaid.payment_reference), ("unpaid", "", ""))
        self.assertIsNone(unpaid.paid_at)
        with self.assertRaisesMessage(RuleViolation, "Invoice is already unpaid."):
            invoices.mark_invoice_unpaid(invoice.pk)

    def test_f8_mark_invoice_unpaid_reports_missing_invoice(self):
        with self.assertRaises(NotFound) as error:
            invoices.mark_invoice_unpaid(9999)
        self.assertEqual(error.exception.model_name, "Invoice")

    def test_revert_invoice_deletes_items_and_keeps_source(self):
        invoice = invoices.create_invoice_from_sales_order(self.order.pk)
        item_id = invoice.items.get().pk

        invoices.revert_invoice(invoice.pk)

        self.assertFalse(Invoice.objects.filter(pk=invoice.pk).exists())
        self.assertFalse(InvoiceItem.objects.filter(pk=item_id).exists())
        self.assertTrue(SalesOrder.objects.filter(pk=self.order.pk).exists())
