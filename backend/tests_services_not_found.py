import inspect

from django.test import TestCase

from backend import services
from backend.models import Coustomer, CustomerAction
from backend.services.errors import NotFound


ID = object()  # Replaced by each unknown or malformed id in turn.
BAD_IDS = (999_999, "1", True, 1.5, [1], None)

# (domain, operation, args, model_name). Arguments after the id are valid placeholders so
# that only the id lookup can fail.
CASES = (
    ("taxes", "get_tax", (ID,), "Tax"),
    ("taxes", "update_tax", (ID, {}), "Tax"),
    ("taxes", "set_tax_active", (ID,), "Tax"),
    ("taxes", "delete_tax", (ID,), "Tax"),
    ("customers", "get_customer", (ID,), "Coustomer"),
    ("customers", "get_customer_profile", (ID,), "Coustomer"),
    ("customers", "update_customer", (ID, {}), "Coustomer"),
    ("customers", "delete_customer", (ID,), "Coustomer"),
    ("customers", "list_customer_actions", (ID,), "Coustomer"),
    ("customers", "create_customer_action", (ID, {}), "Coustomer"),
    ("customers", "update_customer_action", (ID, ID, {}), "CustomerAction"),
    ("customers", "delete_customer_action", (ID, ID), "CustomerAction"),
    ("companies", "get_company", (ID,), "Company"),
    ("companies", "get_company_stats", (ID,), "Company"),
    ("companies", "update_company", (ID, {}), "Company"),
    ("companies", "delete_company", (ID,), "Company"),
    ("products", "get_product", (ID,), "Product"),
    ("products", "update_product", (ID, {}), "Product"),
    ("products", "delete_product", (ID,), "Product"),
    ("quotes", "get_quote", (ID,), "Quote"),
    ("quotes", "update_quote", (ID, {}), "Quote"),
    ("quotes", "set_quote_status", (ID, "accepted"), "Quote"),
    ("quotes", "delete_quote", (ID,), "Quote"),
    ("sales_orders", "get_sales_order", (ID,), "SalesOrder"),
    ("sales_orders", "create_sales_order_from_quote", (ID,), "Quote"),
    ("sales_orders", "set_sales_order_status", (ID, "fulfilled"), "SalesOrder"),
    ("sales_orders", "revert_sales_order", (ID,), "SalesOrder"),
    ("delivery_notes", "get_delivery_note", (ID,), "DeliveryNote"),
    ("delivery_notes", "create_delivery_note_from_sales_order", (ID,), "SalesOrder"),
    ("delivery_notes", "create_delivery_note_from_quote", (ID,), "Quote"),
    ("delivery_notes", "mark_delivered", (ID,), "DeliveryNote"),
    ("delivery_notes", "mark_undelivered", (ID,), "DeliveryNote"),
    ("delivery_notes", "revert_delivery_note", (ID,), "DeliveryNote"),
    ("invoices", "get_invoice", (ID,), "Invoice"),
    ("invoices", "create_invoice_from_sales_order", (ID,), "SalesOrder"),
    ("invoices", "create_invoice_from_delivery_note", (ID,), "DeliveryNote"),
    ("invoices", "create_invoice_from_quote", (ID,), "Quote"),
    ("invoices", "mark_invoice_paid", (ID,), "Invoice"),
    ("invoices", "mark_invoice_unpaid", (ID,), "Invoice"),
    ("invoices", "revert_invoice", (ID,), "Invoice"),
)


class NotFoundTests(TestCase):
    def test_unknown_and_malformed_ids_raise_not_found(self):
        for domain, operation, args, model_name in CASES:
            function = getattr(getattr(services, domain), operation)
            for bad_id in BAD_IDS:
                call_args = [bad_id if arg is ID else arg for arg in args]
                with self.subTest(operation=f"{domain}.{operation}", id=bad_id):
                    with self.assertRaises(NotFound) as caught:
                        function(*call_args)
                    self.assertEqual(caught.exception.model_name, model_name)

        owner = Coustomer.objects.create(name="Owner")
        other = Coustomer.objects.create(name="Other")
        action = CustomerAction.objects.create(customer=owner, title="Call")
        wrong_owner = (
            ("update_customer_action", (other.pk, action.pk, {"title": "Changed"})),
            ("delete_customer_action", (other.pk, action.pk)),
        )
        for operation, args in wrong_owner:
            with self.subTest(operation=operation, wrong_owner=True):
                with self.assertRaises(NotFound) as caught:
                    getattr(services.customers, operation)(*args)
                self.assertEqual(caught.exception.model_name, "CustomerAction")
        action.refresh_from_db()
        self.assertEqual(action.title, "Call")

    def test_every_id_operation_has_a_case(self):
        covered = {(domain, operation) for domain, operation, _, _ in CASES}
        missing = []
        for domain in services.__all__:
            if domain == "SERVICE_API_VERSION":
                continue
            module = getattr(services, domain)
            for operation in module.__all__:
                parameters = inspect.signature(getattr(module, operation)).parameters
                takes_id = any(name.endswith("_id") for name in parameters)
                if takes_id and (domain, operation) not in covered:
                    missing.append(f"{domain}.{operation}")
        self.assertEqual(missing, [])
