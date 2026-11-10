from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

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
