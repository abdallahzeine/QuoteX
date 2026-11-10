from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import Coustomer, Product


class QuoteFixContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create(username="quote-fixes")
        cls.customer = Coustomer.objects.create(name="Acme")
        cls.product = Product.objects.create(
            name="Valve", cost_price=Decimal("8.50"), selling_price=Decimal("12.50"),
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def quote_data(self, **item_fields):
        return {
            "customer": self.customer.id,
            "items": [{
                "product": self.product.id, "unit_price": "12.50", "quantity": 2,
                **item_fields,
            }],
        }

    def test_nonfinite_quote_price_returns_indexed_item_error(self):
        response = self.client.post(
            reverse("api_quote_list"), self.quote_data(unit_price="NaN"), format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"items": ["Item 1: product or prices are invalid."]})

    def test_fractional_quote_quantity_returns_indexed_item_error(self):
        response = self.client.post(
            reverse("api_quote_list"), self.quote_data(quantity=1.9), format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"items": ["Item 1: Quantity must be a positive integer."]})

    def test_quote_storage_fault_returns_500_without_exception_details(self):
        url = reverse("api_quote_list")
        created = self.client.post(url, self.quote_data(), format="json")
        self.assertEqual(created.status_code, 201)
        quote_url = reverse("api_quote_detail", args=[created.json()["id"]])
        self.client.raise_request_exception = False

        with (
            patch("backend.services.quotes.QuoteItem.objects.bulk_create",
                  side_effect=RuntimeError("internal storage fault")),
            self.assertLogs("django.request", level="ERROR") as logs,
        ):
            create = self.client.post(url, self.quote_data(), format="json")
            update = self.client.put(quote_url, self.quote_data(), format="json")

        for response in (create, update):
            self.assertEqual(response.status_code, 500)
            self.assertNotContains(response, "internal storage fault", status_code=500)
        self.assertEqual(len(logs.records), 2)

    def test_put_and_patch_refuse_converted_quote(self):
        for conversion in (
            "api_quote_convert_to_sales_order",
            "api_quote_convert_to_delivery_note",
            "api_quote_convert_to_invoice",
        ):
            created = self.client.post(reverse("api_quote_list"), self.quote_data(), format="json")
            self.assertEqual(created.status_code, 201)
            quote_id = created.json()["id"]
            converted = self.client.post(reverse(conversion, args=[quote_id]))
            self.assertEqual(converted.status_code, 201)
            url = reverse("api_quote_detail", args=[quote_id])

            for method in ("put", "patch"):
                with self.subTest(conversion=conversion, method=method):
                    response = getattr(self.client, method)(
                        url, self.quote_data(unit_price="30.00"), format="json",
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json(), {
                        "detail": "Quote is locked because it has been converted. Revert the linked documents to edit it.",
                    })
