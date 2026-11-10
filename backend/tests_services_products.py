from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from backend.models import (
    Coustomer,
    DeliveryNote,
    DeliveryNoteItem,
    Invoice,
    InvoiceItem,
    Product,
    Quote,
    QuoteItem,
    SalesOrder,
    SalesOrderItem,
)
from backend.services import products
from backend.services.errors import NotFound, RuleViolation, ValidationFailed


PRICES = {"cost_price": "10.00", "selling_price": "15.00"}


class ProductServiceTests(TestCase):
    def test_catalogue_crud_and_selector_search(self):
        item = products.create_product(
            {"name": "Pump", "manfacturer": "Flow", "model_number": "AB-12", **PRICES}
        )
        self.assertEqual(products.get_product(item.id), item)
        self.assertEqual(products.list_products(search="flow").items, (item,))
        self.assertEqual(products.search_products(search="12", manufacturer="Flow"), (item,))
        self.assertEqual(products.search_products(search="flow"), ())
        self.assertEqual(products.search_products(manufacturer="Flo"), ())
        self.assertEqual(products.list_manufacturers(), ["Flow"])
        updated = products.update_product(item.id, {"name": "New pump", **PRICES})
        self.assertEqual(updated.name, "New pump")
        products.delete_product(item.id)
        with self.assertRaises(NotFound):
            products.get_product(item.id)

    def test_create_product_reports_a_repeated_non_field_error_once(self):
        with self.assertRaises(ValidationFailed) as caught:
            products.create_product({"name": "Invalid", "cost_price": "10", "selling_price": "5"})
        self.assertEqual(
            caught.exception.errors["__all__"],
            ["Selling price cannot be less than cost price."],
        )

    def test_bulk_create_validates_each_row_before_saving(self):
        with self.assertRaises(ValidationFailed) as caught:
            products.create_products(
                [{"name": "Valid", **PRICES}, {"name": "Invalid", "cost_price": "0"}, "invalid"]
            )
        self.assertEqual([row["index"] for row in caught.exception.errors["errors"]], [1, 2])
        self.assertFalse(Product.objects.exists())
        created = products.create_products([{"name": "One", **PRICES}, {"name": "Two", **PRICES}])
        self.assertEqual([product.name for product in created], ["One", "Two"])

    def test_delete_blocks_products_on_quotes(self):
        used = products.create_product({"name": "Used", **PRICES})
        spare = products.create_product({"name": "Spare", **PRICES})
        customer = Coustomer.objects.create(name="Client")
        quote = Quote.objects.create(customer_profile=customer)
        QuoteItem.objects.create(
            quote=quote,
            product=used,
            quantity=1,
            unit_price=Decimal("15.00"),
            total_price=Decimal("15.00"),
        )
        with self.assertRaisesMessage(RuleViolation, "used on one or more quotes."):
            products.delete_product(used.id)
        result = products.delete_products([used.id, spare.id])
        self.assertEqual((result.deleted, result.blocked), (1, 1))
        self.assertEqual(products.get_product(used.id), used)
        with self.assertRaises(NotFound):
            products.get_product(spare.id)

    def test_products_used_only_by_downstream_lines_cannot_be_deleted(self):
        customer = Coustomer.objects.create(name="Client")
        quote = Quote.objects.create(customer_profile=customer)
        order = SalesOrder.objects.create(
            order_number="SO-1", quote=quote, customer_profile=customer
        )
        note = DeliveryNote.objects.create(delivery_number="DN-1", sales_order=order)
        invoice = Invoice.objects.create(
            invoice_number="INV-1", sales_order=order, customer_profile=customer
        )
        order_item, note_item, invoice_item = products.create_products([
            {"name": "Order item", **PRICES},
            {"name": "Note item", **PRICES},
            {"name": "Invoice item", **PRICES},
        ])
        line = {"quantity": 1, "unit_price": Decimal("15"), "total_price": Decimal("15")}
        SalesOrderItem.objects.create(sales_order=order, product=order_item, **line)
        DeliveryNoteItem.objects.create(delivery_note=note, product=note_item, quantity=1)
        InvoiceItem.objects.create(invoice=invoice, product=invoice_item, **line)

        product_ids = [order_item.id, note_item.id, invoice_item.id]
        for product_id in product_ids:
            with self.subTest(product_id=product_id):
                with self.assertRaisesMessage(RuleViolation, "used on documents."):
                    products.delete_product(product_id)
        result = products.delete_products(product_ids)
        self.assertEqual((result.deleted, result.blocked), (0, 3))
        self.assertEqual(Product.objects.filter(id__in=product_ids).count(), 3)

    def test_bulk_delete_validates_ids_and_counts_distinct_rows(self):
        product = products.create_product({"name": "Delete me", **PRICES})
        for invalid in (str(product.id), [str(product.id)], [True], [1.0], None):
            with self.subTest(invalid=invalid):
                with self.assertRaisesMessage(RuleViolation, "Invalid product ids."):
                    products.delete_products(invalid)
        with self.assertRaisesMessage(RuleViolation, "No products selected for deletion."):
            products.delete_products([])
        unknown = product.id + 100
        result = products.delete_products([product.id, product.id, unknown, unknown, 2**100])
        self.assertEqual((result.deleted, result.blocked, result.not_found), (1, 0, 2))
        repeated = products.delete_products([product.id])
        self.assertEqual((repeated.deleted, repeated.blocked, repeated.not_found), (0, 0, 1))

    def test_bulk_delete_handles_more_ids_than_one_sqlite_query_allows(self):
        Product.objects.bulk_create(
            Product(name=f"Bulk {index}", cost_price=Decimal("1"), selling_price=Decimal("2"))
            for index in range(9000)
        )
        product_ids = list(Product.objects.values_list("id", flat=True))
        unknown = max(product_ids) + 1
        result = products.delete_products([*product_ids, unknown])
        self.assertEqual((result.deleted, result.blocked, result.not_found), (9000, 0, 1))
        self.assertFalse(Product.objects.exists())

    def test_bulk_delete_counts_stay_exact_across_batches(self):
        created = products.create_products([{"name": f"Batch {index}", **PRICES} for index in range(5)])
        on_quote, on_invoice = created[1], created[3]
        customer = Coustomer.objects.create(name="Client")
        quote = Quote.objects.create(customer_profile=customer)
        invoice = Invoice.objects.create(invoice_number="INV-1", customer_profile=customer)
        line = {"quantity": 1, "unit_price": Decimal("15"), "total_price": Decimal("15")}
        QuoteItem.objects.create(quote=quote, product=on_quote, **line)
        InvoiceItem.objects.create(invoice=invoice, product=on_invoice, **line)
        product_ids = [product.id for product in created]
        unknown = max(product_ids) + 1

        with patch.object(products, "_ID_BATCH", 2):
            result = products.delete_products([*product_ids, unknown])

        self.assertEqual((result.deleted, result.blocked, result.not_found), (3, 2, 1))
        self.assertEqual(
            set(Product.objects.values_list("id", flat=True)), {on_quote.id, on_invoice.id},
        )
