import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from backend.models import Company, Coustomer, Product, Quote, Tax


class SignedInTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="clerk", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)


class StartupTests(SimpleTestCase):
    def test_urls_load_in_a_fresh_process(self):
        """Import order in the test process hides circular imports."""
        result = subprocess.run(
            [sys.executable, "-c", "import django; django.setup(); import main.urls"],
            cwd=settings.BASE_DIR,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class SessionAndRequestTests(TestCase):
    def setUp(self):
        User.objects.create_user(username="clerk", password="secret123")
        self.client = APIClient(enforce_csrf_checks=True)

    def _token(self):
        self.client.get(reverse("api_me"))
        return self.client.cookies["csrftoken"].value

    def _post(self, url, body):
        return self.client.post(
            url, body, content_type="application/json", HTTP_X_CSRFTOKEN=self._token()
        )

    def test_missing_session_is_told_apart_from_other_refusals(self):
        anonymous = self.client.get(reverse("api_quote_list"))
        self.assertEqual(anonymous.status_code, 403)
        self.assertEqual(anonymous.json()["code"], "not_authenticated")

        self.client.login(username="clerk", password="secret123")
        no_token = self.client.post(reverse("api_logout"))
        self.assertEqual(no_token.status_code, 403)
        self.assertNotIn("code", no_token.json())

    def test_body_that_is_not_an_object_is_a_400(self):
        self.client.login(username="clerk", password="secret123")
        for url in (reverse("api_customer_list"), reverse("api_product_bulk_delete")):
            for body in ([1, 2], "text", 5, None):
                with self.subTest(url=url, body=body):
                    response = self._post(url, json.dumps(body))
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(
                        response.json()["detail"], "Request body must be a JSON object."
                    )

    def test_login_body_that_is_not_an_object_is_a_400(self):
        for body in ("[1]", '"clerk"', "{broken"):
            with self.subTest(body=body):
                self.assertEqual(self._post(reverse("api_login"), body).status_code, 400)

    def test_unknown_api_address_is_a_json_404(self):
        for method in ("get", "post", "delete"):
            for url in ("/api/nothing/", "/api/quotes/abc/", "/api", "/api/"):
                with self.subTest(method=method, url=url):
                    response = getattr(self.client, method)(url)
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"detail": "Not found."})


class TimeZoneTests(SignedInTestCase):
    """22:30 UTC on 10 March is already 11 March in Riyadh (UTC+3)."""

    def setUp(self):
        super().setUp()
        customer = Coustomer.objects.create(name="Acme")
        quote = Quote.objects.create(customer_profile=customer)
        late = datetime(2026, 3, 10, 22, 30, tzinfo=timezone.utc)
        Quote.objects.filter(pk=quote.pk).update(quote_date=late, created_at=late)

    def _count(self, day, zone=None):
        headers = {"HTTP_X_TIME_ZONE": zone} if zone else {}
        response = self.client.get(
            reverse("api_quote_list"), {"date_from": day, "date_to": day}, **headers
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["count"]

    def test_days_follow_the_browser_time_zone(self):
        self.assertEqual(self._count("2026-03-11", "Asia/Riyadh"), 1)
        self.assertEqual(self._count("2026-03-10", "Asia/Riyadh"), 0)
        # West of UTC it is still the 10th.
        self.assertEqual(self._count("2026-03-10", "America/New_York"), 1)

    def test_without_a_usable_zone_the_server_default_applies(self):
        for zone in (None, "Nowhere/City", "../../etc/passwd", "Europe"):
            with self.subTest(zone=zone):
                self.assertEqual(self._count("2026-03-10", zone), 1)

    def test_zone_does_not_leak_into_the_next_request(self):
        self.assertEqual(self._count("2026-03-11", "Asia/Riyadh"), 1)
        self.assertEqual(self._count("2026-03-10"), 1)


class PickerAndSearchTests(SignedInTestCase):
    def test_chosen_customer_filters_by_id_not_by_part_of_a_name(self):
        ali = Coustomer.objects.create(name="Ali")
        other = Coustomer.objects.create(name="Khalid Ali Co.")
        for customer in (ali, other):
            Quote.objects.create(customer_profile=customer)

        data = self.client.get(reverse("api_quote_list"), {"customer_id": ali.id}).json()

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["customer"]["name"], "Ali")
        nothing = self.client.get(reverse("api_quote_list"), {"customer_id": "abc"})
        self.assertEqual(nothing.json()["count"], 0)

    def test_pickers_say_how_many_matches_there_are(self):
        Coustomer.objects.bulk_create(Coustomer(name=f"Buyer {i:02}") for i in range(53))
        Product.objects.bulk_create(
            Product(name=f"Part {i:02}", cost_price=1, selling_price=2) for i in range(51)
        )
        for name, total in (
            ("api_quote_customer_selector", 53),
            ("api_quote_product_selector", 51),
        ):
            with self.subTest(name=name):
                data = self.client.get(reverse(name)).json()
                self.assertEqual(len(data["results"]), 50)
                self.assertEqual(data["total"], total)

    def test_product_searches_include_the_description(self):
        Product.objects.create(
            name="Valve", description="Brass, corrosion proof", cost_price=1, selling_price=2
        )
        for name in ("api_quote_product_selector", "api_product_list"):
            with self.subTest(name=name):
                data = self.client.get(reverse(name), {"search": "corrosion"}).json()
                self.assertEqual([p["name"] for p in data["results"]], ["Valve"])


def _png(name="logo.png"):
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class CompanyUpdateTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.media = Path(media.name)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)

        self.company = Company.objects.create(
            name="Northwind",
            email="office@northwind.example",
            terms="Pay within 30 days",
            add_no="77",
            is_active=True,
            logo=_png(),
        )
        self.url = reverse("api_company_detail", args=[self.company.id])
        self.logo = self.media / self.company.logo.name

    def _patch(self, data):
        response = self.client.patch(self.url, data, format="multipart")
        self.company.refresh_from_db()
        return response

    def test_partial_update_keeps_what_was_not_sent(self):
        self.assertEqual(self._patch({"city": "Jeddah"}).status_code, 200)
        self.assertEqual(self.company.city, "Jeddah")
        self.assertEqual(self.company.name, "Northwind")
        self.assertEqual(self.company.terms, "Pay within 30 days")
        self.assertEqual(self.company.add_no, "77")
        self.assertTrue(self.company.is_active)
        self.assertTrue(self.logo.is_file())

    def test_partial_json_update(self):
        response = self.client.patch(self.url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_active)
        self.assertEqual(self.company.email, "office@northwind.example")

    def test_removing_the_logo_deletes_the_file(self):
        response = self._patch({"logo-clear": "true"})
        self.assertIsNone(response.json()["logo"])
        self.assertFalse(self.logo.exists())

    def test_replacing_the_logo_deletes_the_old_file(self):
        self.assertEqual(self._patch({"logo": _png("new.png")}).status_code, 200)
        self.assertFalse(self.logo.exists())
        self.assertTrue((self.media / self.company.logo.name).is_file())

    def test_a_logo_another_company_uses_is_kept(self):
        Company.objects.create(name="Branch", logo=self.company.logo.name)
        self._patch({"logo-clear": "true"})
        self.assertTrue(self.logo.is_file())

    def test_a_refused_update_keeps_the_logo(self):
        response = self._patch({"logo-clear": "true", "website": "not a url"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("website", response.json())
        self.assertTrue(self.logo.is_file())

    def test_deleting_the_company_deletes_the_logo(self):
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertFalse(self.logo.exists())


class PhoneTests(SignedInTestCase):
    def test_formatted_international_numbers_fit(self):
        phone = "+966 (0) 55 123 4567 ext. 89"
        for name in ("api_customer_list", "api_company_list"):
            with self.subTest(name=name):
                response = self.client.post(
                    reverse(name), {"name": "Northwind", "phone": phone}, format="json"
                )
                self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Coustomer.objects.get().phone, phone)
        self.assertEqual(Company.objects.get().phone, phone)


class TaxTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.tax = Tax.objects.create(
            name="VAT", rate=Decimal("0.1500"), description="Standard", is_active=True
        )
        self.url = reverse("api_tax_detail", args=[self.tax.id])

    def test_partial_update_keeps_what_was_not_sent(self):
        response = self.client.patch(self.url, {"name": "Sales Tax"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.tax.refresh_from_db()
        self.assertEqual(self.tax.name, "Sales Tax")
        self.assertEqual(self.tax.rate, Decimal("0.1500"))
        self.assertEqual(self.tax.description, "Standard")
        self.assertTrue(self.tax.is_active)

    def test_tax_used_by_quotes_cannot_be_deleted(self):
        customer = Coustomer.objects.create(name="Acme")
        quote = Quote.objects.create(customer_profile=customer, tax_profile=self.tax)

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"],
            'Cannot delete tax profile "VAT" because it is used on 1 quote. '
            "Pause it instead to stop offering it on new quotes.",
        )
        quote.refresh_from_db()
        self.assertEqual(quote.tax_profile, self.tax)

    def test_unused_tax_is_deleted(self):
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertFalse(Tax.objects.exists())
