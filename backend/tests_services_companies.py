from django.test import TestCase

from backend.models import Coustomer, Quote
from backend.services import companies
from backend.services.errors import Conflict, NotFound, ValidationFailed


class CompanyServiceTests(TestCase):
    def test_company_crud_search_and_validation(self):
        company = companies.create_company(
            {"name": "Acme", "email": "info@acme.test", "city": "Amman", "is_active": True}
        )
        self.assertEqual(companies.get_company(company.id), company)
        self.assertEqual(companies.list_companies("amman", "active").items, (company,))
        with self.assertRaises(ValidationFailed) as caught:
            companies.create_company({"name": "Other", "email": company.email})
        self.assertIn("email", caught.exception.errors)
        updated = companies.update_company(company.id, {"name": "Acme Trading", "is_active": True})
        self.assertEqual(updated.name, "Acme Trading")
        companies.delete_company(company.id)
        with self.assertRaises(NotFound):
            companies.get_company(company.id)

    def test_stats_and_force_delete(self):
        company = companies.create_company({"name": "Issuer"})
        customer = Coustomer.objects.create(name="Client")
        quote = Quote.objects.create(company_profile=company, customer_profile=customer)
        stats = companies.get_company_stats(company.id)
        self.assertEqual(stats.quotes, {"count": 1, "total": 0})
        with self.assertRaises(Conflict) as caught:
            companies.delete_company(company.id)
        self.assertEqual(caught.exception.code, "restricted")
        self.assertEqual(caught.exception.extra["stats"], {"quotes": 1, "sales_orders": 0, "invoices": 0})
        companies.delete_company(company.id, force=True)
        quote.refresh_from_db()
        self.assertIsNone(quote.company_profile)

    def test_company_defaults_to_active_and_keeps_existing_status_if_omitted(self):
        company = companies.create_company({"name": "Issuer"})
        self.assertTrue(company.is_active)
        self.assertTrue(companies.update_company(company.id, {"name": "Renamed"}).is_active)
        inactive = companies.update_company(
            company.id, {"name": "Renamed", "is_active": False}
        )
        self.assertFalse(inactive.is_active)
        self.assertFalse(companies.update_company(company.id, {"name": "Renamed"}).is_active)
