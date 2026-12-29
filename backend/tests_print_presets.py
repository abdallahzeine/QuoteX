"""API and schema coverage for the backend print template feature.

One editable template per (user, document_type): GET returns the effective
config (saved or factory), PUT upserts the user's customization, and DELETE
resets it back to the factory default.  Users cannot add or remove templates.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from backend.models import PrintPreset
from backend.print_presets.defaults import get_factory_default
from backend.print_presets.schema import (
    CONFIG_VERSION,
    DOCUMENT_TYPES,
    FIELD_IDS,
    ITEM_COLUMN_IDS,
    SECTION_IDS,
    printed,
    STYLE_CHOICES,
)
from backend.print_presets.validation import validate_config
from main.frontend_views import serve_frontend

def by_id(items):
    return {item["id"]: item for item in items}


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
    def _config(document_type="quote"):
        return get_factory_default(document_type)

    def _save(self, document_type="quote", config=None, client=None):
        if client is None:
            client = self.client
        body = {"document_type": document_type}
        if config is not None:
            body["config"] = config
        return client.put(reverse("api_print_template"), body, format="json")

    def test_factory_defaults_for_all_document_types(self):
        expected = {
            # title, number label, customer label, due label, due days
            "quote": ("Quotation", "Quote no.", "Prepared for", "Valid until", 14),
            "delivery_note": (
                "Delivery Note", "Delivery no.", "Deliver to", "Due date", None
            ),
        }
        terms = {
            "quote": "This quote is valid for {days} days from the issue date.",
            "delivery_note": "",
        }
        for document_type, values in expected.items():
            title, number_label, customer_label, due_label, due_days = values
            response = self.client.get(self._template_url(document_type))
            self.assertEqual(response.status_code, 200)
            config = response.json()["config"]
            self.assertEqual(validate_config(config, document_type), [])
            self.assertEqual(config["version"], 2)
            self.assertEqual(config["document_type"], document_type)
            self.assertEqual(config["title"], title)
            self.assertEqual(config["number_label"], number_label)
            sections = by_id(config["sections"])
            self.assertEqual(
                [section["id"] for section in config["sections"]],
                list(printed(SECTION_IDS, document_type)),
            )
            self.assertEqual(sections["customer"]["label"], customer_label)
            self.assertEqual(sections["header"]["visible"], True)
            self.assertEqual(
                sections["signature"]["visible"], document_type == "delivery_note"
            )
            self.assertEqual("totals" in sections, document_type == "quote")
            self.assertEqual(set(config["fields"]), set(printed(FIELD_IDS, document_type)))
            self.assertEqual(config["fields"]["doc.due_date"]["label"], due_label)
            self.assertEqual(
                config["fields"]["doc.due_date"]["visible"],
                document_type == "quote",
            )
            columns = by_id(config["item_columns"])
            self.assertEqual(list(columns), list(printed(ITEM_COLUMN_IDS, document_type)))
            self.assertFalse(columns["manufacturer"]["visible"])
            if document_type == "quote":
                self.assertNotIn("doc.reference", config["fields"])
                self.assertNotIn("receiver_line", config)
                self.assertEqual(config["currency"], "SAR")
                self.assertTrue(columns["unit_price"]["visible"])
                self.assertTrue(columns["total_price"]["visible"])
            else:
                self.assertTrue(config["fields"]["doc.reference"]["visible"])
                self.assertEqual(config["receiver_line"], 0)
                self.assertNotIn("currency", config)
                self.assertNotIn("unit_price", columns)
                self.assertNotIn("totals.total", config["fields"])
            self.assertEqual(
                config["style"],
                {
                    "theme": "modern",
                    "accent_color": None,
                    "font": "theme",
                    "page_size": "a4",
                    "density": "comfortable",
                    "table_style": "line",
                    "header_layout": "logo-left",
                    "logo_size": "medium",
                    "running_header": True,
                },
            )
            self.assertEqual(config["due_days"], due_days)
            self.assertEqual(config["terms_text"], terms[document_type])
            self.assertEqual(config["footer_text"], "")
            self.assertEqual(config["watermark"], "")
            self.assertEqual(
                config["signature_labels"], ["Received by", "Signature", "Date"]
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
        note = self.client.get(self._template_url("delivery_note")).json()
        self.assertTrue(note["is_factory"])
        self.assertEqual(note["config"]["title"], "Delivery Note")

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
        self.assertEqual(get_factory_default("quote")["title"], "Quotation")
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
        self.assertEqual(listed["config"]["title"], "Quotation")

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
            self.client.get(self._template_url()).json()["config"]["title"], "Quotation"
        )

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
        config["document_type"] = "delivery_note"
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

        for key, value in (
            ("version", 1),
            ("version", True),
            ("currency", "x" * 9),
            ("currency", None),
            ("due_days", -1),
            ("due_days", 366),
            ("due_days", True),
            ("due_days", 14.5),
            ("due_days", "14"),
            ("terms_text", "x" * 2001),
            ("terms_text", None),
            ("footer_text", "x" * 201),
            ("watermark", "x" * 41),
            ("signature_labels", []),
            ("signature_labels", ["a", "b", "c", "d", "e"]),
            ("signature_labels", "Signature"),
            ("signature_labels", ["x" * 81]),
            ("signature_labels", [None]),
            ("style", None),
            ("currency", "<b>"),
            ("terms_text", "<script>"),
            ("footer_text", "url(http://evil)"),
            ("watermark", "javascript:alert(1)"),
            ("signature_labels", ["onerror=alert(1)"]),
        ):
            cases.append({**self._config(), key: value})

        for key, value in (
            *((choice_key, "not-real") for choice_key in STYLE_CHOICES),
            ("theme", ["modern"]),
            ("accent_color", "red"),
            ("accent_color", "#fff"),
            ("accent_color", "#12345g"),
            ("accent_color", "#123456\n"),
            ("accent_color", 123456),
            ("running_header", 1),
            ("unknown", True),
        ):
            config = self._config()
            config["style"][key] = value
            cases.append(config)

        for key in self._config():
            config = self._config()
            del config[key]
            cases.append(config)

        config = self._config()
        del config["style"]["density"]
        cases.append(config)

        config = self._config()
        del config["fields"]["totals.tax"]
        cases.append(config)

        config = self._config()
        del config["sections"][4]
        cases.append(config)

        for config in cases:
            self._assert_invalid_config(config)

    def test_rejection_messages_name_the_problem(self):
        config = self._config()
        config["due_days"] = True
        config["style"]["accent_color"] = "blue"
        del config["fields"]["doc.due_date"]
        self.assertEqual(
            validate_config(config, "quote"),
            [
                "fields is missing: doc.due_date",
                "style.accent_color must be a #rrggbb colour or null",
                "due_days must be an integer from 0 to 365, or null",
            ],
        )

    def test_boundary_values_and_optional_nulls_are_accepted(self):
        config = self._config()
        config["style"]["accent_color"] = "#A1b2C3"
        config["currency"] = "x" * 8
        config["due_days"] = 0
        config["terms_text"] = "x" * 2000
        config["footer_text"] = "x" * 200
        config["watermark"] = "x" * 40
        config["signature_labels"] = ["x" * 80]
        config["sections"][0]["label"] = None
        self.assertEqual(validate_config(config, "quote"), [])
        config["due_days"] = 365
        config["signature_labels"] = ["a", "b", "c", "d"]
        response = self._save(config=config)
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["config"], {**config, "custom_blocks": []})
        self.assertEqual(response.json()["config_version"], 2)

    def test_each_type_refuses_what_it_cannot_print(self):
        def refused(document_type, change):
            config = self._config(document_type)
            change(config)
            self.assertNotEqual(validate_config(config, document_type), [])
            response = self._save(document_type, config=config)
            self.assertEqual(response.status_code, 400, config)

        shown = {"visible": True, "label": None}
        block = {"id": "b", "placement": "totals_after", "title": "T", "content": "C"}
        for change in (
            lambda c: c["sections"].append({"id": "totals", "visible": False}),
            lambda c: c["fields"].update({"totals.total": shown}),
            lambda c: c["item_columns"].append({"id": "unit_price", "visible": False, "label": "P"}),
            lambda c: c["custom_blocks"].append(block),
            lambda c: c.update(currency="SAR"),
            lambda c: c.update(receiver_line=3),
            lambda c: c.update(receiver_line=-1),
            lambda c: c.update(receiver_line=True),
        ):
            refused("delivery_note", change)
        for change in (
            lambda c: c["fields"].update({"doc.reference": shown}),
            lambda c: c.update(receiver_line=0),
        ):
            refused("quote", change)

        config = self._config("delivery_note")
        config["receiver_line"] = 2
        self.assertEqual(self._save("delivery_note", config=config).status_code, 200)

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
        configs["quote"]["style"]["theme"] = "vivid"
        configs["quote"]["signature_labels"].append("Stamp")
        fresh = get_factory_default("quote")
        self.assertTrue(fresh["sections"][0]["visible"])
        self.assertEqual(fresh["style"]["theme"], "modern")
        self.assertEqual(len(fresh["signature_labels"]), 3)
        all_defaults = self.client.get(self._template_url("delivery_note")).json()["config"]
        self.assertEqual(all_defaults, get_factory_default("delivery_note"))

    def test_a_row_of_another_config_version_counts_as_no_customization(self):
        PrintPreset.objects.create(
            owner=self.user,
            document_type="quote",
            config={"version": CONFIG_VERSION - 1},
            config_version=CONFIG_VERSION - 1,
        )
        payload = self.client.get(self._template_url("quote")).json()
        self.assertTrue(payload["is_factory"])
        self.assertIsNone(payload["id"])
        self.assertEqual(payload["config"], get_factory_default("quote"))


class FrontendContentTypeTests(SimpleTestCase):
    def test_pdf_engine_and_font_files_get_their_content_types(self):
        expected = {
            "engine.wasm": "application/wasm",
            "font.woff2": "font/woff2",
            "font.woff": "font/woff",
        }
        with TemporaryDirectory() as dist, override_settings(FRONTEND_DIST_DIR=dist):
            for name, content_type in expected.items():
                Path(dist, name).write_bytes(b"x")
                response = serve_frontend(RequestFactory().get(f"/{name}"), name)
                self.assertEqual(response["Content-Type"], content_type)
                response.close()
