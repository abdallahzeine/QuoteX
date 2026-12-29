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
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from backend.models import (
    Company,
    Coustomer,
    Product,
    Quote,
    QuoteItem,
    RecoveryCode,
    RecoveryGuard,
    Tax,
)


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


class DuplicateQuoteTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.customer = Coustomer.objects.create(name="Acme", phone="0500000000")
        self.company = Company.objects.create(name="Seller")
        self.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        self.product = Product.objects.create(
            name="Pump", description="Old text", cost_price=Decimal("4"), selling_price=Decimal("9")
        )
        created = self.client.post(
            reverse("api_quote_list"),
            {
                "customer": self.customer.id,
                "company_profile": self.company.id,
                "tax_profile": self.tax.id,
                "items": [
                    {"product": self.product.id, "unit_price": "8.50", "cost_price": "3.25", "quantity": 4}
                ],
            },
            format="json",
        )
        self.quote = Quote.objects.get(id=created.json()["id"])
        # Locked by its delivery note, and the catalog has moved on since.
        self.client.post(reverse("api_quote_convert_to_delivery_note", args=[self.quote.id]))
        self.product.name = "Pump II"
        self.product.description = "New text"
        self.product.selling_price = Decimal("20")
        self.product.save()

    def copy(self):
        return self.client.get(reverse("api_quote_copy", args=[self.quote.id])).json()

    def test_a_locked_quote_can_be_copied_with_its_prices(self):
        copy = self.copy()
        self.assertEqual(copy["customer"]["id"], self.customer.id)
        self.assertEqual(copy["company_profile"], self.company.id)
        self.assertEqual(copy["tax_profile"], self.tax.id)
        self.assertIsNone(copy["company_note"])
        self.assertIsNone(copy["tax_note"])
        [line] = copy["items"]
        self.assertEqual((line["unit_price"], line["cost_price"], line["quantity"]), ("8.50", "3.25", 4))
        self.assertEqual((line["product"]["name"], line["product"]["description"]), ("Pump II", "New text"))
        # Looking is not saving.
        self.assertEqual(Quote.objects.count(), 1)

        saved = self.client.post(
            reverse("api_quote_list"),
            {
                "customer": self.customer.id,
                "company_profile": self.company.id,
                "tax_profile": self.tax.id,
                "items": [
                    {"product": self.product.id, "unit_price": "8.50", "cost_price": "3.25", "quantity": 4}
                ],
            },
            format="json",
        ).json()
        self.assertEqual(saved["items"][0]["product"]["name"], "Pump II")
        self.assertEqual(saved["items"][0]["product"]["description"], "New text")
        self.assertEqual(self.quote.items.get().product_name, "Pump")

    def test_a_paused_company_or_tax_is_left_to_the_user(self):
        self.company.is_active = False
        self.company.save()
        self.tax.is_active = False
        self.tax.save()
        copy = self.copy()
        self.assertIsNone(copy["company_profile"])
        self.assertIsNone(copy["tax_profile"])
        self.assertEqual(copy["company_note"], 'The company "Seller" is no longer active. Choose a company.')
        self.assertEqual(copy["tax_note"], 'The tax profile "VAT" is no longer active. Choose a tax profile.')


class ListSearchTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        company = Company.objects.create(name="Seller")
        pump = Product.objects.create(
            name="Water Pump", model_number="WP-200", cost_price=Decimal("4"), selling_price=Decimal("9")
        )
        hose = Product.objects.create(
            name="\u062e\u0631\u0637\u0648\u0645 Hose", model_number="H-1", cost_price=Decimal("1"), selling_price=Decimal("2")
        )
        self.quotes = []
        for name, phone in (("Acme Stores", "0500000001"), ("\u0645\u0624\u0633\u0633\u0629 \u0627\u0644\u0646\u0648\u0631", "0500000002")):
            customer = Coustomer.objects.create(name=name, phone=phone)
            quote = Quote.objects.create(customer_profile=customer, company_profile=company)
            # Two lines match "pump": the quote must still be listed once.
            for product in (pump, pump) if not self.quotes else (hose,):
                QuoteItem.objects.create(
                    quote=quote, product=product, unit_price=Decimal("9"), quantity=1,
                    total_price=Decimal("9"),
                )
            self.quotes.append(quote)
        self.notes = [
            self.client.post(reverse("api_quote_convert_to_delivery_note", args=[quote.id])).json()
            for quote in self.quotes
        ]
        # Renamed afterwards: the saved documents keep their own words.
        pump.name = "Booster"
        pump.save()

    def found(self, url_name, **params):
        body = self.client.get(reverse(url_name), params).json()
        self.assertEqual(body["count"], len(body["results"]))
        return [row["id"] for row in body["results"]]

    def assert_search(self, url_name, rows, expected):
        for text, which in expected.items():
            with self.subTest(url=url_name, search=text):
                self.assertEqual(
                    sorted(self.found(url_name, search=text)), sorted(rows[i] for i in which)
                )

    def test_quotes_are_found_by_number_customer_phone_and_line(self):
        first, second = (q.id for q in self.quotes)
        self.assert_search(
            "api_quote_list",
            [first, second],
            {
                f"#{first}": [0],
                f"  #{second} ": [1],
                "acme": [0],
                " \u0627\u0644\u0646\u0648\u0631 ": [1],
                "0500000002": [1],
                "050000": [0, 1],
                "pump": [0],
                "wp-2": [0],
                "\u062e\u0631\u0637\u0648\u0645": [1],
                "booster": [],
            },
        )
        self.assertEqual(self.found("api_quote_list", status="accepted"), [])
        self.client.post(reverse("api_quote_accept", args=[first]))
        self.assertEqual(self.found("api_quote_list", status="accepted"), [first])
        self.assertEqual(self.found("api_quote_list", status="active", search="050000"), [second])

    def test_delivery_notes_are_found_the_same_way(self):
        first, second = (n["id"] for n in self.notes)
        number = self.notes[1]["delivery_number"]
        sequence = int(number.rsplit("-", 1)[1])
        self.assert_search(
            "api_delivery_note_list",
            [first, second],
            {
                number: [1],
                number.lower(): [1],
                number[3:]: [1],
                f"DN-{sequence}": [1],
                f"#{self.quotes[0].id}": [0],
                "acme": [0],
                "0500000002": [1],
                "pump": [0],
                "wp-200": [0],
                "\u062e\u0631\u0637\u0648\u0645": [1],
                "booster": [],
            },
        )

    def test_a_longer_list_costs_no_more_queries(self):
        def queries(url_name):
            with CaptureQueriesContext(connection) as captured:
                self.found(url_name, search="050000")
            return len(captured)

        before = [queries("api_quote_list"), queries("api_delivery_note_list")]
        for quote in list(self.quotes):
            copy = Quote.objects.create(
                customer_profile=quote.customer_profile, company_profile=quote.company_profile
            )
            self.client.post(reverse("api_quote_convert_to_delivery_note", args=[copy.id]))
        self.assertEqual([queries("api_quote_list"), queries("api_delivery_note_list")], before)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PasswordAndRecoveryTests(TestCase):
    """Sign-in that lasts, changing the password, and the offline way back in."""

    FIRST, SECOND = "Orange-river-42", "Silver-cloud-77"

    def setUp(self):
        self.client = APIClient()
        created = self.client.post(
            reverse("api_setup"),
            {"username": "owner", "password": self.FIRST, "password_confirm": self.FIRST},
            format="json",
        )
        self.code = created.json()["recovery_code"]

    def sign_in(self, password=None, remember=True):
        client = APIClient()
        response = client.post(
            reverse("api_login"),
            {"username": "owner", "password": password or self.FIRST, "remember_me": remember},
            format="json",
        )
        return client, response

    def signed_in(self, client):
        return client.get(reverse("api_me")).status_code == 200

    def reset(self, code, username="owner", password=None):
        password = password or self.SECOND
        return APIClient().post(
            reverse("api_reset_password"),
            {
                "username": username,
                "recovery_code": code,
                "password": password,
                "password_confirm": password,
            },
            format="json",
        )

    def test_the_code_is_long_and_only_its_hash_is_kept(self):
        self.assertRegex(self.code, r"^([0-9A-HJKMNP-TV-Z]{5}-){4}[0-9A-HJKMNP-TV-Z]{5}$")
        stored = RecoveryCode.objects.get().code_hash
        self.assertNotIn(self.code, stored)
        self.assertNotIn(self.code.replace("-", ""), stored)

    def test_a_remembered_sign_in_lasts_a_year_from_each_opening(self):
        year = 60 * 60 * 24 * 365
        client, response = self.sign_in()
        self.assertEqual(response.cookies["sessionid"]["max-age"], year)
        opened = client.get(reverse("api_me"))
        self.assertEqual(opened.cookies["sessionid"]["max-age"], year)

        client, response = self.sign_in(remember=False)
        self.assertEqual(response.cookies["sessionid"]["max-age"], "")
        self.assertNotIn("sessionid", client.get(reverse("api_me")).cookies)

    def test_changing_the_password_keeps_this_session_and_ends_the_others(self):
        here, _ = self.sign_in()
        there, _ = self.sign_in()

        def change(current, new):
            return here.post(
                reverse("api_change_password"),
                {"current_password": current, "password": new, "password_confirm": new},
                format="json",
            )

        self.assertIn("current_password", change("wrong-one", self.SECOND).json())
        self.assertIn("password", change(self.FIRST, "123").json())
        self.assertEqual(change(self.FIRST, self.SECOND).status_code, 204)
        self.assertTrue(self.signed_in(here))
        self.assertFalse(self.signed_in(there))
        self.assertEqual(self.sign_in(self.SECOND)[1].status_code, 200)

    def test_a_new_code_needs_the_password_and_ends_the_old_one(self):
        client, _ = self.sign_in()
        url = reverse("api_recovery_code")
        self.assertEqual(client.get(url).json(), {"exists": True})
        self.assertEqual(client.post(url, {"current_password": "no"}, format="json").status_code, 400)
        newer = client.post(url, {"current_password": self.FIRST}, format="json").json()["recovery_code"]
        self.assertNotEqual(newer, self.code)
        self.assertEqual(self.reset(self.code).status_code, 400)
        self.assertEqual(self.reset(newer).status_code, 200)

        RecoveryCode.objects.all().delete()
        client, _ = self.sign_in(self.SECOND)
        self.assertEqual(client.get(url).json(), {"exists": False})

    def test_the_right_code_resets_once_and_hands_out_the_next(self):
        signed_in_before, _ = self.sign_in()
        # Typed by hand: small letters, spaces for dashes.
        response = self.reset("  " + self.code.lower().replace("-", " "))
        self.assertEqual(response.status_code, 200)
        next_code = response.json()["recovery_code"]
        self.assertNotEqual(next_code, self.code)
        self.assertFalse(self.signed_in(signed_in_before))
        self.assertEqual(self.sign_in(self.FIRST)[1].status_code, 400)
        self.assertEqual(self.sign_in(self.SECOND)[1].status_code, 200)

        self.assertEqual(self.reset(self.code, password=self.FIRST).status_code, 400)
        self.assertEqual(self.reset(next_code, password=self.FIRST).status_code, 200)

    def test_a_wrong_name_and_a_wrong_code_look_the_same_and_change_nothing(self):
        wrong_code = self.reset("00000-00000-00000-00000-00000")
        wrong_name = self.reset(self.code, username="someone")
        self.assertEqual(wrong_code.status_code, 400)
        self.assertEqual(wrong_name.status_code, 400)
        self.assertEqual(wrong_code.json(), wrong_name.json())
        self.assertEqual(self.sign_in(self.FIRST)[1].status_code, 200)

    def test_a_typing_mistake_is_told_without_using_a_guess(self):
        for _ in range(8):
            self.assertIn("password", self.reset(self.code, password="123").json())
        self.assertEqual(self.reset(self.code).status_code, 200)

    def test_five_wrong_tries_lock_even_the_right_code_for_a_while(self):
        for _ in range(5):
            self.assertEqual(self.reset("wrong").status_code, 400)
        locked = self.reset(self.code)
        self.assertEqual(locked.status_code, 429)
        self.assertIn("15 minutes", locked.json()["detail"])
        self.assertEqual(self.reset(self.code, username="someone").json(), locked.json())

        RecoveryGuard.objects.update(locked_until=datetime.now(timezone.utc))
        self.assertEqual(self.reset(self.code).status_code, 200)

    def test_resetting_needs_the_security_token(self):
        response = APIClient(enforce_csrf_checks=True).post(
            reverse("api_reset_password"), {"username": "owner"}, format="json"
        )
        self.assertEqual(response.status_code, 403)


class DiscountTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.customer = Coustomer.objects.create(name="Acme")
        self.company = Company.objects.create(name="Seller")
        self.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        self.product = Product.objects.create(
            name="Pump", cost_price=Decimal("4"), selling_price=Decimal("9")
        )

    def payload(self, lines, **discount):
        return {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": [
                {"product": self.product.id, "unit_price": price, "cost_price": cost, "quantity": qty}
                for price, cost, qty in lines
            ],
            **discount,
        }

    def create(self, lines, **discount):
        return self.client.post(reverse("api_quote_list"), self.payload(lines, **discount), format="json")

    def money(self, body, *keys):
        return tuple(body[key] for key in keys)

    TOTALS = ("subtotal", "discount_amount", "net_subtotal", "tax_amount", "total")

    def test_a_percentage_comes_off_before_tax_with_the_same_rounding(self):
        # 10% of 10.05 is 1.005, which rounds to the even halala.
        body = self.create([("10.05", "4", 1)], discount_type="percent", discount_value="10").json()
        self.assertEqual(self.money(body, *self.TOTALS), ("10.05", "1.00", "9.05", "1.36", "10.41"))
        self.assertEqual(self.money(body, "discount_type", "discount_value"), ("percent", "10.00"))
        quote = Quote.objects.get()
        self.assertEqual(quote.discount_amount, Decimal("1.00"))
        self.assertEqual(quote.total(), Decimal("10.4075"))

    def test_an_amount_comes_off_before_tax_and_out_of_the_profit(self):
        lines = [("10.00", "8.00", 1), ("20.00", "5.00", 1)]
        body = self.create(lines, discount_type="amount", discount_value="10").json()
        self.assertEqual(self.money(body, *self.TOTALS), ("30.00", "10.00", "20.00", "3.00", "23.00"))
        self.assertEqual(self.money(body, "total_cost", "total_profit"), ("13.00", "7.00"))
        self.assertAlmostEqual(body["profit_margin_percentage"], 700 / 13)
        # Each line carries its part; the parts add up to the discount.
        self.assertEqual([line["item_profit"] for line in body["items"]], ["-1.33", "8.33"])
        self.assertLess(body["items"][0]["item_profit_margin"], 0)

        listed = self.client.get(reverse("api_quote_list")).json()["results"][0]
        self.assertEqual(listed["total"], "23.00")
        profile = self.client.get(
            reverse("api_customer_profile", args=[self.customer.id])
        ).json()
        self.assertEqual(profile["stats"]["quotes"]["total"], "23.00")
        stats = self.client.get(reverse("api_company_stats", args=[self.company.id])).json()
        self.assertEqual(stats["quotes"], {"count": 1, "total": 20.0})
        copy = self.client.get(reverse("api_quote_copy", args=[body["id"]])).json()
        self.assertEqual(self.money(copy, "discount_type", "discount_value"), ("amount", "10.00"))

    def test_without_a_discount_the_totals_are_as_before(self):
        for discount in ({}, {"discount_type": "percent", "discount_value": "0"},
                         {"discount_type": "amount", "discount_value": ""}):
            body = self.create([("10.05", "4", 3)], **discount).json()
            self.assertEqual(
                self.money(body, *self.TOTALS), ("30.15", "0.00", "30.15", "4.52", "34.67")
            )
            self.assertEqual(body["discount_type"], "")

    def test_an_edit_replaces_the_discount(self):
        lines = [("100", "4", 1)]
        quote = self.create(lines, discount_type="amount", discount_value="100").json()
        self.assertEqual(quote["total"], "0.00")
        url = reverse("api_quote_detail", args=[quote["id"]])
        body = self.client.put(url, self.payload(lines), format="json").json()
        self.assertEqual(self.money(body, "discount_type", "total"), ("", "115.00"))

    def test_the_server_refuses_a_wrong_discount(self):
        for kind, value, message in (
            ("percent", "100.01", "cannot exceed 100"),
            ("percent", "-1", "cannot be negative"),
            ("percent", "1.005", "more than 2 decimal places"),
            ("amount", "10.01", "more than the subtotal, 10.00"),
            ("amount", "abc", "valid number"),
            ("half", "1", "Choose a percentage or an amount"),
        ):
            with self.subTest(kind=kind, value=value):
                response = self.create([("10", "4", 1)], discount_type=kind, discount_value=value)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.json()["discount"][0])
        self.assertFalse(Quote.objects.exists())


class ProductPickerTests(SignedInTestCase):
    def test_search_also_matches_the_manufacturer(self):
        Product.objects.create(name="Pump", manfacturer="Acme Works", cost_price=1, selling_price=2)
        Product.objects.create(name="Valve", cost_price=1, selling_price=2)
        found = self.client.get(reverse("api_quote_product_selector"), {"search": "acme"}).json()
        self.assertEqual([row["name"] for row in found["results"]], ["Pump"])


class NewQuoteDefaultsTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.customer = Coustomer.objects.create(name="Acme")

    def defaults(self):
        return self.client.get(reverse("api_quote_form_options")).json()["defaults"]

    def quote(self, **fields):
        return Quote.objects.create(customer_profile=self.customer, **fields)

    def assertDefaults(self, company, tax):
        self.assertEqual(
            self.defaults(),
            {
                "company_profile": company and company.id,
                "tax_profile": tax and tax.id,
            },
        )

    def test_a_first_quote_takes_the_only_active_company_and_tax(self):
        self.assertDefaults(None, None)
        company = Company.objects.create(name="Only Co")
        Company.objects.create(name="Old Co", is_active=False)
        tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        Tax.objects.create(name="Old VAT", rate=Decimal("0.05"), is_active=False)
        self.assertDefaults(company, tax)
        Tax.objects.create(name="Other", rate=Decimal("0.05"))
        self.assertDefaults(company, None)

    def test_the_last_quote_made_is_followed(self):
        first, second = (Company.objects.create(name=name) for name in ("A", "B"))
        vat, other = (
            Tax.objects.create(name=name, rate=Decimal("0.15")) for name in ("VAT", "Other")
        )
        self.quote(company_profile=first, tax_profile=vat, tax_rate=vat.rate)
        self.quote(company_profile=second, tax_profile=other, tax_rate=other.rate)
        self.assertDefaults(second, other)

        # Paused: nothing to follow, and two companies are left to choose from.
        second.is_active = False
        second.save()
        other.is_active = False
        other.save()
        self.assertDefaults(first, vat)
        Company.objects.create(name="C")
        self.assertDefaults(None, vat)

    def test_an_untaxed_last_quote_is_followed_by_no_tax(self):
        company = Company.objects.create(name="Only Co")
        Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        self.quote(company_profile=company)
        self.assertDefaults(company, None)


class TaxTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.tax = Tax.objects.create(
            name="VAT", rate=Decimal("0.1500"), description="Standard", is_active=True
        )
        self.url = reverse("api_tax_detail", args=[self.tax.id])

    def test_rates_are_typed_and_shown_as_percentages(self):
        self.assertEqual(self.client.get(reverse("api_tax_list")).json()["results"][0]["percentage"], 15)
        for typed, stored in (
            ("7.25", "0.0725"), ("14.5", "0.1450"), ("0.29", "0.0029"),
            ("15", "0.1500"), ("0", "0.0000"), ("100", "1.0000"),
        ):
            response = self.client.patch(self.url, {"percentage": typed}, format="json")
            self.assertEqual(response.status_code, 200, response.json())
            self.assertEqual(response.json()["percentage"], float(typed))
            self.assertNotIn("rate", response.json())
            self.tax.refresh_from_db()
            self.assertEqual(self.tax.rate, Decimal(stored), typed)

    def test_rates_outside_0_to_100_or_with_3_decimals_are_refused(self):
        for typed in ("-1", "100.01", "1.005", "", "abc"):
            created = self.client.post(
                reverse("api_tax_list"), {"name": "VAT 2", "percentage": typed}, format="json"
            )
            self.assertEqual(created.status_code, 400, typed)
            self.assertIn("percentage", created.json())
        self.assertEqual(Tax.objects.count(), 1)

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
