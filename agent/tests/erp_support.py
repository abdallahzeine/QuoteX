"""Database fixtures and result assertions for phase 2; no services are mocked.

Expected payloads come from the public payload API. Name translation and SPA paths
are written independently here so a broken adapter cannot bless its own output.
"""

from django.test import TestCase

from agent.tests.support import call_tool, find_tool, make_user
from agent.tools.base import ObjectRef
from backend.payloads.common import page_envelope
from backend.services import (companies, customers, delivery_notes, invoices, products, quotes,
                              sales_orders, taxes)
from backend.services.errors import NotFound


PRICES = {"cost_price": "8.50", "selling_price": "12.50"}
PATHS = {"customer": "/customers/{id}/", "company": "/companies/{id}/",
         "product": "/products/{id}/", "quote": "/quotes/{id}/",
         "sales_order": "/sales-orders/{id}/", "delivery_note": "/delivery-notes/{id}/",
         "invoice": "/invoices/{id}/", "print_template": "/settings/print-templates/",
         "dashboard": "/"}


# Model class name a service raises NotFound with -> the kind and noun the tool reports.
MISSING = {"Coustomer": ("customer", "customer"),
           "CustomerAction": ("customer_action", "customer action"),
           "Company": ("company", "company"), "Tax": ("tax", "tax profile"),
           "Product": ("product", "product"), "Quote": ("quote", "quote"),
           "SalesOrder": ("sales_order", "sales order"),
           "DeliveryNote": ("delivery_note", "delivery note"),
           "Invoice": ("invoice", "invoice")}


def tool_names(value, names=None):
    names = {"manfacturer": "manufacturer", **(names or {})}
    if isinstance(value, dict):
        return {names.get(key, key): tool_names(item, names) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tool_names(item, names) for item in value]
    return value


def ref(kind, record_id, label):
    return ObjectRef(kind, record_id, label, PATHS[kind].format(id=record_id))


class ErpTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()

    def call(self, name, args=None, *, user=None, validate=True):
        return call_tool(name, args or {}, user=user or self.user, validate=validate)

    def assert_success(self, result, *summary_parts):
        self.assertFalse(result.is_error, result.content)
        self.assertTrue(result.summary.strip())
        self.assertNotIn("\n", result.summary)
        for part in summary_parts:
            self.assertIn(str(part).lower(), result.summary.lower())

    def assert_record(self, result, payload, kind, label, *, names=None, summary=()):
        self.assert_success(result, *summary)
        self.assertEqual(result.content, tool_names(payload, names))
        self.assertEqual(result.refs, (ref(kind, payload["id"], label),))

    def assert_error(self, result, message=None, *, fields=None):
        self.assertTrue(result.is_error)
        self.assertEqual(result.refs, ())
        self.assertTrue(result.content["error"])
        self.assertEqual(result.summary, result.content["error"])
        if message is not None:
            self.assertEqual(result.content["error"], message)
        if fields is not None:
            self.assertEqual(result.content["details"], fields)

    def assert_missing(self, result, model):
        """``model`` is the class the service names; the tool reports a plain noun."""
        kind, noun = MISSING[model]
        self.assert_error(result, f"No {noun} matches that id.", fields={"kind": kind})

    def assert_deleted(self, result, kind, record_id, label, *, verb="Deleted"):
        self.assert_success(result, *([verb] if verb else []), label)
        self.assertEqual(result.content, {"deleted": True, "kind": kind,
                                          "id": record_id, "label": label})
        # The record is gone, so its ref has no page to link to.
        self.assertEqual(result.refs, (ObjectRef(kind, record_id, label, ""),))

    def assert_page(self, result, page, payload, kind, noun, label, *, plural=None,
                    names=None):
        self.assert_success(result)
        expected = tool_names(page_envelope(page, payload), names)
        self.assertEqual(result.content, expected)
        word = noun if page.count == 1 else (plural or noun + "s")
        self.assertEqual(result.summary,
                         f"{page.count} {word} (page {page.page} of {page.num_pages}).")
        self.assertEqual(result.refs, tuple(ref(kind, row["id"], label(row))
                                            for row in expected["results"]))

    def assert_uses(self, expected):
        for name, functions in expected.items():
            self.assertEqual(set(find_tool(name).uses), set(functions), name)

    def assert_gone(self, getter, record_id):
        with self.assertRaises(NotFound):
            getter(record_id)


class DocumentTestCase(ErpTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.customer = customers.create_customer({"name": "Acme", "phone": "123"})
        cls.company = companies.create_company({"name": "Issuer", "city": "Amman"})
        cls.product = products.create_product({"name": "Valve", "manfacturer": "Maker",
                                               "model_number": "V1", **PRICES})
        cls.tax = taxes.create_tax({"name": "VAT", "rate": "0.15"})

    def quote_data(self, **fields):
        return {"customer": self.customer.id, "company_profile": self.company.id,
                "tax_profile": self.tax.id,
                "items": [{"product": self.product.id, "unit_price": "12.50", "quantity": 2}],
                **fields}

    def quote_args(self, **fields):
        return {"customer_id": self.customer.id, "company_id": self.company.id,
                "tax_id": self.tax.id,
                "items": [{"product_id": self.product.id, "unit_price": "12.50", "cost_price": "8.50",
                   "quantity": 2}],
                **fields}

    def create_quote(self, **fields):
        return quotes.create_quote(self.quote_data(**fields))

    def create_order(self, quote=None):
        return sales_orders.create_sales_order_from_quote((quote or self.create_quote()).id)

    def create_note(self, order=None):
        return delivery_notes.create_delivery_note_from_sales_order(
            (order or self.create_order()).id)

    def create_invoice(self, order=None, note=None):
        order = order or self.create_order()
        return invoices.create_invoice_from_sales_order(order.id, note.id if note else None)
