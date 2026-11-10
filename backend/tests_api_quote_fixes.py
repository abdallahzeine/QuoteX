from decimal import Decimal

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
