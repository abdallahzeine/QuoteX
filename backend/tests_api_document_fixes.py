from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import Invoice, Quote
from backend.services import invoices
from backend.tests_services_delivery_notes import DocumentServiceTestCase


class DocumentFixContractTests(DocumentServiceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.user = get_user_model().objects.create(username="document-fixes")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_f7_invoice_duplicate_keeps_existing_error_shape(self):
        existing = invoices.create_invoice_from_sales_order(self.order.pk)
        response = self.client.post(reverse("api_quote_convert_to_invoice", args=[self.quote.pk]))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "detail": "Source document already has an invoice.",
            "invoice": existing.pk,
        })

    def test_f11_conversion_races_keep_the_duplicate_error_shapes(self):
        with patch.object(Quote, "sales_order", None):
            response = self.client.post(
                reverse("api_quote_convert_to_sales_order", args=[self.quote.pk])
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "detail": "Quote already converted to a sales order.",
            "sales_order": self.order.pk,
        })

        winner = invoices.create_invoice_from_sales_order(self.order.pk)
        with patch.object(invoices, "_existing_source_invoice", return_value=None):
            response = self.client.post(
                reverse("api_sales_order_create_invoice", args=[self.order.pk])
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "detail": "Source document already has an invoice.",
            "invoice": winner.pk,
        })

    def test_mark_paid_null_clears_and_omitted_keeps_payment_fields(self):
        invoice = invoices.create_invoice_from_quote(self.quote.pk)
        url = reverse("api_invoice_mark_paid", args=[invoice.pk])
        for body, expected in (
            ({"payment_method": None}, ("", "old")),
            ({"payment_reference": None, "payment_method": "cash"}, ("cash", "")),
            ({}, ("card", "old")),
        ):
            with self.subTest(body=body):
                Invoice.objects.filter(pk=invoice.pk).update(
                    status="unpaid", paid_at=None, payment_method="card", payment_reference="old",
                )
                response = self.client.post(url, body, format="json")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual((data["payment_method"], data["payment_reference"]), expected)
                self.assertEqual(data["status"], "paid")

    def test_f8_missing_document_transitions_return_not_found(self):
        for route, model in (
            ("api_sales_order_fulfill", "SalesOrder"),
            ("api_sales_order_unfulfill", "SalesOrder"),
            ("api_delivery_note_deliver", "DeliveryNote"),
            ("api_delivery_note_undeliver", "DeliveryNote"),
            ("api_invoice_mark_unpaid", "Invoice"),
        ):
            with self.subTest(route=route):
                response = self.client.post(reverse(route, args=[9999]))
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {
                    "detail": f"No {model} matches the given query.",
                })
