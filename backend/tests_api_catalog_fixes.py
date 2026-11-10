from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import Product


class CatalogFixContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create(username="catalog-fixes")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def make_product(self, name="Valve"):
        return Product.objects.create(
            name=name, cost_price=Decimal("8.50"), selling_price=Decimal("12.50"),
        )

    def bulk_delete(self, body):
        return self.client.post(reverse("api_product_bulk_delete"), body, format="json")

    def test_bulk_delete_reads_ids_then_selected_products(self):
        first = self.make_product("First")
        response = self.bulk_delete({"ids": [], "selected_products": [first.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"deleted": 1, "blocked": 0, "not_found": 0})

        for body in ({"ids": None}, {}):
            with self.subTest(body=body):
                response = self.bulk_delete(body)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"detail": "No products selected for deletion."})

        second = self.make_product("Second")
        response = self.bulk_delete({"selected_products": [second.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"deleted": 1, "blocked": 0, "not_found": 0})
        self.assertFalse(Product.objects.exists())
