from django.contrib.auth import get_user_model
from django.test import TestCase

from backend.models import PrintPreset
from backend.services import print_templates
from backend.services.errors import RuleViolation, ValidationFailed


class PrintTemplateServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create(username="template-owner")
        cls.other = users.create(username="template-other")

    def test_factory_configurations_are_independent(self):
        config = print_templates.get_factory_print_template("quote")
        initial = print_templates.get_print_template(self.owner, "quote")
        self.assertEqual(config, initial.config)
        self.assertIsNone(initial.preset)
        config.clear()
        self.assertTrue(print_templates.get_factory_print_template("quote"))

    def test_save_updates_one_owner_row_and_reset_restores_factory(self):
        config = print_templates.get_factory_print_template("quote")
        initial = print_templates.save_print_template(self.owner, "quote", config)
        other = print_templates.save_print_template(self.other, "quote", config)
        updated = print_templates.save_print_template(self.owner, "quote", config)
        self.assertEqual(initial.preset.pk, updated.preset.pk)
        self.assertEqual(print_templates.get_print_template(self.owner, "quote"), updated)
        print_templates.reset_print_template(self.owner, "quote")
        self.assertIsNone(print_templates.get_print_template(self.owner, "quote").preset)
        self.assertTrue(PrintPreset.objects.filter(pk=other.preset.pk).exists())

    def test_invalid_document_type_and_configuration(self):
        with self.assertRaises(RuleViolation):
            print_templates.get_factory_print_template("unknown")
        with self.assertRaisesMessage(RuleViolation, "config is required."):
            print_templates.save_print_template(self.owner, "quote", None)
        with self.assertRaises(ValidationFailed) as caught:
            print_templates.save_print_template(self.owner, "quote", {})
        self.assertTrue(caught.exception.errors)
        self.assertFalse(PrintPreset.objects.exists())
