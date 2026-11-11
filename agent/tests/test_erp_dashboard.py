"""The dashboard tool: totals, charts and the single ref."""

import re
from datetime import datetime, timedelta

from django.utils import timezone

from backend.payloads.dashboard import dashboard_payload
from backend.services import customers, dashboard, products

from agent.tests.erp_support import DocumentTestCase, ErpTestCase, PRICES, ref
from agent.tests.support import find_tool


def without_clock(content):
    return {key: value for key, value in content.items() if key != "last_updated"}


class DashboardTests(DocumentTestCase):
    def test_reports_totals_charts_and_a_summary_with_each_total(self):
        self.create_quote()
        self.create_quote()
        for name in ("Spare", "Spare two"):
            products.create_product({"name": name, "manfacturer": "Other", **PRICES})
        for name in ("Second", "Third", "Fourth"):
            customers.create_customer({"name": name})
        result = self.call("dashboard_get")
        expected = dashboard_payload(dashboard.get_dashboard())
        self.assert_success(result)
        self.assertEqual(without_clock(result.content), without_clock(expected))
        self.assertEqual((result.content["total_quotes"], result.content["total_products"],
                          result.content["total_customers"]), (2, 3, 4))
        self.assertEqual(result.content["total_revenue"], 50.0)
        self.assertEqual(result.refs, (ref("dashboard", 0, "Dashboard"),))
        self.assertEqual(result.refs[0].url, "/")
        for total in (2, 3, 4):
            self.assertRegex(result.summary, rf"\b{total}\b")
        self.assert_uses({"dashboard_get": ("dashboard.get_dashboard",)})

    def test_description_says_what_the_figures_are(self):
        # Revenue is quote line totals before tax (25.00 for the 28.75 quote), not income,
        # and sales_chart is by manufacturer, not by month.
        description = find_tool("dashboard_get").description
        self.assertIn("before tax", description)
        self.assertIn("any status", description)
        self.assertIn("manufacturers", description)

    def test_charts_have_six_months_and_the_manufacturer_breakdown(self):
        self.create_quote()
        content = self.call("dashboard_get").content
        self.assertEqual(len(content["revenue_chart"]["labels"]), 6)
        self.assertEqual(len(content["revenue_chart"]["values"]), 6)
        self.assertEqual(content["revenue_chart"]["values"][-1], 25.0)
        self.assertEqual(content["sales_chart"], {"labels": ["Maker"], "values": [25.0]})

    def test_last_updated_is_a_current_timestamp(self):
        stamp = datetime.fromisoformat(self.call("dashboard_get").content["last_updated"])
        self.assertLess(abs(timezone.now() - stamp), timedelta(minutes=1))


class EmptyDashboardTests(ErpTestCase):
    def test_an_empty_workspace_reports_zeroes_and_the_placeholder_chart(self):
        result = self.call("dashboard_get")
        self.assert_success(result)
        self.assertEqual(without_clock(result.content),
                         without_clock(dashboard_payload(dashboard.get_dashboard())))
        self.assertEqual((result.content["total_quotes"], result.content["total_products"],
                          result.content["total_customers"], result.content["total_revenue"]),
                         (0, 0, 0, 0.0))
        self.assertEqual(result.content["sales_chart"],
                         {"labels": ["No sales yet"], "values": [0]})
        self.assertEqual(result.refs, (ref("dashboard", 0, "Dashboard"),))
        self.assertTrue(re.search(r"\b0\b", result.summary))
