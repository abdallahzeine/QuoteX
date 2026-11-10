import io
import logging
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.http import Http404, QueryDict
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import NotAuthenticated

from backend.api_errors import exception_handler
from backend.models import Invoice, Quote, SalesOrder, Tax
from backend.payloads.common import page_envelope
from backend.services import companies, customers, products, quotes, taxes
from backend.services._common import (
    form_errors,
    get_or_not_found,
    paginate,
    parse_date,
    require_mapping,
    to_money,
    to_positive_int,
)
from backend.services.errors import Conflict, NotFound, RuleViolation, ValidationFailed


class ServiceHelperTests(SimpleTestCase):
    def test_page_preserves_paginator_defaults(self):
        page = paginate([1, 2, 3], "invalid", 2)
        self.assertEqual(page.items, (1, 2))
        self.assertEqual(page_envelope(page, str), {
            "count": 3, "page": 1, "num_pages": 2, "page_size": 2,
            "has_next": True, "has_previous": False, "start_index": 1,
            "end_index": 2, "results": ["1", "2"],
        })
        last = paginate([1, 2, 3], 99, 2)
        self.assertEqual((last.page, last.items, last.end_index), (2, (3,), 3))
        empty = paginate([], 1, 2)
        self.assertEqual((empty.start_index, empty.end_index, empty.items), (0, 0, ()))

    def test_mapping_accepts_plain_and_multipart_data(self):
        for value in ({"name": "Tax"}, QueryDict("name=Tax")):
            self.assertIs(require_mapping(value), value)
        for value in ([], None, "name=Tax"):
            with self.assertRaisesMessage(RuleViolation, "Request body must be a JSON object."):
                require_mapping(value)

    def test_form_errors_are_field_lists(self):
        from django import forms

        class NameForm(forms.Form):
            name = forms.CharField()

            def clean(self):
                raise ValidationError("Invalid combination.")

        self.assertEqual(form_errors(NameForm({})), {
            "name": ["This field is required."], "__all__": ["Invalid combination."],
        })

    def test_money_rejects_non_finite_and_unrepresentable_values(self):
        self.assertEqual(to_money("19.235", "price"), Decimal("19.24"))
        for value in ("NaN", "Infinity", "-Infinity", "1e100", [], None):
            with self.subTest(value=value), self.assertRaises(ValidationFailed) as caught:
                to_money(value, "price")
            self.assertIn("price", caught.exception.errors)

    def test_quantity_rejects_non_integer_inputs(self):
        self.assertEqual(to_positive_int(" 02 ", "quantity"), 2)
        self.assertEqual(to_positive_int(2, "quantity"), 2)
        for value in (True, 1.0, 1.9, "1.0", "1_000", 0, -1, None):
            with self.subTest(value=value), self.assertRaises(ValidationFailed):
                to_positive_int(value, "quantity")

    def test_optional_dates(self):
        self.assertEqual(parse_date("2026-01-02"), date(2026, 1, 2))
        self.assertIsNone(parse_date("2026-02-30"))
        self.assertIsNone(parse_date(None))


class ObjectLookupTests(TestCase):
    def test_model_and_queryset_lookup(self):
        tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        self.assertEqual(get_or_not_found(Tax, pk=tax.pk), tax)
        self.assertEqual(get_or_not_found(Tax.objects.filter(name="VAT"), pk=tax.pk), tax)
        with self.assertRaises(NotFound) as caught:
            get_or_not_found(Tax.objects.none(), pk=tax.pk)
        self.assertEqual(caught.exception.model_name, "Tax")

    def test_get_or_not_found_rejects_non_integer_ids(self):
        tax = Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        for value in (str(tax.pk), True, float(tax.pk), [tax.pk], None):
            with self.subTest(value=value), self.assertRaises(NotFound) as caught:
                get_or_not_found(Tax, pk=value)
            self.assertEqual(caught.exception.model_name, "Tax")

    def test_selector_arguments_are_validated(self):
        customer = customers.create_customer({"name": "Acme", "phone": "1"})
        product = products.create_product(
            {"name": "Pump", "cost_price": "1.00", "selling_price": "2.00"}
        )
        self.assertEqual(customers.search_customers(limit=None), (customer,))
        self.assertEqual(customers.search_customers(limit=0), ())
        self.assertEqual(products.search_products(limit=1), (product,))
        for limit in (-1, True, 1.5, "5", [1]):
            for search in (customers.search_customers, products.search_products):
                with self.subTest(search=search.__name__, limit=limit):
                    with self.assertRaises(ValidationFailed) as caught:
                        search(limit=limit)
                    self.assertEqual(
                        caught.exception.errors, {"limit": ["Enter a non-negative integer."]}
                    )
        for ordering in (None, 5, ["name"]):
            with self.subTest(ordering=ordering):
                self.assertEqual(customers.list_customers(ordering=ordering).items, (customer,))


class DatabaseSettingsTests(TransactionTestCase):
    def test_sqlite_write_transactions_begin_immediately(self):
        with CaptureQueriesContext(connection) as queries, transaction.atomic():
            Tax.objects.create(name="VAT", rate=Decimal("0.15"))
        self.assertEqual(queries.captured_queries[0]["sql"], "BEGIN IMMEDIATE")
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA busy_timeout")
            self.assertEqual(cursor.fetchone()[0], 20_000)


class RequestLoggingTests(SimpleTestCase):
    def test_request_errors_have_a_debug_independent_handler(self):
        logger = logging.getLogger("django.request")
        self.assertFalse(logger.propagate)
        self.assertEqual(logger.level, logging.ERROR)
        handlers = [
            handler for handler in logger.handlers
            if type(handler) is logging.StreamHandler and not handler.filters
        ]
        self.assertEqual(len(handlers), 1)
        sink = io.StringIO()
        original = handlers[0].setStream(sink)
        try:
            with override_settings(DEBUG=False):
                logger.error("Internal Server Error: /api/quotes/")
        finally:
            handlers[0].setStream(original)
        self.assertIn("Internal Server Error: /api/quotes/", sink.getvalue())


class ExceptionMappingTests(SimpleTestCase):
    def test_service_error_shapes(self):
        cases = (
            (ValidationFailed({"name": ["Required."]}), 400, {"name": ["Required."]}),
            (ValidationFailed(["Invalid."], message="Invalid configuration."),
             400, {"detail": "Invalid configuration.", "errors": ["Invalid."]}),
            (NotFound("Tax"), 404, {"detail": "No Tax matches the given query."}),
            (RuleViolation("Duplicate.", extra={"invoice": 5}),
             400, {"detail": "Duplicate.", "invoice": 5}),
            (Conflict("Linked.", code="restricted", extra={"stats": {"quotes": 1}}),
             409, {"detail": "Linked.", "code": "restricted", "stats": {"quotes": 1}}),
        )
        for exc, status, body in cases:
            with self.subTest(exc=exc):
                response = exception_handler(exc, {})
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.data, body)

    def test_other_exceptions_use_drf_default(self):
        self.assertEqual(exception_handler(NotAuthenticated(), {}).status_code, 401)
        self.assertEqual(exception_handler(Http404("Missing."), {}).status_code, 404)
        self.assertIsNone(exception_handler(RuntimeError("Unexpected."), {}))


class DocumentTaxDefaultTests(SimpleTestCase):
    def test_f13_new_documents_calculate_tax_with_decimal_defaults(self):
        for model in (Quote, SalesOrder, Invoice):
            with self.subTest(model=model.__name__), patch.object(
                model, "subtotal", return_value=Decimal("13.75")
            ):
                document = model()
                self.assertIsInstance(document.tax_rate, Decimal)
                self.assertEqual(document.tax_amount(), Decimal("0.00"))


class ServiceBodyTests(TestCase):
    def test_f1_service_writes_reject_non_object_bodies(self):
        for create in (
            companies.create_company, customers.create_customer,
            products.create_product, quotes.create_quote, taxes.create_tax,
        ):
            with self.subTest(service=create.__name__), self.assertRaisesMessage(
                RuleViolation, "Request body must be a JSON object."
            ):
                create([1, 2])
