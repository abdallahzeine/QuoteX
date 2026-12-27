"""The upgrade that removes sales orders, invoices and customer actions."""

from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("backend", "0040_customeraction")]


def latest():
    return MigrationExecutor(connection).loader.graph.leaf_nodes()


def backend_latest():
    return [node for node in latest() if node[0] == "backend"]


def migrate(targets):
    """Migrate, and return the models as they are at that point."""
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    # The other apps stay at their latest migration.
    others = [node for node in latest() if node[0] != targets[0][0]]
    return executor.loader.project_state([*others, *targets]).apps


def payment_details_config():
    return {
        "sections": [
            {"id": "header", "visible": True},
            {"id": "payment_status", "visible": False},
            {"id": "signature", "visible": True},
        ],
        "fields": {
            "doc.title": {"visible": True, "label": None},
            "payment.method": {"visible": True, "label": "Payment method"},
            "payment.reference": {"visible": True, "label": "Payment reference"},
            "payment.paid_date": {"visible": True, "label": "Paid on"},
        },
        "title": "My delivery note",
    }


class QuoteOnlyMigrationTests(TransactionTestCase):
    def setUp(self):
        self.apps = migrate(BEFORE)
        self.addCleanup(lambda: migrate(backend_latest()))

        customer = self.model("Coustomer").objects.create(name="Acme")
        self.quote = self.model("Quote").objects.create(customer_profile=customer)
        self.order = self.model("SalesOrder").objects.create(
            order_number="SO-2026-0001", quote=self.quote, customer_profile=customer
        )

    def model(self, name, app="backend"):
        return self.apps.get_model(app, name)

    def test_keeps_notes_and_drops_only_removed_records(self):
        product = self.model("Product").objects.create(
            name="Widget", cost_price=Decimal("10"), selling_price=Decimal("20")
        )
        note = self.model("DeliveryNote").objects.create(
            delivery_number="DN-2026-0001", sales_order=self.order
        )
        self.model("DeliveryNoteItem").objects.create(
            delivery_note=note, product=product, quantity=3
        )
        self.model("DeliveryNote").objects.create(
            delivery_number="DN-2026-0002", quote=self.quote
        )

        counters = self.model("DocumentCounter").objects
        for doc_type in ("SO", "INV", "DN"):
            counters.create(doc_type=doc_type, year=2026, last_seq=2)
        user = self.model("User", "auth").objects.create(username="owner")
        for document_type in ("quote", "sales_order", "delivery_note", "invoice"):
            self.model("PrintPreset").objects.create(
                owner=user,
                document_type=document_type,
                config=payment_details_config(),
                config_version=2,
            )
        content_types = self.model("ContentType", "contenttypes").objects
        content_types.get_or_create(app_label="backend", model="invoice")

        self.apps = migrate(backend_latest())

        notes = self.model("DeliveryNote").objects.order_by("delivery_number")
        self.assertEqual(
            list(notes.values_list("delivery_number", "quote_id")),
            [("DN-2026-0001", self.quote.id), ("DN-2026-0002", self.quote.id)],
        )
        self.assertEqual(self.model("DeliveryNoteItem").objects.get().quantity, 3)
        self.assertEqual(
            list(self.model("DocumentCounter").objects.values_list("doc_type", "last_seq")),
            [("DN", 2)],
        )
        presets = self.model("PrintPreset").objects.order_by("document_type")
        self.assertEqual(
            [preset.document_type for preset in presets], ["delivery_note", "quote"]
        )
        for preset in presets:
            self.assertEqual(
                preset.config,
                {
                    "sections": [
                        {"id": "header", "visible": True},
                        {"id": "signature", "visible": True},
                    ],
                    "fields": {"doc.title": {"visible": True, "label": None}},
                    "title": "My delivery note",
                },
            )
        self.assertFalse(
            self.model("ContentType", "contenttypes")
            .objects.filter(app_label="backend", model="invoice")
            .exists()
        )
        tables = connection.introspection.table_names()
        for table in (
            "backend_salesorder",
            "backend_salesorderitem",
            "backend_invoice",
            "backend_invoiceitem",
            "backend_customeraction",
        ):
            self.assertNotIn(table, tables)

    def test_stops_when_a_note_would_have_no_quote(self):
        notes = self.model("DeliveryNote").objects
        notes.create(delivery_number="DN-2026-0001", sales_order=self.order)
        orphan = notes.create(delivery_number="DN-2026-0009")

        with self.assertRaisesMessage(RuntimeError, "DN-2026-0009"):
            migrate(backend_latest())

        # Nothing was changed or deleted.
        self.assertEqual(notes.count(), 2)
        self.assertIsNone(notes.get(delivery_number="DN-2026-0001").quote_id)
        self.assertIn("backend_salesorder", connection.introspection.table_names())
        # Lets the cleanup migrate forward again.
        orphan.delete()


class SnapshotBackfillMigrationTests(TransactionTestCase):
    def setUp(self):
        self.apps = migrate([("backend", "0042_quote_only_schema")])
        self.addCleanup(lambda: migrate(backend_latest()))

    def model(self, name, app="backend"):
        return self.apps.get_model(app, name)

    def test_backfills_snapshots_and_preserves_effective_tax_rates(self):
        company = self.model("Company").objects.create(
            name="Apex Co",
            email="apex@example.com",
            phone="555-1",
            tax_code="TX-9",
            commercial_registration="CR-9",
            terms="30 days",
            city="Riyadh",
            website="https://apex.example",
        )
        customer = self.model("Coustomer").objects.create(name="Delta", phone="555-2")
        active_tax = self.model("Tax").objects.create(
            name="VAT", rate=Decimal("0.1500"), is_active=True
        )
        paused_tax = self.model("Tax").objects.create(
            name="Paused", rate=Decimal("0.2000"), is_active=False
        )
        product = self.model("Product").objects.create(
            name="Sensor",
            model_number="S-9",
            manfacturer="Maker",
            cost_price=Decimal("10.00"),
            selling_price=Decimal("20.00"),
        )

        # Quote with active tax whose live rate differs from old quote.tax_rate
        q_active = self.model("Quote").objects.create(
            customer_profile=customer,
            company_profile=company,
            tax_profile=active_tax,
            tax_rate=Decimal("0.1000"),
        )
        self.model("QuoteItem").objects.create(
            quote=q_active,
            product=product,
            unit_price=Decimal("20.00"),
            cost_price=Decimal("10.00"),
            quantity=2,
            total_price=Decimal("40.00"),
        )

        # Company-less quote with paused tax (effective rate before migration was quote.tax_rate)
        q_paused = self.model("Quote").objects.create(
            customer_profile=customer,
            company_profile=None,
            tax_profile=paused_tax,
            tax_rate=Decimal("0.0500"),
        )
        self.model("QuoteItem").objects.create(
            quote=q_paused,
            product=product,
            unit_price=Decimal("20.00"),
            cost_price=Decimal("10.00"),
            quantity=1,
            total_price=Decimal("20.00"),
        )

        note = self.model("DeliveryNote").objects.create(
            delivery_number="DN-2026-0001", quote=q_active
        )
        self.model("DeliveryNoteItem").objects.create(
            delivery_note=note, product=product, quantity=2
        )

        self.apps = migrate(backend_latest())

        q1 = self.model("Quote").objects.get(id=q_active.id)
        self.assertEqual(q1.customer_name, "Delta")
        self.assertEqual(q1.customer_phone, "555-2")
        self.assertEqual(q1.company_snapshot["name"], "Apex Co")
        self.assertEqual(q1.company_snapshot["terms"], "30 days")
        self.assertEqual(q1.tax_rate, Decimal("0.1500"))
        self.assertEqual(q1.tax_name, "VAT")

        q2 = self.model("Quote").objects.get(id=q_paused.id)
        self.assertIsNone(q2.company_snapshot)
        self.assertEqual(q2.tax_rate, Decimal("0.0500"))
        self.assertEqual(q2.tax_name, "")

        qi = self.model("QuoteItem").objects.get(quote_id=q_active.id)
        self.assertEqual(qi.product_name, "Sensor")
        self.assertEqual(qi.product_model_number, "S-9")
        self.assertEqual(qi.product_manufacturer, "Maker")

        dni = self.model("DeliveryNoteItem").objects.get(delivery_note_id=note.id)
        self.assertEqual(dni.product_name, "Sensor")
        self.assertEqual(dni.product_model_number, "S-9")
        self.assertEqual(dni.product_manufacturer, "Maker")
