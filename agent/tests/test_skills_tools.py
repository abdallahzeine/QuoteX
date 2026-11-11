"""Real tool declarations, validated input and real registry handlers."""
from jsonschema import ValidationError
from agent.tools.base import Risk, validate_arguments
from agent.tools.skill_tools import TOOLS
from agent.tests.skills_support import SkillsCase


class SkillToolTests(SkillsCase):
    def test_declarations_read_source_and_schema_limits(self):
        self.assertEqual({t.name for t in TOOLS}, {'skill_load', 'skill_read_file'})
        for tool in TOOLS:
            self.assertEqual((tool.risk, tool.source, tool.taints), (Risk.READ, 'skill', False))
            invalid = [{'name': 'Upper'}, {'name': 'x', 'extra': True}, {}]
            if tool.name == 'skill_read_file':
                invalid += [{'name': 'x', 'path': ''}, {'name': 'x', 'path': 'a' * 256}]
            for args in invalid:
                with self.subTest(tool=tool.name, args=args), self.assertRaises(ValidationError):
                    validate_arguments(tool.input_schema, args)

    def test_load_content_summary_and_no_erp_refs(self):
        self.stored()
        result = self.call('skill_load', {'name': 'fixture-skill'})
        self.assertFalse(result.is_error)
        self.assertEqual(result.content, {'name': 'fixture-skill', 'body': 'BODY-ORCHID-731',
                                          'files': ['reference.md']})
        self.assertEqual(result.summary, 'Loaded skill "fixture-skill"')
        self.assertEqual(result.refs, ())
        self.assertFalse(result.tainted)
        self.assertNotIn('REFERENCE-AMBER-992', str(result.content))

    def test_read_reference_content(self):
        self.builtin()
        result = self.call('skill_read_file', {'name': 'fixture-skill', 'path': 'reference.md'})
        self.assertFalse(result.is_error)
        self.assertEqual(result.content, {'name': 'fixture-skill', 'path': 'reference.md',
                                          'content': 'REFERENCE-AMBER-992'})
        self.assertEqual(result.refs, ())

    def test_unknown_disabled_missing_unsafe_errors_are_results(self):
        self.stored(name='available')
        self.stored(name='disabled', enabled=False)
        cases = [('skill_load', {'name': 'unknown'}, 'available'),
                 ('skill_load', {'name': 'disabled'}, 'available'),
                 ('skill_read_file', {'name': 'available', 'path': 'missing'}, 'reference.md'),
                 ('skill_read_file', {'name': 'available', 'path': '../outside'}, ''),
                 ('skill_read_file', {'name': 'disabled', 'path': 'reference.md'}, 'available')]
        for name, args, available in cases:
            with self.subTest(tool=name, args=args):
                result = self.call(name, args)
                self.assertTrue(result.is_error)
                self.assertIn(available, str(result.content))
                self.assertNotIn('BODY-ORCHID-731', str(result.content))
                self.assertNotIn('REFERENCE-AMBER-992', str(result.content))
