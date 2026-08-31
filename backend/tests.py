from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import Coustomer, Product, Quote, QuoteItem, Tax


class ApiAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="apiuser", password="secret123")
        self.client = APIClient(enforce_csrf_checks=True)

    def _csrf(self):
        self.client.get(reverse("api_me"))
        return self.client.cookies["csrftoken"].value

    def test_me_issues_csrftoken_while_anonymous(self):
        response = self.client.get(reverse("api_me"))
        self.assertIn("csrftoken", response.cookies)
        self.assertTrue(response.cookies["csrftoken"].value)

    def test_login_without_csrf_rejected(self):
        response = self.client.post(
            reverse("api_login"),
            {"username": "apiuser", "password": "secret123"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_login_invalid_credentials_rejected(self):
        token = self._csrf()
        response = self.client.post(
            reverse("api_login"),
            {"username": "apiuser", "password": "wrong"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_login_creates_session_and_me(self):
        token = self._csrf()
        response = self.client.post(
            reverse("api_login"),
            {"username": "apiuser", "password": "secret123"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"id": self.user.id, "username": "apiuser"}
        )
        me = self.client.get(reverse("api_me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json(), {"id": self.user.id, "username": "apiuser"})

    def test_logout_requires_csrf_and_clears_session(self):
        token = self._csrf()
        self.client.post(
            reverse("api_login"),
            {"username": "apiuser", "password": "secret123"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        token = self.client.cookies["csrftoken"].value
        denied = self.client.post(reverse("api_logout"), format="json")
        self.assertEqual(denied.status_code, 403)
        ok = self.client.post(
            reverse("api_logout"), format="json", HTTP_X_CSRFTOKEN=token
        )
        self.assertEqual(ok.status_code, 204)
        me = self.client.get(reverse("api_me"))
        self.assertEqual(me.status_code, 403)


class QuoteMoneyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="bob", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.customer = Coustomer.objects.create(name="Acme")
        self.tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"), is_active=True)
        self.product = Product.objects.create(
            name="Widget",
            description="A widget",
            product_type="Hardware",
            manfacturer="ACME",
            model_number="W-1",
            cost_price=Decimal("10.00"),
            selling_price=Decimal("20.00"),
        )

    def test_quote_totals_use_tax_profile(self):
        quote = Quote.objects.create(
            customer_profile=self.customer,
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=Decimal("20.00"),
            quantity=2,
            total_price=Decimal("40.00"),
        )
        self.assertEqual(quote.subtotal(), Decimal("40.00"))
        self.assertEqual(quote.tax_amount(), Decimal("6.00"))
        self.assertEqual(quote.total(), Decimal("46.00"))

    def test_quote_add_requires_items(self):
        response = self.client.post(
            reverse("api_quote_list"),
            {"customer": self.customer.id, "tax_profile": self.tax.id, "items": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Quote.objects.count(), 0)

    def test_quote_edit_is_atomic_on_invalid_product(self):
        quote = Quote.objects.create(
            customer_profile=self.customer,
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=Decimal("20.00"),
            quantity=1,
            total_price=Decimal("20.00"),
        )
        response = self.client.put(
            reverse("api_quote_detail", args=[quote.id]),
            {
                "customer": self.customer.id,
                "tax_profile": self.tax.id,
                "items": [{"product": 99999, "unit_price": "10", "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        quote.refresh_from_db()
        self.assertEqual(quote.items.count(), 1)
        self.assertEqual(quote.items.first().product_id, self.product.id)

    def test_quote_edit_replaces_items_atomically(self):
        quote = Quote.objects.create(
            customer_profile=self.customer,
            tax_profile=self.tax,
            tax_rate=self.tax.rate,
        )
        QuoteItem.objects.create(
            quote=quote,
            product=self.product,
            unit_price=Decimal("20.00"),
            quantity=1,
            total_price=Decimal("20.00"),
        )
        other = Product.objects.create(
            name="Gadget",
            description="Gadget",
            product_type="Hardware",
            manfacturer="ACME",
            model_number="G-1",
            cost_price=Decimal("5.00"),
            selling_price=Decimal("12.00"),
        )
        response = self.client.put(
            reverse("api_quote_detail", args=[quote.id]),
            {
                "customer": self.customer.id,
                "tax_profile": self.tax.id,
                "items": [
                    {"product": other.id, "unit_price": "12.50", "quantity": 3}
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        quote.refresh_from_db()
        self.assertEqual(quote.items.count(), 1)
        item = quote.items.get()
        self.assertEqual(item.product_id, other.id)
        self.assertEqual(item.quantity, 3)
        self.assertEqual(item.total_price, Decimal("37.50"))


class DeleteProtectionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="carol", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.customer = Coustomer.objects.create(name="Beta")
        self.product = Product.objects.create(
            name="Part",
            description="Part",
            product_type="Part",
            manfacturer="X",
            model_number="P-1",
            cost_price=Decimal("1.00"),
            selling_price=Decimal("2.00"),
        )
        self.quote = Quote.objects.create(customer_profile=self.customer)
        QuoteItem.objects.create(
            quote=self.quote,
            product=self.product,
            unit_price=Decimal("2.00"),
            quantity=1,
            total_price=Decimal("2.00"),
        )

    def test_cannot_delete_customer_with_quotes(self):
        response = self.client.delete(
            reverse("api_customer_detail", args=[self.customer.id])
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Coustomer.objects.filter(id=self.customer.id).exists())

    def test_cannot_delete_product_used_on_quote(self):
        response = self.client.delete(
            reverse("api_product_detail", args=[self.product.id])
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Product.objects.filter(id=self.product.id).exists())


class ProductValidationTests(TestCase):
    def test_product_rejects_zero_cost(self):
        product = Product(
            name="Bad",
            description="Bad",
            product_type="X",
            manfacturer="Y",
            model_number="Z",
            cost_price=Decimal("0"),
            selling_price=Decimal("10"),
        )
        with self.assertRaises(ValidationError):
            product.full_clean()


class CustomerCrudTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="dave", password="secret123")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.alpha = Coustomer.objects.create(name="Alpha", phone="111")
        self.beta = Coustomer.objects.create(name="Beta", phone="222")
        self.gamma = Coustomer.objects.create(name="Gamma", phone="333")
        self.zulu = Coustomer.objects.create(name="Zulu", phone="444")

    def test_put_updates_customer(self):
        response = self.client.put(
            reverse("api_customer_detail", args=[self.alpha.id]),
            {"name": "Alpha Prime", "phone": "999"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.alpha.refresh_from_db()
        self.assertEqual(self.alpha.name, "Alpha Prime")
        self.assertEqual(self.alpha.phone, "999")

    def test_patch_updates_only_provided_fields(self):
        response = self.client.patch(
            reverse("api_customer_detail", args=[self.alpha.id]),
            {"phone": "555"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.alpha.refresh_from_db()
        self.assertEqual(self.alpha.name, "Alpha")
        self.assertEqual(self.alpha.phone, "555")

    def test_put_rejects_blank_name(self):
        response = self.client.put(
            reverse("api_customer_detail", args=[self.alpha.id]),
            {"name": "   ", "phone": "999"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.data)
        self.alpha.refresh_from_db()
        self.assertEqual(self.alpha.name, "Alpha")

    def test_sort_descending_by_name(self):
        response = self.client.get(
            reverse("api_customer_list"), {"ordering": "-name"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["results"]]
        self.assertEqual(names, ["Zulu", "Gamma", "Beta", "Alpha"])

    def test_sort_by_phone(self):
        response = self.client.get(
            reverse("api_customer_list"), {"ordering": "phone"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["results"]]
        self.assertEqual(names, ["Alpha", "Beta", "Gamma", "Zulu"])

    def test_invalid_ordering_falls_back_to_name(self):
        response = self.client.get(
            reverse("api_customer_list"), {"ordering": "email"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["results"]]
        self.assertEqual(names, ["Alpha", "Beta", "Gamma", "Zulu"])

    def test_search_and_sort_compose(self):
        # "a" matches Alpha/Beta/Gamma but not Zulu; sort must apply to subset.
        response = self.client.get(
            reverse("api_customer_list"),
            {"search": "a", "ordering": "-name"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["results"]]
        self.assertEqual(names, ["Gamma", "Beta", "Alpha"])

    def test_delete_works_when_no_quotes(self):
        response = self.client.delete(
            reverse("api_customer_detail", args=[self.gamma.id])
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Coustomer.objects.filter(id=self.gamma.id).exists())
