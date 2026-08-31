"""API and schema coverage for the backend print template feature.

One editable template per (user, document_type): GET returns the effective
config (saved or factory), PUT upserts the user's customization, and DELETE
resets it back to the factory default.  Users cannot add or remove templates.
"""

from copy import deepcopy

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import PrintPreset
from backend.print_presets.defaults import get_factory_default
from backend.print_presets.schema import DOCUMENT_TYPES, FIELD_IDS, ITEM_COLUMN_IDS
from backend.print_presets.validation import validate_config


class PrintTemplateAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="template-owner", password="secret123")
        self.other_user = User.objects.create_user(
            username="other-owner", password="secret123"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.other_client = APIClient()
        self.other_client.force_authenticate(user=self.other_user)

    @staticmethod
    def _template_url(document_type="quote"):
        return reverse("api_print_template") + f"?document_type={document_type}"

    @staticmethod
    def _factory_url(document_type="quote"):
        return reverse("api_print_preset_factory_default") + (
            f"?document_type={document_type}"
        )

    @staticmethod
    def _config(document_type="quote"):
        return get_factory_default(document_type)

    def _save(self, document_type="quote", config=None, client=None):
        if client is None:
            client = self.client
        body = {"document_type": document_type}
        if config is not None:
            body["config"] = config
        return client.put(reverse("api_print_template"), body, format="json")

    def test_factory_defaults_match_current_document_converters(self):
        expected = {
            "quote": ("QUOTE", "Quote #", "Quote To:"),
            "sales_order": ("SALES ORDER", "Order ", "Sold To:"),
            "delivery_note": ("DELIVERY NOTE", "Delivery ", "Deliver To:"),
            "invoice": ("INVOICE", "Invoice ", "Bill To:"),
        }
        for document_type, (title, number_label, customer_label) in expected.items():
            response = self.client.get(self._factory_url(document_type))
            self.assertEqual(response.status_code, 200)
            config = response.json()
            self.assertEqual(config["version"], 1)
            self.assertEqual(config["document_type"], document_type)
            self.assertEqual(config["title"], title)
            self.assertEqual(config["number_label"], number_label)
            sections = {section["id"]: section for section in config["sections"]}
            self.assertEqual(sections["customer"]["label"], customer_label)
            self.assertEqual(sections["header"]["visible"], True)
            self.assertIn("signature", sections)
            self.assertEqual(
                sections["signature"]["visible"], document_type == "delivery_note"
            )
            self.assertEqual(
                sections["payment_status"]["visible"], document_type == "invoice"
            )
            self.assertEqual(
                config["fields"]["doc.reference"]["visible"],
                document_type in {"sales_order", "delivery_note", "invoice"},
            )
            columns = {column["id"]: column for column in config["item_columns"]}
            self.assertEqual(
                columns["unit_price"]["visible"], document_type != "delivery_note"
            )
            self.assertEqual(
                columns["total_price"]["visible"], document_type != "delivery_note"
            )
            self.assertEqual(
                sections["totals"]["visible"], document_type != "delivery_note"
            )
            self.assertEqual(set(config["fields"]), set(FIELD_IDS))
            self.assertEqual(
                [column["id"] for column in config["item_columns"]],
                list(ITEM_COLUMN_IDS),
            )

    def test_get_requires_valid_document_type_and_starts_at_factory(self):
        missing = self.client.get(reverse("api_print_template"))
        self.assertEqual(missing.status_code, 400)
        invalid = self.client.get(self._template_url("not-a-document"))
        self.assertEqual(invalid.status_code, 400)

        response = self.client.get(self._template_url("quote"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["document_type"], "quote")
        self.assertTrue(payload["is_factory"])
        self.assertIsNone(payload["id"])
        self.assertIsNone(payload["updated_at"])
        self.assertEqual(payload["config"], get_factory_default("quote"))
        self.assertEqual(
            PrintPreset.objects.filter(owner=self.user, document_type="quote").count(),
            0,
        )

    def test_put_saves_a_customization_and_get_returns_it(self):
        config = self._config()
        config["title"] = "MY QUOTE"
        saved = self._save(config=config)
        self.assertEqual(saved.status_code, 200, saved.json())
        payload = saved.json()
        self.assertFalse(payload["is_factory"])
        self.assertIsNotNone(payload["id"])
        self.assertEqual(payload["config"]["title"], "MY QUOTE")

        listed = self.client.get(self._template_url("quote")).json()
        self.assertFalse(listed["is_factory"])
        self.assertEqual(listed["id"], payload["id"])
        self.assertEqual(listed["config"]["title"], "MY QUOTE")
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 1)

        # Other document types are untouched: still factory defaults.
        invoice = self.client.get(self._template_url("invoice")).json()
        self.assertTrue(invoice["is_factory"])
        self.assertEqual(invoice["config"]["title"], "INVOICE")

    def test_put_upserts_instead_of_creating_duplicates(self):
        config = self._config()
        config["title"] = "V1"
        first = self._save(config=config).json()
        config["title"] = "V2"
        second = self._save(config=config).json()
        self.assertEqual(second["id"], first["id"])
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 1)
        self.assertEqual(self.client.get(self._template_url()).json()["config"]["title"], "V2")

    def test_put_stores_an_independent_deep_copy(self):
        config = self._config()
        config["title"] = "Copy Me"
        payload = self._save(config=config).json()

        # Mutating the returned value cannot mutate the saved row or the
        # built-in configuration.
        payload["config"]["title"] = "Changed in response"
        self.assertEqual(
            self.client.get(self._template_url()).json()["config"]["title"], "Copy Me"
        )
        self.assertEqual(get_factory_default("quote")["title"], "QUOTE")
        self.assertEqual(
            PrintPreset.objects.get(id=payload["id"]).config["title"], "Copy Me"
        )

    def test_delete_resets_the_template_to_factory(self):
        config = self._config()
        config["title"] = "Temporary"
        saved = self._save(config=config).json()
        self.assertFalse(saved["is_factory"])

        deleted = self.client.delete(self._template_url("quote"))
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 0)

        listed = self.client.get(self._template_url("quote")).json()
        self.assertTrue(listed["is_factory"])
        self.assertIsNone(listed["id"])
        self.assertEqual(listed["config"]["title"], "QUOTE")

    def test_owner_isolation_for_get_put_and_delete(self):
        self._save(config=self._config())

        # Another user always sees their own factory default...
        other = self.other_client.get(self._template_url()).json()
        self.assertTrue(other["is_factory"])
        # ...their own save creates their own row...
        other_saved = self.other_client.put(
            reverse("api_print_template"),
            {"document_type": "quote", "config": {**self._config(), "title": "THEIRS"}},
            format="json",
        )
        self.assertEqual(other_saved.status_code, 200)
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 1)
        self.assertEqual(PrintPreset.objects.filter(owner=self.other_user).count(), 1)
        # ...and their reset does not touch the owner's row.
        self.other_client.delete(self._template_url())
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 1)
        self.assertEqual(
            self.client.get(self._template_url()).json()["config"]["title"], "QUOTE"
        )

    def test_factory_default_has_no_mutating_endpoint(self):
        factory = self.client.get(self._factory_url()).json()
        self.assertEqual(factory["title"], "QUOTE")
        self.assertEqual(self.client.get(self._factory_url()).json(), factory)
        self.assertEqual(validate_config(factory, "quote"), [])

    def _assert_invalid_config(self, config, document_type="quote"):
        response = self._save(document_type=document_type, config=config)
        self.assertEqual(response.status_code, 400, response.json())
        self.assertIn("errors", response.json())
        self.assertEqual(PrintPreset.objects.filter(owner=self.user).count(), 0)

    def test_invalid_config_rejections(self):
        cases = []

        config = self._config()
        config["version"] = 999
        cases.append(config)

        config = self._config()
        config["document_type"] = "invoice"
        cases.append(config)

        config = self._config()
        config["sections"].append({"id": "not-real", "visible": True})
        cases.append(config)

        config = self._config()
        config["fields"]["not-real"] = {"visible": True, "label": None}
        cases.append(config)

        config = self._config()
        config["item_columns"][1]["id"] = config["item_columns"][0]["id"]
        cases.append(config)

        config = self._config()
        config["unknown"] = True
        cases.append(config)

        config = self._config()
        config["fields"]["customer.name"]["label"] = "x" * 81
        cases.append(config)

        config = self._config()
        config["custom_blocks"] = [
            {
                "id": "one",
                "placement": "header_after",
                "title": "x" * 121,
                "content": "ok",
            }
        ]
        cases.append(config)

        config = self._config()
        config["custom_blocks"] = [
            {
                "id": "one",
                "placement": "header_after",
                "title": "ok",
                "content": "x" * 2001,
            }
        ]
        cases.append(config)

        config = self._config()
        config["custom_blocks"] = [
            {
                "id": str(index),
                "placement": "header_after",
                "title": "ok",
                "content": "ok",
            }
            for index in range(9)
        ]
        cases.append(config)

        config = self._config()
        config["custom_blocks"] = [
            {
                "id": "one",
                "placement": "not-real",
                "title": "ok",
                "content": "ok",
            }
        ]
        cases.append(config)

        config = self._config()
        config["fields"]["customer.name"]["unknown"] = False
        cases.append(config)

        for dangerous in (
            "<script>",
            "javascript:alert(1)",
            "<style>",
            "onerror=alert(1)",
            "url(http://evil)",
        ):
            config = self._config()
            config["fields"]["customer.name"]["label"] = dangerous
            cases.append(config)
            config = self._config()
            config["custom_blocks"] = [
                {
                    "id": "one",
                    "placement": "header_after",
                    "title": "ok",
                    "content": dangerous,
                }
            ]
            cases.append(config)

        for config in cases:
            self._assert_invalid_config(config)

    def test_put_requires_document_type_and_config(self):
        missing_type = self.client.put(reverse("api_print_template"), {}, format="json")
        self.assertEqual(missing_type.status_code, 400)
        bad_type = self.client.put(
            reverse("api_print_template"),
            {"document_type": "bad", "config": self._config()},
            format="json",
        )
        self.assertEqual(bad_type.status_code, 400)
        missing_config = self.client.put(
            reverse("api_print_template"), {"document_type": "quote"}, format="json"
        )
        self.assertEqual(missing_config.status_code, 400)

    def test_item_columns_are_free_form(self):
        # Custom column ids and a reduced column set are both valid: the
        # renderer prints a header label and blank cells for unknown ids, so
        # the backend stores the config instead of policing the column set.
        config = self._config()
        config["item_columns"] = [
            {"id": "name", "visible": True, "label": "Product"},
            {"id": "custom-notes", "visible": True, "label": "Notes"},
        ]
        response = self._save(config=config)
        self.assertEqual(response.status_code, 200, response.json())
        stored = response.json()["config"]["item_columns"]
        self.assertEqual(
            [c["id"] for c in stored], ["name", "custom-notes"]
        )

    def test_custom_block_order_defaults_to_zero_when_omitted(self):
        config = self._config()
        config["custom_blocks"] = [
            {
                "id": "notice",
                "placement": "header_after",
                "title": "Notice",
                "content": "Read this",
            }
        ]
        response = self._save(config=config)
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["config"]["custom_blocks"][0]["order"], 0)

    def test_factory_accessors_return_deep_copies_for_all_types(self):
        configs = {doc_type: get_factory_default(doc_type) for doc_type in DOCUMENT_TYPES}
        configs["quote"]["sections"][0]["visible"] = False
        self.assertTrue(get_factory_default("quote")["sections"][0]["visible"])
        all_defaults = self.client.get(self._template_url("invoice")).json()["config"]
        self.assertEqual(all_defaults, get_factory_default("invoice"))
