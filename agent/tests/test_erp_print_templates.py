"""Print template tools: per-user saved layouts, the factory default and the reset."""

from backend.payloads.print_templates import print_template_payload
from backend.services import print_templates

from agent.tests.erp_support import ErpTestCase
from agent.tests.support import make_user

DOCUMENT_TYPES = ("quote", "sales_order", "delivery_note", "invoice")
URL = "/settings/print-templates/"
BAD_TYPE = "document_type must be one of: quote, sales_order, delivery_note, invoice."


class PrintTemplateTestCase(ErpTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other = make_user()

    def factory(self, document_type="quote"):
        return print_templates.get_factory_print_template(document_type)

    def edited(self, document_type="quote", title="Price Offer"):
        config = self.factory(document_type)
        config["title"] = title
        return config

    def saved(self, user=None, document_type="quote", title="Price Offer"):
        return print_templates.save_print_template(
            user or self.user, document_type, self.edited(document_type, title))

    def assert_template_ref(self, result, document_type):
        ref, = result.refs
        self.assertEqual((ref.kind, ref.id, ref.url), ("print_template", document_type, URL))
        self.assertTrue(ref.label)


class PrintTemplateGetTests(PrintTemplateTestCase):
    def test_returns_the_factory_default_when_nothing_is_saved(self):
        for document_type in DOCUMENT_TYPES:
            result = self.call("print_template_get", {"document_type": document_type})
            template = print_templates.get_print_template(self.user, document_type)
            self.assert_success(result, document_type)
            self.assertEqual(result.content, print_template_payload(template))
            self.assertTrue(result.content["is_factory"])
            self.assertIsNone(result.content["id"])
            self.assertEqual(result.content["config"], self.factory(document_type))
            self.assertEqual(result.content["config"]["document_type"], document_type)
            self.assert_template_ref(result, document_type)
        self.assert_uses({"print_template_get": (
            "print_templates.get_print_template", "print_templates.get_factory_print_template")})

    def test_returns_the_users_saved_layout(self):
        preset = self.saved().preset
        result = self.call("print_template_get", {"document_type": "quote"})
        template = print_templates.get_print_template(self.user, "quote")
        self.assert_success(result, "quote")
        self.assertEqual(result.content, print_template_payload(template))
        self.assertFalse(result.content["is_factory"])
        self.assertEqual(result.content["id"], preset.id)
        self.assertEqual(result.content["config"]["title"], "Price Offer")
        self.assert_template_ref(result, "quote")

    def test_factory_flag_ignores_the_saved_layout(self):
        self.saved()
        result = self.call("print_template_get", {"document_type": "quote", "factory": True})
        self.assert_success(result, "quote")
        self.assertEqual(result.content, {"document_type": "quote",
                                          "config": self.factory(), "is_factory": True})
        self.assertNotEqual(result.content["config"]["title"], "Price Offer")
        self.assert_template_ref(result, "quote")

    def test_factory_false_is_the_same_as_leaving_it_out(self):
        self.saved()
        explicit = self.call("print_template_get", {"document_type": "quote", "factory": False})
        default = self.call("print_template_get", {"document_type": "quote"})
        self.assertEqual(explicit.content, default.content)
        self.assertFalse(explicit.content["is_factory"])

    def test_layouts_belong_to_their_user(self):
        self.saved(self.other, title="Other's title")
        mine = self.call("print_template_get", {"document_type": "quote"})
        theirs = self.call("print_template_get", {"document_type": "quote"}, user=self.other)
        self.assertTrue(mine.content["is_factory"])
        self.assertEqual(theirs.content["config"]["title"], "Other's title")

    def test_an_unknown_document_type_is_an_error_result(self):
        # The schema enum stops this before the handler in a run; the handler must still
        # return an error result, not raise.
        for factory in (False, True):
            result = self.call("print_template_get", {"document_type": "receipt",
                                                      "factory": factory}, validate=False)
            self.assert_error(result, BAD_TYPE)


class PrintTemplateSaveTests(PrintTemplateTestCase):
    def test_saves_a_changed_layout_for_the_user(self):
        result = self.call("print_template_save", {"document_type": "invoice",
                                                   "config": self.edited("invoice", "Tax Invoice")})
        saved = print_templates.get_print_template(self.user, "invoice")
        self.assert_success(result, "invoice")
        self.assertEqual(result.content, print_template_payload(saved))
        self.assertFalse(result.content["is_factory"])
        self.assertEqual(saved.config["title"], "Tax Invoice")
        self.assertEqual(saved.preset.owner_id, self.user.id)
        self.assert_template_ref(result, "invoice")
        self.assertTrue(print_templates.get_print_template(self.other, "invoice").preset is None)
        self.assert_uses({"print_template_save": ("print_templates.save_print_template",)})

    def test_saving_again_updates_the_same_layout(self):
        first = self.call("print_template_save", {"document_type": "quote",
                                                  "config": self.edited(title="One")})
        second = self.call("print_template_save", {"document_type": "quote",
                                                   "config": self.edited(title="Two")})
        self.assertEqual(first.content["id"], second.content["id"])
        self.assertEqual(print_templates.get_print_template(self.user, "quote")
                         .config["title"], "Two")

    def test_the_result_shows_what_was_stored_including_defaults(self):
        config = self.edited()
        config["custom_blocks"] = [{"id": "thanks", "placement": "items_after",
                                    "title": "Thanks", "content": "Thank you."}]
        result = self.call("print_template_save", {"document_type": "quote", "config": config})
        self.assertFalse(result.is_error, result.content)
        self.assertEqual(result.content["config"]["custom_blocks"][0]["order"], 0)
        stored = print_templates.get_print_template(self.user, "quote").config
        self.assertEqual(stored["custom_blocks"][0]["order"], 0)

    def test_an_incomplete_config_returns_the_validator_errors_and_saves_nothing(self):
        result = self.call("print_template_save", {"document_type": "quote", "config": {}})
        self.assert_error(result, "Invalid print template configuration.")
        self.assertIn("config is missing required key: version", result.content["details"])
        self.assertIsNone(print_templates.get_print_template(self.user, "quote").preset)

    def test_a_config_for_another_document_type_is_refused(self):
        result = self.call("print_template_save", {"document_type": "quote",
                                                   "config": self.factory("invoice")})
        self.assert_error(result, "Invalid print template configuration.")
        self.assertIn("document_type does not match the requested document type",
                      result.content["details"])
        self.assertIsNone(print_templates.get_print_template(self.user, "quote").preset)

    def test_markup_in_a_label_is_refused_and_keeps_the_saved_layout(self):
        self.saved(title="Keep me")
        result = self.call("print_template_save", {"document_type": "quote",
                                                   "config": self.edited(title="<b>Bold</b>")})
        self.assert_error(result, "Invalid print template configuration.")
        self.assertTrue(result.content["details"])
        self.assertEqual(print_templates.get_print_template(self.user, "quote")
                         .config["title"], "Keep me")

    def test_an_unknown_document_type_is_an_error_result(self):
        result = self.call("print_template_save", {"document_type": "receipt",
                                                   "config": self.factory()}, validate=False)
        self.assert_error(result, BAD_TYPE)


class PrintTemplateResetTests(PrintTemplateTestCase):
    def test_reset_discards_the_saved_layout_and_returns_the_factory_one(self):
        self.saved()
        result = self.call("print_template_reset", {"document_type": "quote"})
        template = print_templates.get_print_template(self.user, "quote")
        self.assert_success(result, "quote")
        self.assertIsNone(template.preset)
        self.assertEqual(result.content, print_template_payload(template))
        self.assertTrue(result.content["is_factory"])
        self.assertEqual(result.content["config"], self.factory())
        self.assert_template_ref(result, "quote")
        self.assert_uses({"print_template_reset": ("print_templates.reset_print_template",
                                                  "print_templates.get_print_template")})

    def test_reset_keeps_other_document_types_and_other_users(self):
        self.saved()
        self.saved(document_type="invoice", title="Tax Invoice")
        self.saved(self.other, title="Other's title")
        self.call("print_template_reset", {"document_type": "quote"})
        self.assertEqual(print_templates.get_print_template(self.user, "invoice")
                         .config["title"], "Tax Invoice")
        self.assertEqual(print_templates.get_print_template(self.other, "quote")
                         .config["title"], "Other's title")

    def test_reset_with_nothing_saved_is_not_an_error(self):
        result = self.call("print_template_reset", {"document_type": "delivery_note"})
        self.assertFalse(result.is_error, result.content)
        self.assertTrue(result.content["is_factory"])

    def test_an_unknown_document_type_is_an_error_result(self):
        result = self.call("print_template_reset", {"document_type": "receipt"},
                           validate=False)
        self.assert_error(result, BAD_TYPE)
