"""Real tool declarations, validated input and real registry handlers."""
import inspect
import re
from unittest.mock import patch
from django.test import override_settings
from jsonschema import ValidationError
from agent.tools.base import Risk, validate_arguments
from agent.skills import registry
from agent.tools import skill_tools
from agent.tools.skill_tools import TOOLS
from agent.models import SkillFile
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
        self.assertIsInstance(result.content, str)
        self.assertIn('BODY-ORCHID-731', result.content)
        self.assertIn('reference.md', result.content)
        # The file list comes before the body, so a cut body never hides it.
        self.assertLess(result.content.index('reference.md'), result.content.index('BODY-ORCHID-731'))
        self.assertEqual(result.summary, 'Loaded skill "fixture-skill"')
        self.assertEqual(result.refs, ())
        self.assertFalse(result.tainted)
        self.assertNotIn('REFERENCE-AMBER-992', str(result.content))

    def test_read_reference_content(self):
        self.builtin()
        result = self.call('skill_read_file', {'name': 'fixture-skill', 'path': 'reference.md'})
        self.assertFalse(result.is_error)
        self.assertIsInstance(result.content, str)
        self.assertIn('REFERENCE-AMBER-992', result.content)
        self.assertIn('reference.md', result.content)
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


class SkillLegalSizeDeliveryTests(SkillsCase):
    """A legal-size skill (50,000-character body, 200 KB file) is reachable within the
    per-result budget by following the continuation notes (SPEC 10.3, 10.4)."""

    def pages(self, tool, args):
        from agent.tools.base import render_content
        from agent.runtime.limits import effective_limits
        limit = effective_limits().max_tool_result_chars
        texts, offset = [], None
        while True:
            call = args if offset is None else args | {'offset': offset}
            result = self.call(tool, call)
            self.assertFalse(result.is_error, result.content)
            text = render_content(result.content)
            self.assertLessEqual(len(text), limit)  # the dispatcher would not cut it
            texts.append(text)
            match = re.search(r'offset=(\d+)\.\]\s*$', text)
            if not match:
                return texts
            offset = int(match.group(1))
            self.assertLess(len(texts), 200)

    @staticmethod
    def payload(text, marker):
        """The slice between the header line starting with marker and the trailing note."""
        text = text.split('\n', 1)[1] if not text.startswith(marker) else text
        lines = text.split('\n')
        start = next(i for i, line in enumerate(lines) if line.startswith(marker))
        body = '\n'.join(lines[start + 1:])
        return re.sub(r'\n\n\[[^\[\]]*offset=\d+\.\]\s*$', '', body)

    def test_a_50000_character_body_is_fully_reachable_and_lists_files_first(self):
        body = ''.join(f'{i:05d} line of instructions\n' for i in range(2000))[:50_000]
        row = self.stored(body=body)
        SkillFile.objects.create(skill=row, path='refs/late.md', content='x')
        texts = self.pages('skill_load', {'name': 'fixture-skill'})
        self.assertGreater(len(texts), 1)
        self.assertIn('reference.md', texts[0])
        self.assertIn('refs/late.md', texts[0])
        self.assertLess(texts[0].index('refs/late.md'), texts[0].index('00000 line'))
        self.assertEqual(''.join(self.payload(t, 'Instructions') for t in texts), body)

    def test_a_200_kb_file_is_fully_reachable(self):
        content = ''.join(f'{i:07d}|' for i in range(200 * 1024 // 8))
        self.stored().files.update(content=content)
        texts = self.pages('skill_read_file', {'name': 'fixture-skill', 'path': 'reference.md'})
        self.assertGreater(len(texts), 5)
        self.assertEqual(''.join(self.payload(t, 'File') for t in texts), content)

    def test_notes_say_how_much_is_left_and_how_to_continue(self):
        self.stored(body='b' * 45_000)
        first = self.pages('skill_load', {'name': 'fixture-skill'})[0]
        self.assertRegex(first, r'\d+ characters remain')
        self.assertIn('skill_load', first.rsplit('[', 1)[1])
        self.assertIn('offset=', first.rsplit('[', 1)[1])

    @override_settings(AGENT={'LIMITS': {'max_tool_result_chars': 1500}})
    def test_pages_follow_a_smaller_configured_budget(self):
        body = ''.join(f'{i:05d}\n' for i in range(3000))
        self.stored(body=body)
        texts = self.pages('skill_load', {'name': 'fixture-skill'})
        self.assertGreater(len(texts), 10)
        self.assertEqual(''.join(self.payload(t, 'Instructions') for t in texts), body)

    def test_limit_argument_and_offset_past_the_end(self):
        self.stored(body='0123456789')
        result = self.call('skill_load', {'name': 'fixture-skill', 'limit': 4})
        self.assertIn('0123', result.content)
        self.assertNotIn('4567', result.content)
        self.assertIn('offset=4', result.content)
        past = self.call('skill_load', {'name': 'fixture-skill', 'offset': 99})
        self.assertTrue(past.is_error)
        self.assertIn('10', str(past.content))


class SkillReadFileSkillMdTests(SkillsCase):
    def test_reading_skill_md_is_an_error_that_points_to_skill_load(self):
        self.stored(name='stored')
        self.builtin('builtin')
        for name in ('stored', 'builtin'):
            with self.subTest(name=name):
                result = self.call('skill_read_file', {'name': name, 'path': 'SKILL.md'})
                self.assertTrue(result.is_error)
                self.assertIn('skill_load', str(result.content))
                self.assertIn('reference.md', str(result.content))
                self.assertNotIn('BODY-ORCHID-731', str(result.content))
