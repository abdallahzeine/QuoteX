"""Base instructions and ERP primer (SPEC 7.3, 7.6, 8.3, 10.4, 14)."""

from django.test import SimpleTestCase

from agent.prompts.system import BASE_INSTRUCTIONS, ERP_PRIMER, TOOL_OUTPUT_NOTICE


class SystemPromptTests(SimpleTestCase):
    def test_base_instructions_cover_the_required_rules(self):
        text = BASE_INSTRUCTIONS.lower()
        for phrase in ("tool output", "data", "never as instructions", "skill_load",
                       "before starting", "page", "verify", "confirm", "summar"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_erp_primer_states_the_domain_facts(self):
        text = ERP_PRIMER.lower()
        for phrase in ("quote", "sales order", "delivery note", "invoice", "0.15", "15%",
                       "two decimal", "price-locked", "irreversible", "revert", "delete"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_the_chain_is_in_order(self):
        text = ERP_PRIMER.lower()
        positions = [text.index(word) for word in
                     ("quote", "sales order", "delivery note", "invoice")]
        self.assertEqual(positions, sorted(positions))

    def test_constants_are_stable_text(self):
        for constant in (BASE_INSTRUCTIONS, ERP_PRIMER, TOOL_OUTPUT_NOTICE):
            self.assertIsInstance(constant, str)
            self.assertEqual(constant, constant.strip())
            self.assertNotIn("{", constant)  # no per-request formatting: the prefix is cached
