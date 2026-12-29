"""Quote status and the delivery notes made from quotes."""

from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import (
    Company,
    Coustomer,
    DeliveryNote,
    DocumentCounter,
    Product,
    Quote,
    QuoteItem,
    Tax,
)


class QuoteDocumentTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="dave", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.company = Company.objects.create(name="Seller Co")
        self.customer = Coustomer.objects.create(name="Acme", phone="555-1")
        self.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"), is_active=True)
        self.product = Product.objects.create(
            name="Widget",
            manfacturer="ACME",
            model_number="W-1",
            cost_price=Decimal("10.00"),
            selling_price=Decimal("20.00"),
        )

    def _make_quote(self, customer=None):
        quote = Quote.objects.create(
            customer_profile=customer or self.customer,
            company_profile=self.company,
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=Decimal("20.00"),
            cost_price=self.product.cost_price,
            quantity=2,
            total_price=Decimal("40.00"),
        )
        return quote

    def _post(self, name, pk, data=None):
        return self.client.post(reverse(name, args=[pk]), data or {}, format="json")

    def _make_note(self, quote=None):
        quote = quote or self._make_quote()
        response = self._post("api_quote_convert_to_delivery_note", quote.id)
        self.assertEqual(response.status_code, 201, response.json())
        return response.json()


class QuoteStatusTests(QuoteDocumentTestCase):
    def test_accept_and_unaccept_keep_their_urls(self):
        quote = self._make_quote()
        self.assertEqual(
            reverse("api_quote_accept", args=[quote.id]), f"/api/quotes/{quote.id}/accept/"
        )
        self.assertEqual(
            reverse("api_quote_unaccept", args=[quote.id]),
            f"/api/quotes/{quote.id}/unaccept/",
        )

        for name, expected in [
            ("api_quote_accept", "accepted"),
            ("api_quote_accept", "accepted"),
            ("api_quote_unaccept", "active"),
            ("api_quote_unaccept", "active"),
        ]:
            response = self._post(name, quote.id)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], expected)
            quote.refresh_from_db()
            self.assertEqual(quote.status, expected)

    def test_unknown_quote_is_404(self):
        self.assertEqual(self._post("api_quote_accept", 999).status_code, 404)


class DeliveryNoteTests(QuoteDocumentTestCase):
    def test_create_from_quote(self):
        quote = self._make_quote()
        data = self._make_note(quote)

        self.assertRegex(data["delivery_number"], r"^DN-\d{4}-0001$")
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["quote"], {"id": quote.id})
        self.assertEqual(data["customer"]["name"], "Acme")
        self.assertEqual(data["company"]["name"], "Seller Co")
        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["product"]["id"], self.product.id)
        self.assertEqual(item["quantity"], 2)
        self.assertNotIn("unit_price", item)
        self.assertNotIn("total_price", item)

        detail = self.client.get(reverse("api_quote_detail", args=[quote.id])).json()
        self.assertEqual(
            detail["delivery_notes"],
            [
                {
                    "id": data["id"],
                    "delivery_number": data["delivery_number"],
                    "status": "pending",
                }
            ],
        )

    def test_numbers_run_in_sequence(self):
        first = self._make_note(self._make_quote())
        second = self._make_note(self._make_quote())
        self.assertTrue(first["delivery_number"].endswith("-0001"))
        self.assertTrue(second["delivery_number"].endswith("-0002"))
        self.assertEqual(DocumentCounter.objects.get(doc_type="DN").last_seq, 2)

    def test_deliver_then_undeliver(self):
        note = self._make_note()

        delivered = self._post(
            "api_delivery_note_deliver", note["id"], {"received_by": "Jane Doe"}
        )
        self.assertEqual(delivered.status_code, 200)
        self.assertEqual(delivered.json()["status"], "delivered")
        self.assertEqual(delivered.json()["received_by"], "Jane Doe")
        self.assertIsNotNone(delivered.json()["delivery_date"])

        again = self._post("api_delivery_note_deliver", note["id"])
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["detail"], "Delivery note already delivered.")

        pending = self._post("api_delivery_note_undeliver", note["id"])
        self.assertEqual(pending.status_code, 200)
        self.assertEqual(pending.json()["status"], "pending")
        self.assertIsNone(pending.json()["delivery_date"])
        self.assertEqual(pending.json()["received_by"], "")

    def test_list_filters(self):
        self._make_note()
        beta = Coustomer.objects.create(name="Beta")
        self._make_note(self._make_quote(beta))
        url = reverse("api_delivery_note_list")

        everything = self.client.get(url).json()
        self.assertEqual(everything["count"], 2)
        by_customer = self.client.get(url, {"customer_id": beta.id}).json()
        self.assertEqual(by_customer["count"], 1)
        self.assertEqual(by_customer["results"][0]["customer"]["name"], "Beta")
        self.assertEqual(self.client.get(url, {"status": "delivered"}).json()["count"], 0)
        self.assertEqual(self.client.get(url, {"status": "pending"}).json()["count"], 2)

    def test_delete_note_then_quote(self):
        quote = self._make_quote()
        note = self._make_note(quote)
        quote_url = reverse("api_quote_detail", args=[quote.id])

        refused = self.client.delete(quote_url)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            refused.json()["detail"],
            "Cannot delete a quote that has been converted to a delivery note.",
        )

        self.assertEqual(
            self._post("api_delivery_note_revert", note["id"]).status_code, 204
        )
        self.assertFalse(DeliveryNote.objects.exists())
        self.assertEqual(self.client.delete(quote_url).status_code, 204)
        self.assertFalse(Quote.objects.exists())

    def test_anonymous_user_cannot_create_a_note(self):
        quote = self._make_quote()
        response = APIClient().post(
            reverse("api_quote_convert_to_delivery_note", args=[quote.id])
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(DeliveryNote.objects.exists())


class CustomerAndCompanyTests(QuoteDocumentTestCase):
    def test_customer_profile_lists_quotes_and_delivery_notes(self):
        quote = self._make_quote()
        note = self._make_note(quote)
        self._make_note(self._make_quote(Coustomer.objects.create(name="Beta")))

        data = self.client.get(
            reverse("api_customer_profile", args=[self.customer.id])
        ).json()

        self.assertEqual(set(data), {"customer", "stats", "documents"})
        self.assertEqual(data["stats"]["total_documents"], 2)
        self.assertEqual(data["stats"]["quotes"], {"count": 1, "total": "46.00"})
        self.assertEqual(data["stats"]["delivery_notes"], {"count": 1, "delivered": 0})
        self.assertEqual(set(data["documents"]), {"quotes", "delivery_notes"})
        self.assertEqual(data["documents"]["quotes"][0]["id"], quote.id)
        self.assertEqual(data["documents"]["delivery_notes"][0]["id"], note["id"])

    def test_company_stats_and_forced_delete(self):
        quote = self._make_quote()
        note = self._make_note(quote)

        stats = self.client.get(
            reverse("api_company_stats", args=[self.company.id])
        ).json()
        self.assertEqual(stats["quotes"], {"count": 1, "total": 40.0})
        self.assertEqual(set(stats), {"quotes", "created_at"})

        url = reverse("api_company_detail", args=[self.company.id])
        refused = self.client.delete(url)
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.json()["stats"], {"quotes": 1})

        self.assertEqual(self.client.delete(f"{url}?force=1").status_code, 204)
        quote.refresh_from_db()
        self.assertIsNone(quote.company_profile)
        detail = self.client.get(
            reverse("api_delivery_note_detail", args=[note["id"]])
        ).json()
        self.assertEqual(detail["company"]["name"], "Seller Co")
        self.assertIsNone(detail["company"]["id"])


class ProductDescriptionSnapshotTests(QuoteDocumentTestCase):
    def payload(self, *products):
        return {
            "customer": self.customer.id,
            "company_profile": self.company.id,
            "tax_profile": self.tax.id,
            "items": [
                {"product": p.id, "unit_price": "20", "cost_price": "10", "quantity": 1}
                for p in products
            ],
        }

    def change(self, product, **values):
        for field, value in values.items():
            setattr(product, field, value)
        product.save()

    def test_a_quote_and_its_note_keep_the_description_of_the_day(self):
        self.product.description = "Two ports\nwith cover"
        self.product.save()

        created = self.client.post("/api/quotes/", self.payload(self.product), format="json")
        self.change(self.product, description="Changed later")
        quote_id = created.json()["id"]
        note = self._post("api_quote_convert_to_delivery_note", quote_id)

        self.assertEqual(
            created.json()["items"][0]["product"]["description"], "Two ports\nwith cover"
        )
        self.assertEqual(
            note.json()["items"][0]["product"]["description"], "Two ports\nwith cover"
        )

    def test_editing_keeps_the_description_of_a_kept_line(self):
        self.change(self.product, description="As quoted")
        quote_id = self.client.post(
            "/api/quotes/", self.payload(self.product), format="json"
        ).json()["id"]
        self.change(self.product, name="Widget 2", description="Changed later")
        added = Product.objects.create(
            name="Bracket", description="Steel", cost_price=1, selling_price=2
        )

        response = self.client.put(
            f"/api/quotes/{quote_id}/", self.payload(self.product, added), format="json"
        )

        self.assertEqual(response.status_code, 200, response.json())
        kept, new = QuoteItem.objects.order_by("id")
        # The name is taken again on every save; the description stays as quoted.
        self.assertEqual(
            (kept.product_name, kept.product_description), ("Widget 2", "As quoted")
        )
        self.assertEqual((new.product_name, new.product_description), ("Bracket", "Steel"))

    def test_the_product_picker_sends_the_description(self):
        self.change(self.product, description="Blue")

        results = self.client.get("/api/quotes/selectors/products/").json()["results"]

        self.assertEqual(results[0]["description"], "Blue")
