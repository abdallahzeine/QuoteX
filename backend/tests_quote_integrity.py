"""Regression tests for quote/delivery-note data integrity, locks, concurrency, and deletes."""

import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connections
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from backend.admin import DeliveryNoteAdmin, QuoteAdmin
from backend.models import (
    Company,
    Coustomer,
    DeliveryNote,
    DeliveryNoteItem,
    Product,
    Quote,
    QuoteItem,
    Tax,
)
from backend.services import legacy_import


class BaseQuoteIntegrityTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tester", password="secret123", is_staff=True, is_superuser=True
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.company = Company.objects.create(
            name="Northstar Supply",
            email="sales@northstar.example",
            phone="555-0100",
            tax_code="TAX-100",
            commercial_registration="CR-200",
            terms="Net 15 terms",
            street="Market St",
            building="12",
            area="Central",
            post_code="10001",
            add_no="44",
            country="Wonderland",
            city="Metropolis",
            short_address="NS1234",
            website="https://northstar.example",
            is_active=True,
        )
        self.customer = Coustomer.objects.create(name="Orion Corp", phone="555-0200")
        self.tax = Tax.objects.create(name="Standard VAT", rate=Decimal("0.1500"), is_active=True)
        self.product = Product.objects.create(
            name="Precision Valve",
            manfacturer="Vortex",
            model_number="PV-100",
            cost_price=Decimal("50.00"),
            selling_price=Decimal("100.00"),
        )

    def _create_quote_via_api(self, items=None, **overrides):
        payload = {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": items
            if items is not None
            else [
                {
                    "product": self.product.id,
                    "unit_price": "100.00",
                    "cost_price": "50.00",
                    "quantity": 2,
                }
            ],
        }
        payload.update(overrides)
        return self.client.post(reverse("api_quote_list"), payload, format="json")


class HugeAndBadNumbersTests(BaseQuoteIntegrityTestCase):
    """Item A: Reject huge/bad numbers and allow large valid grand totals."""

    def test_rejects_line_total_overflow(self):
        resp = self._create_quote_via_api(
            items=[
                {
                    "product": self.product.id,
                    "unit_price": "60000000.00",
                    "cost_price": "10.00",
                    "quantity": 2,
                }
            ]
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Item 1:", str(resp.json()["items"][0]))
        self.assertEqual(Quote.objects.count(), 0)

    def test_rejects_unit_price_cost_price_and_line_cost_overflow(self):
        bad_cases = [
            {"unit_price": "100000000.00", "cost_price": "10.00", "quantity": 1},
            {"unit_price": "10.00", "cost_price": "100000000.00", "quantity": 1},
            {"unit_price": "10.00", "cost_price": "60000000.00", "quantity": 2},
        ]
        for item in bad_cases:
            resp = self._create_quote_via_api(items=[{"product": self.product.id, **item}])
            self.assertEqual(resp.status_code, 400, item)
            self.assertIn("Item 1:", str(resp.json()["items"][0]))

    def test_rejects_non_finite_and_too_many_decimals(self):
        bad_prices = ["NaN", "Infinity", "-Infinity", "10.123", "1e-3"]
        for price in bad_prices:
            resp = self._create_quote_via_api(
                items=[
                    {
                        "product": self.product.id,
                        "unit_price": price,
                        "cost_price": "10.00",
                        "quantity": 1,
                    }
                ]
            )
            self.assertEqual(resp.status_code, 400, price)
            self.assertIn("Item 1:", str(resp.json()["items"][0]))

        for cost in ["NaN", "Infinity", "5.001"]:
            resp = self._create_quote_via_api(
                items=[
                    {
                        "product": self.product.id,
                        "unit_price": "10.00",
                        "cost_price": cost,
                        "quantity": 1,
                    }
                ]
            )
            self.assertEqual(resp.status_code, 400, cost)
            self.assertIn("Item 1:", str(resp.json()["items"][0]))

    def test_rejects_non_whole_and_over_limit_quantities(self):
        for qty in [1.9, "1.9", True, False, "1e3", "2.0", 2147483648, "99999999999999999999"]:
            resp = self._create_quote_via_api(
                items=[
                    {
                        "product": self.product.id,
                        "unit_price": "10.00",
                        "cost_price": "5.00",
                        "quantity": qty,
                    }
                ]
            )
            self.assertEqual(resp.status_code, 400, f"quantity={qty!r}")
            self.assertIn("Item 1:", str(resp.json()["items"][0]))

    def test_large_valid_grand_total_renders_in_list_detail_and_customer_profile(self):
        resp = self._create_quote_via_api(
            items=[
                {
                    "product": self.product.id,
                    "unit_price": "60000000.00",
                    "cost_price": "10.00",
                    "quantity": 1,
                },
                {
                    "product": self.product.id,
                    "unit_price": "60000000.00",
                    "cost_price": "10.00",
                    "quantity": 1,
                },
            ]
        )
        self.assertEqual(resp.status_code, 201, resp.json())
        quote_id = resp.json()["id"]
        # 120,000,000.00 * 1.15 = 138,000,000.00
        self.assertEqual(resp.json()["total"], "138000000.00")

        list_resp = self.client.get(reverse("api_quote_list"))
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()["results"][0]["total"], "138000000.00")

        detail_resp = self.client.get(reverse("api_quote_detail", args=[quote_id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["total"], "138000000.00")

        profile_resp = self.client.get(reverse("api_customer_profile", args=[self.customer.id]))
        self.assertEqual(profile_resp.status_code, 200)
        self.assertEqual(profile_resp.json()["stats"]["quotes"]["total"], "138000000.00")


class TaxAndDocumentSnapshotTests(BaseQuoteIntegrityTestCase):
    """Items B & C: Stored tax, customer, company, and product values on quotes & notes."""

    def test_tax_edit_pause_and_delete_do_not_change_saved_quote(self):
        resp = self._create_quote_via_api()
        self.assertEqual(resp.status_code, 201)
        quote_id = resp.json()["id"]
        original_total = resp.json()["total"]
        self.assertEqual(original_total, "230.00")
        self.assertEqual(resp.json()["tax_display_name"], "Standard VAT")
        self.assertEqual(resp.json()["effective_tax_rate"], "0.1500")

        # Edit live tax rate and name
        self.tax.name = "Luxury VAT"
        self.tax.rate = Decimal("0.2500")
        self.tax.save()

        detail = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
        self.assertEqual(detail["total"], "230.00")
        self.assertEqual(detail["tax_amount"], "30.00")
        self.assertEqual(detail["effective_tax_rate"], "0.1500")
        self.assertEqual(detail["tax_display_name"], "Standard VAT")
        self.assertEqual(detail["tax_profile"]["rate"], "0.1500")
        self.assertEqual(detail["tax_profile"]["name"], "Standard VAT")

        # Pause tax
        self.tax.is_active = False
        self.tax.save()
        detail = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
        self.assertEqual(detail["total"], "230.00")
        self.assertEqual(detail["tax_display_name"], "Standard VAT")

        # Delete tax directly (tax_profile becomes NULL)
        self.tax.delete()
        detail = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
        self.assertEqual(detail["total"], "230.00")
        self.assertEqual(detail["effective_tax_rate"], "0.1500")
        self.assertEqual(detail["tax_display_name"], "Standard VAT")
        self.assertIsNone(detail["tax_profile"])

    def test_renaming_customer_company_and_product_does_not_change_quote_or_note(self):
        q_resp = self._create_quote_via_api()
        self.assertEqual(q_resp.status_code, 201)
        quote_before = q_resp.json()
        quote_id = quote_before["id"]

        dn_resp = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]),
            {},
            format="json",
        )
        self.assertEqual(dn_resp.status_code, 201)
        note_before = dn_resp.json()
        note_id = note_before["id"]

        # Verify full stored company text fields are present on quote and delivery note
        for doc in (quote_before, note_before):
            self.assertEqual(doc["company"]["name"], "Northstar Supply")
            self.assertEqual(doc["company"]["commercial_registration"], "CR-200")
            self.assertEqual(doc["company"]["website"], "https://northstar.example")
            self.assertEqual(doc["company"]["terms"], "Net 15 terms")
            self.assertEqual(doc["company"]["street"], "Market St")
            self.assertEqual(doc["company"]["short_address"], "NS1234")

        # Rename everything live
        self.customer.name = "Renamed Customer"
        self.customer.phone = "999-9999"
        self.customer.save()

        self.company.name = "Renamed Seller"
        self.company.city = "Gotham"
        self.company.tax_code = "NEW-TAX"
        self.company.commercial_registration = "NEW-CR"
        self.company.website = "https://renamed.example"
        self.company.terms = "New terms"
        self.company.save()

        self.product.name = "Renamed Product"
        self.product.model_number = "NEW-999"
        self.product.manfacturer = "NewMaker"
        self.product.save()

        self.tax.name = "Renamed Tax"
        self.tax.rate = Decimal("0.2000")
        self.tax.save()

        quote_after = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
        note_after = self.client.get(reverse("api_delivery_note_detail", args=[note_id])).json()

        # Quote detail (ignoring delivery_notes list which was added after creation)
        quote_before_cmp = {k: v for k, v in quote_before.items() if k != "delivery_notes"}
        quote_after_cmp = {k: v for k, v in quote_after.items() if k != "delivery_notes"}
        self.assertEqual(quote_after_cmp, quote_before_cmp)
        self.assertEqual(note_after, note_before)

        # Lists filter by customer_id and still display stored customer name
        q_list = self.client.get(
            reverse("api_quote_list"), {"customer_id": self.customer.id}
        ).json()
        self.assertEqual(q_list["count"], 1)
        self.assertEqual(q_list["results"][0]["customer"]["name"], "Orion Corp")
        self.assertNotIn("customer", q_list)

        dn_list = self.client.get(
            reverse("api_delivery_note_list"), {"customer_id": self.customer.id}
        ).json()
        self.assertEqual(dn_list["count"], 1)
        self.assertEqual(dn_list["results"][0]["customer"]["name"], "Orion Corp")
        self.assertNotIn("customer", dn_list)

    def test_delivery_note_list_filters_by_customer_id_not_name_substring(self):
        ali = Coustomer.objects.create(name="Ali")
        other = Coustomer.objects.create(name="Khalid Ali Co.")
        q1 = self._create_quote_via_api(customer=ali.id).json()["id"]
        q2 = self._create_quote_via_api(customer=other.id).json()["id"]
        self.assertEqual(
            self.client.post(
                reverse("api_quote_convert_to_delivery_note", args=[q1]), {}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                reverse("api_quote_convert_to_delivery_note", args=[q2]), {}, format="json"
            ).status_code,
            201,
        )
        data = self.client.get(
            reverse("api_delivery_note_list"), {"customer_id": ali.id}
        ).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["customer"]["name"], "Ali")
        bad = self.client.get(
            reverse("api_delivery_note_list"), {"customer_id": "abc"}
        ).json()
        self.assertEqual(bad["count"], 0)

    def test_document_counter_uses_local_year_around_new_year(self):
        # 2026-12-31 22:30 UTC is 2027-01-01 01:30 in Asia/Riyadh and 2026-12-31 17:30 in New York.
        eve_utc = datetime(2026, 12, 31, 22, 30, tzinfo=dt_timezone.utc)
        q_east = self._create_quote_via_api().json()["id"]
        q_west = self._create_quote_via_api().json()["id"]

        with patch("django.utils.timezone.now", return_value=eve_utc):
            r_east = self.client.post(
                reverse("api_quote_convert_to_delivery_note", args=[q_east]),
                {},
                format="json",
                HTTP_X_TIME_ZONE="Asia/Riyadh",
            )
            r_west = self.client.post(
                reverse("api_quote_convert_to_delivery_note", args=[q_west]),
                {},
                format="json",
                HTTP_X_TIME_ZONE="America/New_York",
            )

        self.assertEqual(r_east.status_code, 201)
        self.assertEqual(r_west.status_code, 201)
        self.assertEqual(r_east.json()["delivery_number"], "DN-2027-0001")
        self.assertEqual(r_west.json()["delivery_number"], "DN-2026-0001")

    def test_late_evening_quote_and_note_date_filter_and_iso_timestamps(self):
        late_utc = datetime(2026, 3, 10, 22, 30, tzinfo=dt_timezone.utc)
        quote_id = self._create_quote_via_api().json()["id"]
        Quote.objects.filter(pk=quote_id).update(quote_date=late_utc, created_at=late_utc)
        note_id = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]), {}, format="json"
        ).json()["id"]
        DeliveryNote.objects.filter(pk=note_id).update(created_at=late_utc)

        q_riyadh_11 = self.client.get(
            reverse("api_quote_list"),
            {"date_from": "2026-03-11", "date_to": "2026-03-11"},
            HTTP_X_TIME_ZONE="Asia/Riyadh",
        ).json()
        q_riyadh_10 = self.client.get(
            reverse("api_quote_list"),
            {"date_from": "2026-03-10", "date_to": "2026-03-10"},
            HTTP_X_TIME_ZONE="Asia/Riyadh",
        ).json()
        self.assertEqual(q_riyadh_11["count"], 1)
        self.assertEqual(q_riyadh_10["count"], 0)
        self.assertEqual(q_riyadh_11["results"][0]["quote_date"], "2026-03-10T22:30:00+00:00")

        dn_riyadh_11 = self.client.get(
            reverse("api_delivery_note_list"),
            {"date_from": "2026-03-11", "date_to": "2026-03-11"},
            HTTP_X_TIME_ZONE="Asia/Riyadh",
        ).json()
        self.assertEqual(dn_riyadh_11["count"], 1)
        self.assertEqual(dn_riyadh_11["results"][0]["created_at"], "2026-03-10T22:30:00+00:00")

    def test_saving_unlocked_quote_refreshes_names_and_rate(self):
        q_resp = self._create_quote_via_api()
        quote_id = q_resp.json()["id"]
        updated_at = q_resp.json()["updated_at"]

        self.customer.name = "Orion Updated"
        self.customer.save()
        self.company.name = "Northstar Updated"
        self.company.save()
        self.product.name = "Valve V2"
        self.product.save()
        self.tax.rate = Decimal("0.1600")
        self.tax.save()

        put_resp = self.client.put(
            reverse("api_quote_detail", args=[quote_id]),
            {
                "customer": self.customer.id,
                "company_profile": self.company.id,
                "tax_profile": self.tax.id,
                "updated_at": updated_at,
                "items": [
                    {
                        "product": self.product.id,
                        "unit_price": "100.00",
                        "cost_price": "50.00",
                        "quantity": 2,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(put_resp.status_code, 200, put_resp.json())
        data = put_resp.json()
        self.assertEqual(data["customer"]["name"], "Orion Updated")
        self.assertEqual(data["company"]["name"], "Northstar Updated")
        self.assertEqual(data["items"][0]["product"]["name"], "Valve V2")
        self.assertEqual(data["effective_tax_rate"], "0.1600")
        self.assertEqual(data["total"], "232.00")

    def test_company_logo_stays_live_while_company_text_is_frozen(self):
        with TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                q_resp = self._create_quote_via_api()
                quote_id = q_resp.json()["id"]
                self.assertIsNone(q_resp.json()["company"]["logo"])

                gif = (
                    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00"
                    b"\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00"
                    b"\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
                )
                self.company.name = "Changed Co"
                self.company.logo = SimpleUploadedFile("logo.gif", gif, content_type="image/gif")
                self.company.save()

                detail = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
                self.assertEqual(detail["company"]["name"], "Northstar Supply")
                self.assertTrue(detail["company"]["logo"].endswith(".gif"))

    def test_companyless_quote_works(self):
        resp = self._create_quote_via_api(company_profile=None)
        self.assertEqual(resp.status_code, 201)
        self.assertIsNone(resp.json()["company"])
        dn_resp = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[resp.json()["id"]]),
            {},
            format="json",
        )
        self.assertEqual(dn_resp.status_code, 201)
        self.assertIsNone(dn_resp.json()["company"])


class QuoteLockAndDeliveryNoteRulesTests(BaseQuoteIntegrityTestCase):
    """Items D & E: Lock quote after delivery note, one note per quote, no delete delivered."""

    def test_quote_list_marks_locked_quotes(self):
        free_id = self._create_quote_via_api().json()["id"]
        locked_id = self._create_quote_via_api().json()["id"]
        self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[locked_id]), {}, format="json"
        )
        results = self.client.get(reverse("api_quote_list")).json()["results"]
        self.assertEqual({q["id"]: q["locked"] for q in results}, {free_id: False, locked_id: True})

    def test_quote_with_delivery_note_is_locked_until_note_deleted_and_accept_allowed(self):
        quote_id = self._create_quote_via_api().json()["id"]
        note_id = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]), {}, format="json"
        ).json()["id"]

        payload = {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": [
                {
                    "product": self.product.id,
                    "unit_price": "120.00",
                    "cost_price": "50.00",
                    "quantity": 1,
                }
            ],
        }
        put_resp = self.client.put(reverse("api_quote_detail", args=[quote_id]), payload, format="json")
        self.assertEqual(put_resp.status_code, 400)
        self.assertIn("delivery note", put_resp.json()["detail"].lower())

        patch_resp = self.client.patch(
            reverse("api_quote_detail", args=[quote_id]), payload, format="json"
        )
        self.assertEqual(patch_resp.status_code, 400)

        # Accept / unaccept remain allowed while locked
        self.assertEqual(
            self.client.post(reverse("api_quote_accept", args=[quote_id])).status_code, 200
        )
        self.assertEqual(
            self.client.post(reverse("api_quote_unaccept", args=[quote_id])).status_code, 200
        )

        # Delete note -> unlocked
        self.assertEqual(
            self.client.post(reverse("api_delivery_note_revert", args=[note_id])).status_code, 204
        )
        unlocked_put = self.client.put(
            reverse("api_quote_detail", args=[quote_id]), payload, format="json"
        )
        self.assertEqual(unlocked_put.status_code, 200)

    def test_convert_refuses_second_delivery_note_and_returns_existing(self):
        quote_id = self._create_quote_via_api().json()["id"]
        first = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]), {}, format="json"
        )
        self.assertEqual(first.status_code, 201)
        first_data = first.json()

        second = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]), {}, format="json"
        )
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()["delivery_note"]["id"], first_data["id"])
        self.assertEqual(
            second.json()["delivery_note"]["delivery_number"], first_data["delivery_number"]
        )
        self.assertEqual(DeliveryNote.objects.filter(quote_id=quote_id).count(), 1)

    def test_preexisting_two_pending_notes_both_work_and_are_deletable(self):
        quote_id = self._create_quote_via_api().json()["id"]
        quote = Quote.objects.get(id=quote_id)
        n1 = DeliveryNote.objects.create(delivery_number="DN-2026-0001", quote=quote)
        n2 = DeliveryNote.objects.create(delivery_number="DN-2026-0002", quote=quote)

        detail = self.client.get(reverse("api_quote_detail", args=[quote_id])).json()
        self.assertEqual(len(detail["delivery_notes"]), 2)
        self.assertEqual(
            self.client.post(reverse("api_delivery_note_revert", args=[n1.id])).status_code, 204
        )
        self.assertEqual(
            self.client.post(reverse("api_delivery_note_revert", args=[n2.id])).status_code, 204
        )
        self.assertEqual(DeliveryNote.objects.filter(quote_id=quote_id).count(), 0)

    def test_cannot_delete_delivered_note_until_marked_pending(self):
        quote_id = self._create_quote_via_api().json()["id"]
        note_id = self.client.post(
            reverse("api_quote_convert_to_delivery_note", args=[quote_id]), {}, format="json"
        ).json()["id"]

        self.assertEqual(
            self.client.post(
                reverse("api_delivery_note_deliver", args=[note_id]),
                {"received_by": "Sam"},
                format="json",
            ).status_code,
            200,
        )
        refused = self.client.post(reverse("api_delivery_note_revert", args=[note_id]))
        self.assertEqual(refused.status_code, 400)
        self.assertIn("pending", refused.json()["detail"].lower())
        self.assertTrue(DeliveryNote.objects.filter(id=note_id).exists())

        self.assertEqual(
            self.client.post(reverse("api_delivery_note_undeliver", args=[note_id])).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(reverse("api_delivery_note_revert", args=[note_id])).status_code,
            204,
        )


class PausedTaxAndInactiveCompanyTests(BaseQuoteIntegrityTestCase):
    """Item F: Allow unchanged paused tax / inactive company; refuse picking newly."""

    def test_unchanged_paused_tax_and_inactive_company_allowed_and_keep_stored_values(self):
        q_resp = self._create_quote_via_api()
        quote_id = q_resp.json()["id"]

        # Pause tax & change its rate/name; deactivate company & rename it
        self.tax.is_active = False
        self.tax.name = "Changed Paused VAT"
        self.tax.rate = Decimal("0.2200")
        self.tax.save()

        self.company.is_active = False
        self.company.name = "Changed Inactive Co"
        self.company.save()

        put_resp = self.client.put(
            reverse("api_quote_detail", args=[quote_id]),
            {
                "customer": self.customer.id,
                "company_profile": self.company.id,
                "tax_profile": self.tax.id,
                "items": [
                    {
                        "product": self.product.id,
                        "unit_price": "150.00",
                        "cost_price": "50.00",
                        "quantity": 1,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(put_resp.status_code, 200, put_resp.json())
        data = put_resp.json()
        # Stored tax rate/name and stored company details are preserved
        self.assertEqual(data["effective_tax_rate"], "0.1500")
        self.assertEqual(data["tax_display_name"], "Standard VAT")
        self.assertEqual(data["company"]["name"], "Northstar Supply")
        self.assertEqual(data["total"], "172.50")

    def test_picking_inactive_company_or_paused_tax_newly_is_refused(self):
        inactive_co = Company.objects.create(name="Dormant Co", is_active=False)
        paused_tax = Tax.objects.create(name="Old Tax", rate=Decimal("0.0500"), is_active=False)

        # On create
        self.assertEqual(
            self._create_quote_via_api(company_profile=inactive_co.id).status_code, 400
        )
        self.assertEqual(
            self._create_quote_via_api(tax_profile=paused_tax.id).status_code, 400
        )

        # On edit (switching from active to a different inactive one)
        quote_id = self._create_quote_via_api().json()["id"]
        base_payload = {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": [
                {
                    "product": self.product.id,
                    "unit_price": "100.00",
                    "cost_price": "50.00",
                    "quantity": 1,
                }
            ],
        }
        r1 = self.client.put(
            reverse("api_quote_detail", args=[quote_id]),
            {**base_payload, "company_profile": inactive_co.id},
            format="json",
        )
        self.assertEqual(r1.status_code, 400)
        r2 = self.client.put(
            reverse("api_quote_detail", args=[quote_id]),
            {**base_payload, "tax_profile": paused_tax.id},
            format="json",
        )
        self.assertEqual(r2.status_code, 400)


class ProductDeleteAndBulkDeleteTests(BaseQuoteIntegrityTestCase):
    """Item G: Product used only on delivery note, nonexistent ids, huge ids."""

    def _make_dn_only_product(self):
        dn_product = Product.objects.create(
            name="Delivered Only Part",
            cost_price=Decimal("5.00"),
            selling_price=Decimal("10.00"),
        )
        quote = Quote.objects.create(customer_profile=self.customer, company_profile=self.company)
        note = DeliveryNote.objects.create(delivery_number="DN-2026-0099", quote=quote)
        DeliveryNoteItem.objects.create(delivery_note=note, product=dn_product, quantity=1)
        return dn_product

    def test_single_delete_product_used_only_on_delivery_note_returns_400(self):
        dn_product = self._make_dn_only_product()
        resp = self.client.delete(reverse("api_product_detail", args=[dn_product.id]))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("delivery note", resp.json()["detail"].lower())
        self.assertTrue(Product.objects.filter(id=dn_product.id).exists())

    def test_bulk_delete_product_used_only_on_delivery_note_returns_400(self):
        dn_product = self._make_dn_only_product()
        resp = self.client.post(
            reverse("api_product_bulk_delete"), {"ids": [dn_product.id]}, format="json"
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("detail", resp.json())
        self.assertTrue(Product.objects.filter(id=dn_product.id).exists())

    def test_bulk_delete_mixed_nonexistent_and_huge_ids(self):
        dn_product = self._make_dn_only_product()
        free = Product.objects.create(
            name="Free Part", cost_price=Decimal("1.00"), selling_price=Decimal("2.00")
        )
        huge_id = 10**30

        resp = self.client.post(
            reverse("api_product_bulk_delete"),
            {"ids": [free.id, free.id, dn_product.id, 999999, huge_id]},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.json())
        self.assertEqual(resp.json(), {"deleted": 1, "blocked": 1})
        self.assertFalse(Product.objects.filter(id=free.id).exists())
        self.assertTrue(Product.objects.filter(id=dn_product.id).exists())

        # Only nonexistent & huge ids -> deleted must be 0, no 500
        resp2 = self.client.post(
            reverse("api_product_bulk_delete"),
            {"ids": [999999, huge_id]},
            format="json",
        )
        self.assertEqual(resp2.status_code, 200, resp2.json())
        self.assertEqual(resp2.json(), {"deleted": 0, "blocked": 0})

    def test_huge_id_on_single_product_and_customer_returns_404(self):
        huge_id = 10**30
        self.assertEqual(
            self.client.delete(f"/api/products/{huge_id}/").status_code, 404
        )
        self.assertEqual(
            self.client.delete(f"/api/customers/{huge_id}/").status_code, 404
        )


class OptimisticConcurrencyAdminAndErrorHandlingTests(BaseQuoteIntegrityTestCase):
    """Item H (backend), Django admin view-only, and legacy import snapshots."""

    def test_stale_updated_at_refused_on_quote_save(self):
        created = self._create_quote_via_api().json()
        quote_id = created["id"]
        t0 = created["updated_at"]
        self.assertIsNotNone(t0)

        payload = {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "updated_at": t0,
            "items": [
                {
                    "product": self.product.id,
                    "unit_price": "110.00",
                    "cost_price": "50.00",
                    "quantity": 2,
                }
            ],
        }
        first = self.client.put(reverse("api_quote_detail", args=[quote_id]), payload, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertNotEqual(first.json()["updated_at"], t0)

        # Second save with stale t0 must be refused
        stale = self.client.put(reverse("api_quote_detail", args=[quote_id]), payload, format="json")
        self.assertEqual(stale.status_code, 409)
        self.assertIn("modified", stale.json()["detail"].lower())

    def test_unexpected_exception_not_swallowed_as_400(self):
        with patch("backend.views.api_quote_views.Quote.objects.create", side_effect=RuntimeError("internal secret")):
            with self.assertRaises(RuntimeError):
                self._create_quote_via_api()

    def test_admin_quotes_and_delivery_notes_are_view_only(self):
        site = AdminSite()
        req = RequestFactory().get("/admin/")
        req.user = self.user

        quote_admin = QuoteAdmin(Quote, site)
        dn_admin = DeliveryNoteAdmin(DeliveryNote, site)

        self.assertFalse(quote_admin.has_add_permission(req))
        self.assertFalse(quote_admin.has_change_permission(req))
        self.assertFalse(quote_admin.has_delete_permission(req))

        self.assertFalse(dn_admin.has_add_permission(req))
        self.assertFalse(dn_admin.has_change_permission(req))
        self.assertFalse(dn_admin.has_delete_permission(req))

    def test_legacy_import_populates_snapshots_and_preserves_totals(self):
        schema = """
        CREATE TABLE backend_company (
            id INTEGER PRIMARY KEY, name, email, phone, tax_code, commercial_registration,
            street, building, area, post_code, add_no, country, city, short_address,
            website, logo, is_active, created_at, updated_at, terms);
        CREATE TABLE backend_tax (
            id INTEGER PRIMARY KEY, name, rate, description, is_active, created_at, updated_at);
        CREATE TABLE backend_product (
            id INTEGER PRIMARY KEY, name, description, manfacturer, model_number,
            cost_price, selling_price, product_type);
        CREATE TABLE backend_coustomer (id INTEGER PRIMARY KEY, name, phone);
        CREATE TABLE backend_quote (
            id INTEGER PRIMARY KEY, created_at, quote_date, customer_profile_id, tax_rate,
            tax_profile_id, company_profile_id);
        CREATE TABLE backend_quoteitem (
            id INTEGER PRIMARY KEY, unit_price, quantity, total_price, product_id, quote_id);

        INSERT INTO backend_company VALUES (
            1, 'Legacy Co', 'l@example.com', '123', 'TX1', 'CR1',
            'Main', '5', 'West', '99999', '9', 'Land', 'City', 'LC1',
            'https://legacy.example', '', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00', 'Legacy terms');
        INSERT INTO backend_tax VALUES (
            1, 'VAT 15', 0.15, '', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00');
        INSERT INTO backend_tax VALUES (
            2, 'Paused Tax', 0.20, '', 0, '2026-01-01 00:00:00', '2026-01-01 00:00:00');
        INSERT INTO backend_product VALUES (1, 'Pump', '', 'MakerA', 'P-1', 10, 50, '');
        INSERT INTO backend_coustomer VALUES (1, 'Legacy Client', '777');
        INSERT INTO backend_quote VALUES (
            1, '2026-01-01 00:00:00', '2026-01-01 00:00:00', 1, 0.10, 1, 1);
        INSERT INTO backend_quote VALUES (
            2, '2026-01-02 00:00:00', '2026-01-02 00:00:00', 1, 0.05, 2, NULL);
        INSERT INTO backend_quoteitem VALUES (1, 50, 2, 100, 1, 1);
        INSERT INTO backend_quoteitem VALUES (2, 50, 2, 100, 1, 2);
        """
        with TemporaryDirectory() as folder:
            old_db = Path(folder, "old.sqlite3")
            with closing(sqlite3.connect(old_db)) as con:
                con.executescript(schema)

            # Safe mode refuses when data already exists
            refused = legacy_import.run_import(old_db, mode="refuse")
            self.assertTrue(refused["refused"])

            # Replace mode succeeds and fills snapshots
            res = legacy_import.run_import(old_db, mode="replace")
            self.assertTrue(res["ok"], res)

            q1 = Quote.objects.get(id=1)
            self.assertEqual(q1.customer_name, "Legacy Client")
            self.assertEqual(q1.customer_phone, "777")
            self.assertEqual(q1.company_snapshot["name"], "Legacy Co")
            self.assertEqual(q1.company_snapshot["terms"], "Legacy terms")
            # Active tax's rate (0.15) was effective in legacy DB
            self.assertEqual(q1.tax_rate, Decimal("0.1500"))
            self.assertEqual(q1.tax_name, "VAT 15")
            self.assertEqual(q1.total(), Decimal("115.00"))
            it1 = q1.items.get()
            self.assertEqual(it1.product_name, "Pump")
            self.assertEqual(it1.product_model_number, "P-1")
            self.assertEqual(it1.product_manufacturer, "MakerA")

            q2 = Quote.objects.get(id=2)
            self.assertIsNone(q2.company_snapshot)
            # Paused tax fell back to stored quote.tax_rate (0.05) in legacy DB
            self.assertEqual(q2.tax_rate, Decimal("0.0500"))
            self.assertEqual(q2.tax_name, "")
            self.assertEqual(q2.total(), Decimal("105.00"))


class ConcurrentSqliteFileTests(TransactionTestCase):
    """Item E: Prove concurrent conversions and writes on a real file SQLite DB."""

    def test_concurrent_conversions_create_exactly_one_note_without_lock_errors(self):
        from django.conf import settings as django_settings

        # Verify main/settings.py itself configures IMMEDIATE mode and a timeout.
        db_opts = django_settings.DATABASES["default"].get("OPTIONS") or {}
        self.assertEqual(db_opts.get("transaction_mode"), "IMMEDIATE")
        self.assertGreaterEqual(db_opts.get("timeout", 0), 10)

        with TemporaryDirectory() as folder:
            db_path = Path(folder) / "concurrent_test.sqlite3"
            default_conn = connections["default"]
            orig_handler_cfg = dict(connections.settings["default"])
            orig_wrapper_cfg = dict(default_conn.settings_dict)
            orig_raw_connection = default_conn.connection
            try:
                new_cfg = {
                    **orig_handler_cfg,
                    "NAME": str(db_path),
                    "OPTIONS": dict(db_opts),
                }
                connections.settings["default"] = new_cfg
                default_conn.settings_dict.clear()
                default_conn.settings_dict.update(new_cfg)
                # Detach Django's in-memory test connection without closing it,
                # so migrate and ORM queries actually open the real temp file DB.
                default_conn.connection = None
                call_command("migrate", verbosity=0)

                user = User.objects.create_user(username="conc", password="secret123")
                company = Company.objects.create(name="Conc Co")
                customer = Coustomer.objects.create(name="Conc Client")
                product = Product.objects.create(
                    name="Bolt", cost_price=Decimal("1.00"), selling_price=Decimal("2.00")
                )
                quote = Quote.objects.create(
                    customer_profile=customer, company_profile=company
                )
                QuoteItem.objects.create(
                    quote=quote,
                    product=product,
                    unit_price=Decimal("2.00"),
                    cost_price=Decimal("1.00"),
                    quantity=3,
                    total_price=Decimal("6.00"),
                )
                default_conn.close()

                # Two simultaneous conversions of the same quote
                barrier = threading.Barrier(2)
                statuses = []
                errors = []

                def convert_worker():
                    try:
                        client = APIClient()
                        client.force_authenticate(user=user)
                        barrier.wait(timeout=5)
                        resp = client.post(
                            reverse("api_quote_convert_to_delivery_note", args=[quote.id]),
                            {},
                            format="json",
                        )
                        statuses.append((resp.status_code, resp.json()))
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        connections.close_all()

                threads = [threading.Thread(target=convert_worker) for _ in range(2)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=15)

                self.assertEqual(errors, [])
                self.assertEqual(sorted(s for s, _ in statuses), [201, 409])
                self.assertEqual(DeliveryNote.objects.filter(quote_id=quote.id).count(), 1)
                created_note = DeliveryNote.objects.get(quote_id=quote.id)
                conflict_payload = next(body for code, body in statuses if code == 409)
                self.assertEqual(conflict_payload["delivery_note"]["id"], created_note.id)
                self.assertEqual(
                    conflict_payload["delivery_note"]["delivery_number"],
                    created_note.delivery_number,
                )

                # Simultaneous quote creations from 4 threads -> zero database is locked errors
                write_barrier = threading.Barrier(4)
                write_statuses = []
                write_errors = []

                def create_worker(idx):
                    try:
                        client = APIClient()
                        client.force_authenticate(user=user)
                        write_barrier.wait(timeout=5)
                        resp = client.post(
                            reverse("api_quote_list"),
                            {
                                "customer": customer.id,
                                "company_profile": company.id,
                                "items": [
                                    {
                                        "product": product.id,
                                        "unit_price": f"{idx + 1}.00",
                                        "cost_price": "1.00",
                                        "quantity": 1,
                                    }
                                ],
                            },
                            format="json",
                        )
                        write_statuses.append(resp.status_code)
                    except Exception as exc:
                        write_errors.append(exc)
                    finally:
                        connections.close_all()

                w_threads = [threading.Thread(target=create_worker, args=(i,)) for i in range(4)]
                for t in w_threads:
                    t.start()
                for t in w_threads:
                    t.join(timeout=15)

                self.assertEqual(write_errors, [])
                self.assertEqual(write_statuses, [201, 201, 201, 201])
            finally:
                default_conn.close()
                connections.settings["default"] = orig_handler_cfg
                default_conn.settings_dict.clear()
                default_conn.settings_dict.update(orig_wrapper_cfg)
                default_conn.connection = orig_raw_connection
