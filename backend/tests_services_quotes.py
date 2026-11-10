from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from django.db import connection
from django.test import TestCase

from backend.models import Company, Coustomer, DeliveryNote, Invoice, Product, Quote, SalesOrder, Tax
from backend.services import quotes
from backend.services.errors import NotFound, RuleViolation, ValidationFailed


class QuoteServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = Coustomer.objects.create(name="Acme")
        cls.company = Company.objects.create(name="Issuer", city="Amman")
        cls.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"), is_active=True)
        cls.product = Product.objects.create(
            name="Valve", manfacturer="Maker",
            cost_price=Decimal("8.50"), selling_price=Decimal("12.50"),
        )

    def quote_data(self, **fields):
        return {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": [{"product": self.product.id, "unit_price": "12.50", "quantity": 2}],
            **fields,
        }

    def test_create_quote_snapshots_items_and_tax(self):
        quote = quotes.create_quote(self.quote_data())
        item = quote.items.get()
        self.assertEqual(quote.customer_profile, self.customer)
        self.assertEqual(quote.company_profile, self.company)
        self.assertEqual(quote.tax_rate, self.tax.rate)
        self.assertEqual(item.cost_price, Decimal("8.50"))
        self.assertEqual(item.total_price, Decimal("25.00"))

    def test_get_quote_raises_for_missing_id(self):
        with self.assertRaises(NotFound) as caught:
            quotes.get_quote(999)
        self.assertEqual(caught.exception.model_name, "Quote")

    def test_list_quotes_filters_on_customer_and_quote_date(self):
        earlier = quotes.create_quote(self.quote_data())
        later = quotes.create_quote(self.quote_data())
        Quote.objects.filter(id=earlier.id).update(
            quote_date=datetime(2024, 12, 31, 12, tzinfo=timezone.utc)
        )
        Quote.objects.filter(id=later.id).update(
            quote_date=datetime(2025, 1, 2, 12, tzinfo=timezone.utc)
        )
        page = quotes.list_quotes(customer="cme", date_from="2025-01-01", date_to="bad")
        self.assertEqual(page.items, (later,))
        self.assertEqual(quotes.list_quotes(customer="other").items, ())

    def test_create_quote_parses_inside_its_transaction(self):
        depths = []
        real_parse = quotes._quote_input.parse

        def spy(data):
            depths.append(len(connection.atomic_blocks))
            return real_parse(data)

        baseline = len(connection.atomic_blocks)
        with patch.object(quotes._quote_input, "parse", side_effect=spy):
            quotes.create_quote(self.quote_data())
        self.assertEqual(depths, [baseline + 1])

    def test_list_quotes_loads_tax_profiles_with_the_page(self):
        for _ in range(3):
            quotes.create_quote(self.quote_data())
        with self.assertNumQueries(3):
            page = quotes.list_quotes()
            totals = [quote.total() for quote in page.items]
        self.assertEqual(len(totals), 3)

    def test_form_options_returns_sorted_customers_and_active_options(self):
        earlier_customer = Coustomer.objects.create(name="Aardvark")
        Company.objects.create(name="Inactive", is_active=False)
        Tax.objects.create(name="Old", rate=Decimal("0.20"), is_active=False)
        options = quotes.quote_form_options()
        self.assertEqual(options.customers, (earlier_customer, self.customer))
        self.assertEqual(options.companies, (self.company,))
        self.assertEqual(options.tax_profiles, (self.tax,))
        self.assertEqual(options.manufacturers, ["Maker"])

    def test_update_quote_replaces_items_only_after_validation(self):
        quote = quotes.create_quote(self.quote_data())
        original = quote.items.get()
        with self.assertRaises(ValidationFailed):
            quotes.update_quote(quote.id, self.quote_data(items=[]))
        self.assertEqual(quotes.get_quote(quote.id).items.get(), original)
        updated = quotes.update_quote(quote.id, self.quote_data(
            company_profile=None,
            items=[{"product": self.product.id, "unit_price": "30", "quantity": 1}],
        ))
        self.assertIsNone(updated.company_profile)
        self.assertNotEqual(updated.items.get().id, original.id)
        self.assertEqual(updated.items.get().total_price, Decimal("30.00"))

    def test_create_quote_reports_field_and_line_item_errors(self):
        cases = (
            (self.quote_data(customer=0), {"customer": ["Please select a customer."]}),
            (self.quote_data(company_profile=999), {
                "company_profile": ["Selected company not found or inactive."],
            }),
            (self.quote_data(tax_profile=999), {
                "tax_profile": ["Selected tax profile not found or inactive."],
            }),
            (self.quote_data(items=[{}, {"product": self.product.id, "unit_price": "12"}]), {
                "items": ["Item 2: Please enter a quantity."],
            }),
        )
        for data, errors in cases:
            with self.subTest(errors=errors), self.assertRaises(ValidationFailed) as caught:
                quotes.create_quote(data)
            self.assertEqual(caught.exception.errors, errors)
        self.assertFalse(Quote.objects.exists())

    def test_create_quote_reports_each_input_error(self):
        inactive_company = Company.objects.create(name="Closed", is_active=False)
        inactive_tax = Tax.objects.create(name="Old", rate=Decimal("0.20"), is_active=False)
        product = self.product.id
        valid = {"product": product, "unit_price": "12.50", "quantity": 2}

        def item(**fields):
            return self.quote_data(items=[{**valid, **fields}])

        cases = (
            ({"items": [valid]}, "customer", "Please select a customer."),
            (self.quote_data(customer=999_999), "customer", "Selected customer not found."),
            (self.quote_data(customer="abc"), "customer", "Selected customer not found."),
            (self.quote_data(company_profile=inactive_company.id),
             "company_profile", "Selected company not found or inactive."),
            (self.quote_data(tax_profile=inactive_tax.id),
             "tax_profile", "Selected tax profile not found or inactive."),
            (self.quote_data(items="abc"), "items", "Items must be a list."),
            (self.quote_data(items=[]), "items",
             "Please add at least one complete item to the quote."),
            (self.quote_data(items=[{"product": "", "unit_price": None}]), "items",
             "Please add at least one complete item to the quote."),
            (self.quote_data(items=["abc"]), "items", "Item 1: invalid payload."),
            (item(product=None), "items", "Item 1: Please select a product."),
            (item(unit_price=""), "items", "Item 1: Please enter a unit price."),
            (item(quantity=None), "items", "Item 1: Please enter a quantity."),
            (item(product=999_999), "items", "Item 1: product or prices are invalid."),
            (item(unit_price="abc"), "items", "Item 1: product or prices are invalid."),
            (item(unit_price="-1"), "items", "Item 1: Unit price cannot be negative."),
            (item(cost_price="-1"), "items", "Item 1: Cost price cannot be negative."),
            (item(quantity=1.5), "items", "Item 1: Quantity must be a positive integer."),
            (item(quantity=-2), "items", "Item 1: Quantity must be greater than zero."),
            (item(quantity="x"), "items", "Item 1: product or prices are invalid."),
            (item(quantity=10**100), "items", "Item 1: Quantity is too large."),
            (self.quote_data(items=[valid, {**valid, "quantity": 0}]), "items",
             "Item 2: Quantity must be greater than zero."),
        )
        for data, field, message in cases:
            with self.subTest(field=field, message=message, data=data):
                with self.assertRaises(ValidationFailed) as caught:
                    quotes.create_quote(data)
                self.assertEqual(caught.exception.errors, {field: [message]})
        self.assertFalse(Quote.objects.exists())

    def test_set_quote_status_is_idempotent(self):
        quote = quotes.create_quote(self.quote_data())
        self.assertEqual(quotes.set_quote_status(quote.id, "accepted").status, "accepted")
        self.assertEqual(quotes.set_quote_status(quote.id, "accepted").status, "accepted")
        self.assertEqual(quotes.set_quote_status(quote.id, "active").status, "active")
        with self.assertRaises(RuleViolation):
            quotes.set_quote_status(quote.id, "invalid")

    def test_delete_quote_protects_all_conversion_paths(self):
        for model, fields, message in (
            (
                SalesOrder, {"order_number": "SO-1"},
                "Cannot delete a quote that has been converted to a sales order.",
            ),
            (
                DeliveryNote, {"delivery_number": "DN-1"},
                "Cannot delete a quote that has been converted to a delivery note or invoice.",
            ),
            (
                Invoice, {"invoice_number": "INV-1"},
                "Cannot delete a quote that has been converted to a delivery note or invoice.",
            ),
        ):
            with self.subTest(model=model):
                quote = quotes.create_quote(self.quote_data())
                if model is not DeliveryNote:
                    fields["customer_profile"] = self.customer
                linked = model.objects.create(quote=quote, **fields)
                with self.assertRaisesMessage(RuleViolation, message):
                    quotes.delete_quote(quote.id)
                linked.delete()
                quotes.delete_quote(quote.id)
                self.assertFalse(Quote.objects.filter(id=quote.id).exists())

    def test_create_quote_rounds_prices_before_calculating_total(self):
        quote = quotes.create_quote(self.quote_data(items=[{
            "product": self.product.id,
            "unit_price": "0.014",
            "cost_price": "0.006",
            "quantity": 100,
        }]))
        item = quote.items.get()
        self.assertEqual(item.unit_price, Decimal("0.01"))
        self.assertEqual(item.cost_price, Decimal("0.01"))
        self.assertEqual(item.total_price, Decimal("1.00"))

    def test_create_quote_rejects_nonfinite_and_out_of_range_money(self):
        base = {"product": self.product.id, "unit_price": "12.50", "quantity": 2}
        for override in (
            {"unit_price": "NaN"},
            {"cost_price": "Infinity"},
            {"unit_price": "100000000"},
            {"cost_price": "100000000"},
            {"unit_price": "90000000"},
        ):
            with self.subTest(override=override), self.assertRaises(ValidationFailed) as caught:
                quotes.create_quote(self.quote_data(items=[{**base, **override}]))
            self.assertEqual(caught.exception.errors, {"items": ["Item 1: product or prices are invalid."]})
        self.assertFalse(Quote.objects.exists())

    def test_create_quote_rejects_negative_amount_even_if_it_rounds_to_zero(self):
        item = {"product": self.product.id, "unit_price": "-0.001", "quantity": 1}
        with self.assertRaises(ValidationFailed) as caught:
            quotes.create_quote(self.quote_data(items=[item]))
        self.assertEqual(caught.exception.errors, {"items": ["Item 1: Unit price cannot be negative."]})

    def test_create_quote_rejects_noninteger_and_out_of_range_quantities(self):
        base = {"product": self.product.id, "unit_price": "0"}
        cases = (
            (1.9, "Quantity must be a positive integer."),
            (2.0, "Quantity must be a positive integer."),
            (True, "Quantity must be a positive integer."),
            ("1.9", "product or prices are invalid."),
            ("0", "Quantity must be greater than zero."),
            (10**100, "Quantity is too large."),
        )
        for quantity, message in cases:
            with self.subTest(quantity=quantity), self.assertRaises(ValidationFailed) as caught:
                quotes.create_quote(self.quote_data(items=[{**base, "quantity": quantity}]))
            self.assertEqual(caught.exception.errors, {"items": [f"Item 1: {message}"]})
        self.assertFalse(Quote.objects.exists())

    def test_create_quote_accepts_positive_integer_strings(self):
        item = {"product": self.product.id, "unit_price": "12.50", "quantity": "02"}
        quote = quotes.create_quote(self.quote_data(items=[item]))
        self.assertEqual(quote.items.get().quantity, 2)

    def test_quote_storage_fault_propagates_and_rolls_back_create_and_update(self):
        existing = quotes.create_quote(self.quote_data())
        original_item = existing.items.get()

        with patch("backend.services.quotes.QuoteItem.objects.bulk_create",
                   side_effect=RuntimeError("internal storage fault")):
            with self.assertRaisesMessage(RuntimeError, "internal storage fault"):
                quotes.create_quote(self.quote_data())
            with self.assertRaisesMessage(RuntimeError, "internal storage fault"):
                quotes.update_quote(existing.id, self.quote_data(company_profile=None))

        self.assertEqual(Quote.objects.count(), 1)
        persisted = quotes.get_quote(existing.id)
        self.assertEqual(persisted.company_profile, self.company)
        self.assertEqual(persisted.items.get(), original_item)

    def test_update_quote_requires_all_linked_documents_to_be_reverted(self):
        builders = {
            "sales order": lambda quote: SalesOrder.objects.create(
                quote=quote, customer_profile=self.customer, order_number="SO-locked",
            ),
            "delivery note": lambda quote: DeliveryNote.objects.create(
                quote=quote, delivery_number="DN-locked",
            ),
            "invoice": lambda quote: Invoice.objects.create(
                quote=quote, customer_profile=self.customer, invoice_number="INV-locked",
            ),
        }
        revised_data = self.quote_data(company_profile=None)

        for label, build in builders.items():
            with self.subTest(document=label):
                quote = quotes.create_quote(self.quote_data())
                original_item = quote.items.get()
                document = build(quote)
                try:
                    with self.assertRaisesMessage(
                        RuleViolation,
                        "Quote is locked because it has been converted. Revert the linked documents to edit it.",
                    ):
                        quotes.update_quote(quote.id, revised_data)
                    persisted = quotes.get_quote(quote.id)
                    self.assertEqual(persisted.company_profile, self.company)
                    self.assertEqual(persisted.items.get(), original_item)
                finally:
                    document.delete()

                updated = quotes.update_quote(quote.id, revised_data)
                self.assertIsNone(updated.company_profile)
                self.assertNotEqual(updated.items.get(), original_item)
