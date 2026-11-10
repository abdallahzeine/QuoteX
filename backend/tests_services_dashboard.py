from decimal import Decimal

from django.test import TestCase

from backend.models import Coustomer, Product, Quote, QuoteItem
from backend.services.dashboard import get_dashboard


class DashboardServiceTests(TestCase):
    def test_empty_dashboard(self):
        result = get_dashboard()
        self.assertEqual(result.total_revenue, 0.0)
        self.assertEqual(result.revenue_chart["values"], [0.0] * 6)
        self.assertEqual(result.sales_chart, {"labels": ["No sales yet"], "values": [0]})

    def test_counts_and_revenue_use_quote_lines(self):
        customer = Coustomer.objects.create(name="Buyer")
        quote = Quote.objects.create(customer_profile=customer)
        product = Product.objects.create(
            name="Gear", manfacturer="Maker",
            cost_price=Decimal("3"), selling_price=Decimal("5"),
        )
        QuoteItem.objects.create(
            quote=quote, product=product, unit_price=Decimal("5"),
            quantity=2, total_price=Decimal("10"),
        )
        result = get_dashboard()
        counts = (result.total_quotes, result.total_products, result.total_customers)
        self.assertEqual(counts, (1, 1, 1))
        self.assertEqual(result.total_revenue, 10.0)
        self.assertEqual(result.sales_chart, {"labels": ["Maker"], "values": [10.0]})
