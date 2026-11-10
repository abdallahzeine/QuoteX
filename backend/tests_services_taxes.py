from django.http import QueryDict
from django.test import TestCase

from backend.models import Coustomer, Quote
from backend.services import taxes
from backend.services.errors import NotFound, RuleViolation, ValidationFailed


class TaxServiceTests(TestCase):
    def test_tax_crud_search_and_activation(self):
        tax = taxes.create_tax({"name": "VAT", "rate": "0.15", "is_active": True})
        taxes.create_tax({"name": "Other", "rate": "0"})
        self.assertEqual(taxes.get_tax(tax.id), tax)
        self.assertEqual(taxes.list_taxes(search="vat").items, (tax,))
        updated = taxes.update_tax(tax.id, {"name": "Local VAT", "rate": "0.2", "is_active": True})
        self.assertEqual(updated.name, "Local VAT")
        self.assertFalse(taxes.set_tax_active(tax.id).is_active)
        self.assertTrue(taxes.set_tax_active(tax.id, active=True).is_active)
        taxes.delete_tax(tax.id)
        with self.assertRaises(NotFound):
            taxes.get_tax(tax.id)

    def test_tax_validation_and_linked_quote_guard(self):
        with self.assertRaises(ValidationFailed) as caught:
            taxes.create_tax({"name": "Invalid", "rate": "1.1"})
        self.assertIn("rate", caught.exception.errors)
        tax = taxes.create_tax({"name": "VAT", "rate": "0.15"})
        customer = Coustomer.objects.create(name="Client")
        Quote.objects.create(customer_profile=customer, tax_profile=tax)
        with self.assertRaisesMessage(RuleViolation, "because it is used on quotes."):
            taxes.delete_tax(tax.id)

    def test_multipart_tax_data_defaults_and_preserves_activation(self):
        tax = taxes.create_tax(QueryDict("name=VAT&rate=0.15"))
        self.assertTrue(tax.is_active)
        updated = taxes.update_tax(tax.id, QueryDict("name=VAT&rate=0.16"))
        self.assertTrue(updated.is_active)
        self.assertEqual(str(updated.rate), "0.16")
        inactive = taxes.update_tax(tax.id, QueryDict("name=VAT&rate=0.15&is_active=false"))
        self.assertFalse(inactive.is_active)
        self.assertFalse(taxes.update_tax(tax.id, QueryDict("name=VAT&rate=0.2")).is_active)
