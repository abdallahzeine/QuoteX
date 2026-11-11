"""Product tools: name mapping, atomic creation and mixed deletion outcomes."""

from backend.payloads.products import product_payload
from backend.services import products, quotes

from agent.tests.erp_support import DocumentTestCase, PRICES, ref, tool_names


class ProductTests(DocumentTestCase):
    def test_search_pages_by_manufacturer_and_model(self):
        for index in range(12):
            products.create_product({"name": f"Pump {index:02}", "manfacturer": "Flow",
                                       "model_number": "AB-12", **PRICES})
        for number in (1, 2, 999):
            result = self.call("product_search", {"search": "flow", "page": number})
            self.assert_page(result, products.list_products("flow", number), product_payload,
                             "product", "product", lambda row: row["name"])
        result = self.call("product_search", {"search": "AB-12"})
        self.assertEqual(result.content["count"], 12)
        self.assert_uses({"product_search": ("products.list_products",)})

    def test_search_empty_page(self):
        result = self.call("product_search", {"search": "missing"})
        self.assert_page(result, products.list_products("missing"), product_payload,
                         "product", "product", lambda row: row["name"])

    def test_get_prices_margin_and_manufacturer(self):
        result = self.call("product_get", {"product_id": self.product.id})
        self.assert_record(result, product_payload(products.get_product(self.product.id)),
                           "product", "Valve", summary=("Valve",))
        self.assertEqual(result.content["manufacturer"], "Maker")
        self.assertEqual(result.content["profit_amount"], "4.00")
        self.assert_uses({"product_get": ("products.get_product",)})

    def test_get_unknown(self):
        self.assert_missing(self.call("product_get", {"product_id": 999999}), "Product")

    def test_create_maps_manufacturer(self):
        result = self.call("product_create", {"name": "Pump", "manufacturer": "Flow", **PRICES})
        saved = products.get_product(result.content["id"])
        self.assert_record(result, product_payload(saved), "product", "Pump", summary=("Created", "Pump"))
        self.assertEqual(saved.manfacturer, "Flow")
        self.assert_uses({"product_create": ("products.create_product",)})

    def test_create_below_cost_returns_service_non_field_error(self):
        result = self.call("product_create", {"name": "Bad", "cost_price": "10", "selling_price": "5"})
        self.assert_error(result, fields={"__all__": ["Selling price cannot be less than cost price."]})
        self.assertEqual(products.list_products().count, 1)

    def test_bulk_create_returns_every_product_and_ref(self):
        rows = [{"name": name, "manufacturer": "Flow", **PRICES} for name in ("A", "B")]
        result = self.call("product_bulk_create", {"products": rows})
        self.assert_success(result, "Created", "2", "product")
        saved = products.list_products("Flow").items
        self.assertEqual(result.content, {"created": [tool_names(product_payload(p)) for p in saved]})
        self.assertEqual(result.refs, tuple(ref("product", p.id, p.name) for p in saved))
        self.assert_uses({"product_bulk_create": ("products.create_products",)})

    def test_bulk_create_invalid_row_is_atomic_and_errors_are_indexed(self):
        rows = [{"name": "Valid", **PRICES}, {"name": "Bad", "cost_price": "10", "selling_price": "5"}]
        result = self.call("product_bulk_create", {"products": rows})
        self.assert_error(result, fields={"errors": [{"index": 1, "fields": {
            "__all__": ["Selling price cannot be less than cost price."]}}]})
        self.assertEqual(products.list_products().count, 1)

    def test_update_partial_manufacturer_preserves_prices_and_document_snapshot(self):
        quote = self.create_quote()
        result = self.call("product_update", {"product_id": self.product.id, "manufacturer": "New maker"})
        saved = products.get_product(self.product.id)
        self.assert_record(result, product_payload(saved), "product", "Valve", summary=("Updated", "Valve"))
        self.assertEqual((saved.name, saved.model_number, str(saved.cost_price), str(saved.selling_price)),
                         ("Valve", "V1", "8.50", "12.50"))
        self.assertEqual(str(quotes.get_quote(quote.id).items.get().unit_price), "12.50")
        self.assert_uses({"product_update": ("products.get_product", "products.update_product")})

    def test_update_unknown(self):
        self.assert_missing(self.call("product_update", {"product_id": 999999, "manufacturer": "X"}), "Product")

    def test_delete_one_unused_product(self):
        result = self.call("product_delete", {"product_ids": [self.product.id]})
        self.assert_success(result, "1", "deleted", "0", "blocked", "not")
        self.assertEqual(result.content, {"deleted": 1, "blocked": 0, "not_found": 0})
        self.assertEqual(result.refs, ())  # The bulk service returns counts, no identities.
        self.assert_gone(products.get_product, self.product.id)
        self.assert_uses({"product_delete": ("products.delete_products",)})

    def test_delete_many_with_used_and_unknown_ids_is_partial_success(self):
        self.create_quote()
        spare = products.create_product({"name": "Spare", **PRICES})
        result = self.call("product_delete", {"product_ids": [spare.id, self.product.id, 999999]})
        self.assert_success(result, "1", "deleted", "blocked", "not")
        self.assertEqual(result.content, {"deleted": 1, "blocked": 1, "not_found": 1})
        self.assertEqual(result.refs, ())
        self.assert_gone(products.get_product, spare.id)
        self.assertEqual(products.get_product(self.product.id).name, "Valve")

    def test_delete_only_used_product_is_error_with_counts(self):
        self.create_quote()
        result = self.call("product_delete", {"product_ids": [self.product.id]})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, {"deleted": 0, "blocked": 1, "not_found": 0})
        self.assertEqual(result.refs, ())
        self.assertIn("blocked", result.summary.lower())
        self.assertEqual(products.get_product(self.product.id).name, "Valve")

    def test_delete_only_unknown_product_is_error_with_counts(self):
        result = self.call("product_delete", {"product_ids": [999999]})
        self.assertTrue(result.is_error)
        self.assertEqual(result.content, {"deleted": 0, "blocked": 0, "not_found": 1})
        self.assertEqual(result.refs, ())
        self.assertTrue(result.summary)
        self.assertEqual(products.list_products().count, 1)
