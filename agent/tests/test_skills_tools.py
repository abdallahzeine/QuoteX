"""Real tool declarations, validated input and real registry handlers."""
import inspect
from unittest.mock import patch
from jsonschema import ValidationError
from agent.tools.base import Risk, validate_arguments
from agent.skills import registry
from agent.tools import skill_tools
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


class SkillRuntimeReadCostTests(SkillsCase):
    """Run-time reads need the body and file names only (SPEC 10.4)."""

    def test_runtime_reads_do_not_parse_stored_metadata(self):
        self.stored(metadata_yaml='tags: [unclosed')
        with patch('agent.skills._yaml.load_mapping', side_effect=AssertionError('metadata parsed')):
            loaded = self.call('skill_load', {'name': 'fixture-skill'})
            read = self.call('skill_read_file', {'name': 'fixture-skill', 'path': 'reference.md'})
        self.assertFalse(loaded.is_error)
        self.assertFalse(read.is_error)

    def test_stored_skill_never_scans_builtins_and_builtin_is_read_once(self):
        self.builtin('builtin')
        self.stored(name='stored')
        with patch.object(registry, 'builtin_skills', wraps=registry.builtin_skills) as scan, \
             patch.object(registry, '_builtin_bundle', wraps=registry._builtin_bundle) as read:
            for name in ('skill_load', 'skill_read_file'):
                args = {'name': 'stored'} | ({'path': 'reference.md'} if name == 'skill_read_file' else {})
                self.assertFalse(self.call(name, args).is_error)
            self.assertEqual((scan.call_count, read.call_count), (0, 0))
            self.assertFalse(self.call('skill_load', {'name': 'builtin'}).is_error)
            self.assertEqual((scan.call_count, read.call_count), (0, 1))
            read.reset_mock()
            self.assertFalse(self.call('skill_read_file', {'name': 'builtin', 'path': 'reference.md'}).is_error)
            self.assertEqual(scan.call_count, 0)
            self.assertLessEqual(read.call_count, 1)

    def test_tool_module_uses_only_public_registry_names(self):
        source = inspect.getsource(skill_tools)
        self.assertNotRegex(source, r'registry\._\w')
