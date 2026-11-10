from datetime import date

from django.test import TestCase

from backend.models import Coustomer, Invoice, Quote, SalesOrder
from backend.services import customers
from backend.services.errors import NotFound, RuleViolation, ValidationFailed


class CustomerServiceTests(TestCase):
    def test_customer_crud_search_and_ordering(self):
        acme = customers.create_customer({"name": "Acme", "phone": "123"})
        beta = customers.create_customer({"name": "Beta", "phone": "456"})
        self.assertEqual(customers.get_customer(acme.id), acme)
        self.assertEqual(customers.search_customers("123"), (acme,))
        self.assertEqual(customers.search_customers(limit=1), (acme,))
        self.assertEqual(customers.list_customers(ordering="-name").items, (beta, acme))
        updated = customers.update_customer(acme.id, {"phone": "789"}, partial=True)
        self.assertEqual((updated.name, updated.phone), ("Acme", "789"))
        with self.assertRaises(ValidationFailed):
            customers.update_customer(acme.id, {"phone": "789"})
        customers.delete_customer(beta.id)
        with self.assertRaises(NotFound):
            customers.get_customer(beta.id)

    def test_customer_profile_and_action_ownership(self):
        acme = customers.create_customer({"name": "Acme"})
        beta = customers.create_customer({"name": "Beta"})
        action = customers.create_customer_action(
            acme.id, {"title": "Check in", "due_date": "2026-11-10"}
        )
        self.assertEqual(customers.list_customer_actions(acme.id), (action,))
        with self.assertRaises(NotFound):
            customers.update_customer_action(beta.id, action.id, {"done": True})
        updated = customers.update_customer_action(acme.id, action.id, {"done": True})
        self.assertEqual(updated.title, "Check in")
        self.assertEqual(updated.due_date, date(2026, 11, 10))
        profile = customers.get_customer_profile(acme.id)
        self.assertEqual((profile.customer, profile.actions), (acme, (updated,)))
        self.assertEqual(profile.stats["open_actions"], 0)
        customers.delete_customer_action(acme.id, action.id)
        self.assertEqual(customers.list_customer_actions(acme.id), ())

    def test_customer_with_quotes_cannot_be_deleted(self):
        customer = customers.create_customer({"name": "Acme"})
        quote = Quote.objects.create(customer_profile=customer)
        profile = customers.get_customer_profile(customer.id)
        self.assertEqual(profile.documents["quotes"], (quote,))
        self.assertEqual(profile.stats["total_documents"], 1)
        with self.assertRaisesMessage(RuleViolation, "because they have associated quotes."):
            customers.delete_customer(customer.id)

    def test_customers_referenced_only_by_downstream_documents_cannot_be_deleted(self):
        original = customers.create_customer({"name": "Original customer"})
        order_customer = customers.create_customer({"name": "Order customer"})
        invoice_customer = customers.create_customer({"name": "Invoice customer"})
        quote = Quote.objects.create(customer_profile=original)
        SalesOrder.objects.create(
            order_number="SO-1", quote=quote, customer_profile=order_customer
        )
        Invoice.objects.create(
            invoice_number="INV-1", quote=quote, customer_profile=invoice_customer
        )
        for customer in (order_customer, invoice_customer):
            with self.subTest(customer=customer.name):
                with self.assertRaisesMessage(RuleViolation, "associated sales orders or invoices."):
                    customers.delete_customer(customer.id)
                self.assertTrue(Coustomer.objects.filter(id=customer.id).exists())
