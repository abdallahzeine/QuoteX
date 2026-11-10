import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from backend.models import Company, Coustomer, Product, Quote, QuoteItem, Tax


PAGE = "count page num_pages page_size has_next has_previous start_index end_index results"
CUSTOMER = "id name phone"
COMPANY = (
    "id name email phone tax_code commercial_registration terms street building area "
    "post_code add_no country city short_address website logo is_active"
)
COMPANY_BRIEF = "id name email phone tax_code city full_address"
TAX_BRIEF = "id name rate percentage is_active"
TAX = f"{TAX_BRIEF} description created_at"
PRODUCT_BRIEF = "id name model_number manfacturer"
QUOTE_PRODUCT = f"{PRODUCT_BRIEF} cost_price selling_price price"
PRODUCT = f"{PRODUCT_BRIEF} description product_type cost_price selling_price profit_margin profit_amount"
ACTION = "id title note done due_date created_at updated_at"
TAX_FIELDS = "tax_profile tax_rate effective_tax_rate effective_tax_rate_percentage tax_display_name"
QUOTED_MONEY = "subtotal tax_amount total"
DOCUMENT_ITEM = "id product unit_price quantity total_price"
ORDER_REF = "id order_number"
NOTE_REF = "id delivery_number status"
INVOICE_REF = "id invoice_number status"
QUOTE_FILTERS = "customer date_from date_to"
DOCUMENT_FILTERS = f"{QUOTE_FILTERS} status"
NOTE_LIST = "id delivery_number sales_order quote customer status delivery_date created_at"
TEMPLATE = "document_type config is_factory config_version id created_at updated_at"


class ApiContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create(username="contract")
        cls.customer = Coustomer.objects.create(name="Acme", phone="555-1")
        cls.company = Company.objects.create(name="Issuer", email="issuer@example.com")
        cls.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        cls.product = Product.objects.create(
            name="Widget", manfacturer="Maker", model_number="W-1",
            cost_price=Decimal("10"), selling_price=Decimal("20"),
        )
        cls.quote = Quote.objects.create(
            customer_profile=cls.customer, company_profile=cls.company,
            tax_profile=cls.tax, tax_rate=cls.tax.rate, quote_date=timezone.now(),
        )
        QuoteItem.objects.create(
            quote=cls.quote, product=cls.product, quantity=2,
            unit_price=Decimal("20"), cost_price=Decimal("10"), total_price=Decimal("40"),
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def keys(self, body, fields):
        self.assertEqual(set(body), set(fields.split()))

    def get(self, route, *args, query=None):
        response = self.client.get(reverse(route, args=args), query or {})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def post(self, route, *args, data=None):
        response = self.client.post(reverse(route, args=args), data or {}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def documents(self):
        order = self.post("api_quote_convert_to_sales_order", self.quote.pk)
        note = self.post("api_sales_order_create_delivery_note", order["id"])
        invoice = self.post("api_delivery_note_create_invoice", note["id"])
        return order["id"], note["id"], invoice["id"]

    def test_companies_list_stats_update_and_delete(self):
        created = self.post("api_company_list", data={"name": "Other", "is_active": True})
        self.keys(created, COMPANY)
        listing = self.get("api_company_list", query={"q": "Issuer", "status_filter": "active"})
        self.keys(listing, PAGE)
        self.assertEqual(listing["page_size"], 9)
        self.assertEqual(listing["count"], 1)
        self.keys(listing["results"][0], COMPANY)
        self.keys(self.get("api_company_detail", self.company.pk), COMPANY)
        updated = self.client.patch(
            reverse("api_company_detail", args=[created["id"]]),
            {"name": "Renamed", "is_active": True}, format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["name"], "Renamed")
        self.documents()
        stats = self.get("api_company_stats", self.company.pk)
        self.keys(stats, "quotes sales_orders invoices created_at")
        self.assertEqual(stats["quotes"], {"count": 1, "total": 40.0})
        self.keys(stats["sales_orders"], "count total")
        self.keys(stats["invoices"], "count total paid")
        url = reverse("api_company_detail", args=[self.company.pk])
        blocked = self.client.delete(url)
        self.assertEqual(blocked.status_code, 409)
        self.keys(blocked.json(), "detail code stats")
        self.assertEqual(blocked.json()["code"], "restricted")
        self.assertEqual(blocked.json()["stats"], {"quotes": 1, "sales_orders": 1, "invoices": 1})
        self.assertEqual(self.client.delete(f"{url}?force=true").status_code, 204)
        self.quote.refresh_from_db()
        self.assertIsNone(self.quote.company_profile_id)
        self.assertIsNone(self.quote.sales_order.company_profile_id)
        self.assertIsNone(self.quote.sales_order.invoice.company_profile_id)

    def test_taxes_list_create_update_toggle_and_delete(self):
        created = self.post("api_tax_list", data={"name": "Local", "rate": "0.1", "is_active": True})
        self.keys(created, TAX)
        self.assertEqual(created["rate"], "0.1")
        listing = self.get("api_tax_list", query={"q": "Local", "page": "invalid"})
        self.keys(listing, PAGE)
        self.assertEqual(listing["page_size"], 10)
        self.assertEqual(listing["page"], 1)
        self.keys(listing["results"][0], TAX)
        self.assertEqual(listing["results"][0]["rate"], "0.1000")
        url = reverse("api_tax_detail", args=[created["id"]])
        updated = self.client.put(url, {"name": "Local", "rate": "0.2", "is_active": True}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["percentage"], 20.0)
        toggled = self.client.post(reverse("api_tax_toggle", args=[created["id"]]))
        self.assertEqual(toggled.status_code, 200)
        self.assertFalse(toggled.json()["is_active"])
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_customer_profile_and_actions(self):
        self.documents()
        customer_id = self.customer.pk
        listing = self.get("api_customer_list", query={"search": "acme"})
        self.keys(listing, PAGE)
        self.keys(listing["results"][0], CUSTOMER)
        action = self.post("api_customer_actions", customer_id, data={"title": "Call"})
        self.keys(action, ACTION)
        self.assertEqual(self.get("api_customer_actions", customer_id), {"results": [action]})
        url = reverse("api_customer_action_detail", args=[customer_id, action["id"]])
        updated = self.client.patch(url, {"done": True}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "Call")
        profile = self.get("api_customer_profile", customer_id)
        self.keys(profile, "customer stats documents actions")
        self.keys(profile["customer"], CUSTOMER)
        self.keys(profile["stats"], "total_documents quotes sales_orders delivery_notes invoices outstanding_balance open_actions first_activity last_activity")
        self.assertEqual(profile["stats"]["total_documents"], 4)
        self.assertEqual(profile["stats"]["open_actions"], 0)
        self.keys(profile["documents"], "quotes sales_orders delivery_notes invoices")
        for kind, fields in {
            "quotes": "id number date status total",
            "sales_orders": "id number date status total",
            "delivery_notes": "id number date status",
            "invoices": "id number date status total paid_at",
        }.items():
            self.keys(profile["documents"][kind][0], fields)
        self.keys(profile["actions"][0], ACTION)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_products_list_detail_update_and_bulk_delete(self):
        listing = self.get("api_product_list", query={"search": "W-1"})
        self.keys(listing, f"{PAGE} search")
        self.assertEqual(listing["search"], "W-1")
        self.keys(listing["results"][0], PRODUCT)
        self.keys(self.get("api_product_detail", self.product.pk), PRODUCT)
        spare = self.post("api_product_list", data={"name": "Spare", "cost_price": "2", "selling_price": "3"})
        url = reverse("api_product_detail", args=[spare["id"]])
        updated = self.client.put(url, {"name": "Spare 2", "cost_price": "2", "selling_price": "4"}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["name"], "Spare 2")
        unknown_id = spare["id"] + 100
        deleted = self.client.post(
            reverse("api_product_bulk_delete"),
            {"ids": [self.product.pk, spare["id"], spare["id"], unknown_id]},
            format="json",
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json(), {"deleted": 1, "blocked": 1, "not_found": 1})

    def test_dashboard_and_print_shapes(self):
        dashboard = self.get("api_dashboard")
        self.keys(dashboard, "total_quotes total_products total_customers total_revenue revenue_chart sales_chart last_updated")
        self.assertEqual(dashboard["total_revenue"], 40.0)
        for chart in ("revenue_chart", "sales_chart"):
            self.keys(dashboard[chart], "labels values")
        self.assertEqual(len(dashboard["revenue_chart"]["values"]), 6)
        template = self.get("api_print_template", query={"document_type": "quote"})
        self.keys(template, TEMPLATE)
        self.assertTrue(template["is_factory"])

    def test_quote_filters_form_options_and_selectors(self):
        query = {"customer": "acme", "date_from": "2000-01-01", "date_to": "invalid"}
        quotes = self.get("api_quote_list", query=query)
        self.keys(quotes, f"{PAGE} {QUOTE_FILTERS}")
        self.assertEqual(quotes["count"], 1)
        self.assertEqual({key: quotes[key] for key in query}, query)
        self.assertEqual(self.get("api_quote_list", query={"date_to": "2000-01-01"})["count"], 0)
        self.keys(quotes["results"][0], "id customer quote_date created_at total status")
        self.keys(quotes["results"][0]["customer"], CUSTOMER)
        options = self.get("api_quote_form_options")
        self.keys(options, "customers companies tax_profiles manufacturers")
        self.keys(options["customers"][0], CUSTOMER)
        self.keys(options["companies"][0], "id name city")
        self.keys(options["tax_profiles"][0], "id name rate percentage")
        self.assertEqual(options["manufacturers"], ["Maker"])
        customers = self.get("api_quote_customer_selector", query={"search": "555"})
        self.keys(customers, "results")
        self.keys(customers["results"][0], CUSTOMER)
        products = self.get("api_quote_product_selector", query={"search": "W-1", "manufacturer": "Maker"})
        self.keys(products, "results")
        self.keys(products["results"][0], QUOTE_PRODUCT)

    def test_quote_detail_shape(self):
        self.post("api_quote_convert_to_sales_order", self.quote.pk)
        self.post("api_quote_convert_to_delivery_note", self.quote.pk)
        self.post("api_quote_convert_to_invoice", self.quote.pk)
        detail = self.get("api_quote_detail", self.quote.pk)
        self.keys(detail, f"id customer company status sales_order delivery_notes invoices {TAX_FIELDS} quote_date created_at items {QUOTED_MONEY} total_cost total_profit profit_margin_percentage")
        self.keys(detail["customer"], CUSTOMER)
        self.keys(detail["company"], COMPANY_BRIEF)
        self.keys(detail["tax_profile"], TAX_BRIEF)
        self.keys(detail["sales_order"], ORDER_REF)
        self.keys(detail["delivery_notes"][0], NOTE_REF)
        self.keys(detail["invoices"][0], INVOICE_REF)
        self.keys(detail["items"][0], f"{DOCUMENT_ITEM} cost_price item_cost_total item_profit item_profit_margin")
        self.keys(detail["items"][0]["product"], QUOTE_PRODUCT)

    def test_downstream_document_shapes(self):
        order, note, invoice = self.documents()
        rows = {
            "sales_order": "id order_number quote customer status created_at total",
            "delivery_note": NOTE_LIST,
            "invoice": "id invoice_number sales_order quote customer status total created_at",
        }
        for route, fields in rows.items():
            with self.subTest(route=route):
                listing = self.get(f"api_{route}_list")
                self.keys(listing, f"{PAGE} {DOCUMENT_FILTERS}")
                self.keys(listing["results"][0], fields)
                self.keys(listing["results"][0]["customer"], CUSTOMER)
        sale = self.get("api_sales_order_detail", order)
        self.keys(sale, f"id order_number quote customer company {TAX_FIELDS} status created_at items delivery_notes invoice {QUOTED_MONEY}")
        self.keys(sale["quote"], "id quote_date")
        self.keys(sale["delivery_notes"][0], NOTE_REF)
        self.keys(sale["invoice"], INVOICE_REF)
        delivery = self.get("api_delivery_note_detail", note)
        self.keys(delivery, f"{NOTE_LIST} company received_by items invoices")
        self.keys(delivery["sales_order"], ORDER_REF)
        self.keys(delivery["invoices"][0], INVOICE_REF)
        bill = self.get("api_invoice_detail", invoice)
        self.keys(bill, f"id invoice_number sales_order quote delivery_note customer company {TAX_FIELDS} status paid_at payment_method payment_reference created_at items {QUOTED_MONEY}")
        self.keys(bill["sales_order"], ORDER_REF)
        self.keys(bill["delivery_note"], "id delivery_number")
        for body in (sale, delivery, bill):
            self.keys(body["customer"], CUSTOMER)
            self.keys(body["company"], COMPANY_BRIEF)
            self.keys(body["items"][0], "id product quantity" if body is delivery else DOCUMENT_ITEM)
            self.keys(body["items"][0]["product"], PRODUCT_BRIEF)
        for body in (sale, bill):
            self.keys(body["tax_profile"], TAX_BRIEF)

    def test_error_shapes(self):
        quotes = reverse("api_quote_list")
        template = reverse("api_print_template")
        # The last column is the expected value of the first key in the shape.
        cases = (
            ("post", reverse("api_customer_list"), {}, 400, "name",
             ["This field is required."]),
            ("delete", reverse("api_tax_detail", args=[self.tax.pk]), {}, 400, "detail",
             'Cannot delete tax profile "VAT" because it is used on quotes.'),
            ("post", quotes, {"customer": self.customer.pk, "items": []}, 400, "items",
             ["Please add at least one complete item to the quote."]),
            ("post", quotes, {}, 400, "customer", ["Please select a customer."]),
            ("put", template, {"document_type": "quote", "config": {}}, 400, "detail errors",
             "Invalid print template configuration."),
            ("get", template, {}, 400, "detail", "document_type query parameter is required."),
            ("get", reverse("api_company_detail", args=[9999]), {}, 404, "detail",
             "No Company matches the given query."),
        )
        for method, url, data, status, fields, detail in cases:
            with self.subTest(method=method, url=url, fields=fields):
                if method == "get":
                    response = self.client.get(url)
                else:
                    response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status, response.content)
                self.keys(response.json(), fields)
                self.assertEqual(response.json()[fields.split()[0]], detail)
        anonymous = APIClient(enforce_csrf_checks=True)
        self.assertEqual(anonymous.get(quotes).json(), {"detail": "Authentication credentials were not provided."})
        csrf = anonymous.post(reverse("api_login"), {}, format="json")
        self.assertEqual(csrf.status_code, 403)
        self.assertTrue(csrf.json()["detail"].startswith("CSRF Failed:"))

    def test_provider_error_is_json(self):
        png = SimpleUploadedFile("scan.png", b"image", content_type="image/png")
        views = "backend.views.api_product_import_views"
        config = {"base_url": "https://example.com", "model_id": "vision", "api_key": "test"}
        with (
            patch(f"{views}._user_ai_ready", return_value=(config, None)),
            patch(f"{views}.extract_products_from_images", side_effect=TimeoutError("timeout")),
        ):
            response = self.client.post(reverse("api_product_import_extract"), {"files": png})
        self.assertEqual(response.status_code, 502)
        self.keys(response.json(), "detail")

    def test_f1_business_write_bodies_must_be_objects(self):
        order, note, invoice = self.documents()
        customer = self.customer.pk
        action = self.post("api_customer_actions", customer, data={"title": "Call"})["id"]
        cases = (
            ("post", "api_tax_list", ()),
            ("put", "api_tax_detail", (self.tax.pk,)),
            ("post", "api_company_list", ()),
            ("patch", "api_company_detail", (self.company.pk,)),
            ("post", "api_customer_list", ()),
            ("put", "api_customer_detail", (customer,)),
            ("patch", "api_customer_detail", (customer,)),
            ("post", "api_customer_actions", (customer,)),
            ("patch", "api_customer_action_detail", (customer, action)),
            ("post", "api_product_list", ()),
            ("put", "api_product_detail", (self.product.pk,)),
            ("post", "api_product_bulk_delete", ()),
            ("post", "api_quote_list", ()),
            ("put", "api_quote_detail", (self.quote.pk,)),
            ("post", "api_delivery_note_deliver", (note,)),
            ("post", "api_sales_order_create_invoice", (order,)),
            ("post", "api_invoice_mark_paid", (invoice,)),
            ("put", "api_print_template", ()),
        )
        for method, route, args in cases:
            with self.subTest(method=method, route=route):
                response = getattr(self.client, method)(
                    reverse(route, args=args), [1, 2], format="json"
                )
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json(), {"detail": "Request body must be a JSON object."})

    def test_f15_unknown_api_path_returns_json_404(self):
        dist = tempfile.TemporaryDirectory()
        # Cleanups run last-in first-out: responses close before the directory is removed,
        # which Windows needs because FileResponse holds the file open.
        self.addCleanup(dist.cleanup)
        Path(dist.name, "index.html").write_text("<html>app</html>", encoding="utf-8")

        def get(url):
            response = self.client.get(url)
            self.addCleanup(response.close)
            return response

        with override_settings(FRONTEND_DIST_DIR=dist.name):
            for url in ("/api", "/api/", "/api/no-such-endpoint/", "/api/quotes/1/typo/"):
                with self.subTest(url=url):
                    response = get(url)
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response["Content-Type"], "application/json")
                    self.assertEqual(response.json(), {"detail": "Not found."})
            spa = get("/quotes/5/")
        self.assertEqual(spa.status_code, 200)
        self.assertEqual(b"".join(spa.streaming_content), b"<html>app</html>")

    def test_unhandled_error_is_html(self):
        self.client.raise_request_exception = False
        with patch.object(Company, "get_full_address", side_effect=RuntimeError("internal")):
            response = self.client.get(reverse("api_quote_detail", args=[self.quote.pk]))
        self.assertEqual(response.status_code, 500)
        self.assertTrue(response["Content-Type"].startswith("text/html"))
        self.assertNotContains(response, "internal", status_code=500)
