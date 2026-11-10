from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import (
    Coustomer,
    DeliveryNote,
    DeliveryNoteItem,
    Invoice,
    InvoiceItem,
    Product,
    Quote,
    SalesOrder,
    SalesOrderItem,
)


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

    def test_f2_product_on_document_lines_returns_400(self):
        customer = Coustomer.objects.create(name="Client")
        quote = Quote.objects.create(customer_profile=customer)
        order = SalesOrder.objects.create(order_number="SO-1", quote=quote, customer_profile=customer)
        note = DeliveryNote.objects.create(delivery_number="DN-1", sales_order=order)
        invoice = Invoice.objects.create(invoice_number="INV-1", customer_profile=customer)
        line = {"quantity": 1, "unit_price": Decimal("15"), "total_price": Decimal("15")}
        cases = (
            ("sales order", lambda product: SalesOrderItem.objects.create(
                sales_order=order, product=product, **line)),
            ("delivery note", lambda product: DeliveryNoteItem.objects.create(
                delivery_note=note, product=product, quantity=1)),
            ("invoice", lambda product: InvoiceItem.objects.create(
                invoice=invoice, product=product, **line)),
        )
        for label, add_line in cases:
            with self.subTest(document=label):
                product = self.make_product(f"On {label}")
                add_line(product)
                response = self.client.delete(reverse("api_product_detail", args=[product.pk]))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {
                    "detail": f'Cannot delete product "On {label}" because it is used on documents.',
                })
                self.assertTrue(Product.objects.filter(pk=product.pk).exists())

    def test_f6_customer_with_invoice_returns_400(self):
        for label, create in (
            ("invoice", lambda customer: Invoice.objects.create(
                invoice_number="INV-1", customer_profile=customer)),
            ("sales order", lambda customer: SalesOrder.objects.create(
                order_number="SO-1", customer_profile=customer,
                quote=Quote.objects.create(customer_profile=Coustomer.objects.create(name="Other")),
            )),
        ):
            with self.subTest(document=label):
                customer = Coustomer.objects.create(name=f"Has {label}")
                create(customer)
                response = self.client.delete(reverse("api_customer_detail", args=[customer.pk]))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {
                    "detail": f'Cannot delete customer "Has {label}" because they have '
                              "associated sales orders or invoices.",
                })
                self.assertTrue(Coustomer.objects.filter(pk=customer.pk).exists())

    def test_f9_multipart_tax_create_and_update_keep_activation(self):
        created = self.client.post(
            reverse("api_tax_list"), {"name": "VAT", "rate": "0.15"}, format="multipart",
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertTrue(created.json()["is_active"])
        url = reverse("api_tax_detail", args=[created.json()["id"]])
        for body, expected in (
            ({"name": "VAT", "rate": "0.16"}, True),
            ({"name": "VAT", "rate": "0.16", "is_active": "false"}, False),
            ({"name": "VAT", "rate": "0.17"}, False),
        ):
            with self.subTest(body=body):
                response = self.client.put(url, body, format="multipart")
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json()["is_active"], expected)
                self.assertEqual(response.json()["rate"], body["rate"])

    def test_f16_product_form_error_reported_once(self):
        response = self.client.post(
            reverse("api_product_list"),
            {"name": "Invalid", "cost_price": "10", "selling_price": "5"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "__all__": ["Selling price cannot be less than cost price."],
        })
        self.assertFalse(Product.objects.exists())
