"""SKILL.md contracts, Unicode limits and untrusted YAML boundaries."""
import datetime
from unittest.mock import patch
from django.test import SimpleTestCase
from agent.skills.parser import (parse_skill_md, render_skill_md, validate_skill,
                                 SkillFormatError)
from agent.tests.skills_support import markdown, parsed


def front(extra):
    return '---\nname: safe\ndescription: safe\n' + extra + '\n---\nBody'


class SkillParserTests(SimpleTestCase):
    def test_bom_crlf_and_stripping(self):
        result = parse_skill_md('\ufeff' + markdown(description='"  Explain quotes  "',
                                    body='\n  Instructions العربية 😀  \n').replace('\n', '\r\n'))
        self.assertEqual(result, parsed(description='Explain quotes', body='Instructions العربية 😀'))

    def test_metadata_and_roundtrip_do_not_require_yaml_formatting(self):
        skill = parsed(description='Prices: tax #1', body='First\n---\nSecond',
                       metadata={'license': 'MIT', 'tags': ['quotes', 'عربي'],
                                 'extra': {'revision': 2, 'active': True}})
        self.assertEqual(parse_skill_md(render_skill_md(skill)), skill)

    def test_empty_body_is_valid(self):
        self.assertEqual(parse_skill_md(markdown(body='   ')).body, '')

    def test_character_limits_count_unicode_not_utf8_bytes(self):
        skill = parsed(description='😀' * 1024, body='ع' * 50000)
        validate_skill(skill)
        self.assertEqual(parse_skill_md(render_skill_md(skill)), skill)

    def test_name_boundary(self):
        validate_skill(parsed(name='a' * 64))
        validate_skill(parsed(name='0-a'))

    def test_python_tag_cannot_execute(self):
        text = '---\nname: safe\ndescription: safe\nextra: !!python/object/apply:os.system ["echo forbidden"]\n---\nBody'
        with patch('os.system', side_effect=AssertionError('YAML executed code')) as execute:
            with self.assertRaises(SkillFormatError):
                parse_skill_md(text)
            execute.assert_not_called()

    def test_deep_or_recursive_metadata_is_rejected(self):
        for extra in ('extra: &self [*self]', 'extra: ' + '[' * 160 + '0' + ']' * 160):
            with self.subTest(extra=extra[:30]), self.assertRaises(SkillFormatError):
                parse_skill_md(front(extra))

    def test_alias_and_event_budgets_are_enforced_before_construction(self):
        # Only the event loop catches these: the constructed value would be small and shallow.
        too_many_aliases = 'a: &a x\n' + ''.join(f'k{i}: *a\n' for i in range(51))
        too_many_events = 'items: [' + ', '.join(['1'] * 10100) + ']'
        for extra in (too_many_aliases, too_many_events):
            with self.subTest(extra=extra[:20]), patch('yaml.safe_load',
                    side_effect=AssertionError('constructed before the guards ran')):
                with self.assertRaises(SkillFormatError):
                    parse_skill_md(front(extra))

    def test_merge_key_chain_is_rejected_before_any_expansion(self):
        lines = ['m0: &m0 {a: 1}'] + [f'm{i}: &m{i} {{<<: [*m{i - 1}, *m{i - 1}]}}'
                                      for i in range(1, 21)]
        with patch('yaml.constructor.SafeConstructor.flatten_mapping',
                   side_effect=AssertionError('merge keys were expanded')):
            with self.assertRaises(SkillFormatError) as error:
                parse_skill_md(front('\n'.join(lines)))
        self.assertIn('merge', str(error.exception).lower())

    def test_every_spelling_of_a_merge_key_is_rejected(self):
        for extra in ('base: &b {a: 1}\nx:\n  <<: *b', 'x:\n  !!merge "<<": {a: 1}',
                      'base: &b {a: 1}\n<<: *b'):
            with self.subTest(extra=extra), self.assertRaises(SkillFormatError):
                parse_skill_md(front(extra))

    def test_plain_yaml_features_still_round_trip(self):
        # A quoted "<<" is an ordinary string key; anchors and aliases of values stay valid.
        skill = parsed(metadata={'<<': 'quoted', 'tags': ['a', 'b'], 'when': datetime.date(2026, 1, 2),
                                 'nested': {'ok': True, 'n': 1.5}})
        self.assertEqual(parse_skill_md(render_skill_md(skill)), skill)
        self.assertEqual(parse_skill_md(front('base: &b [1, 2]\ncopy: *b')).metadata,
                         {'base': [1, 2], 'copy': [1, 2]})

def invalid_text(text):
    def test(self):
        with self.assertRaises(SkillFormatError) as error:
            parse_skill_md(text)
        self.assertTrue(str(error.exception))
    return test


for label, text in {
    'no_opening': 'name: safe\ndescription: safe\n---\nBody',
    'no_closing': '---\nname: safe\ndescription: safe',
    'sequence': '---\n- name\n- description\n---\nBody',
    'scalar': '---\nhello\n---\nBody', 'null': '---\nnull\n---\nBody',
    'malformed': '---\nname: [broken\n---\nBody',
    'missing_name': '---\ndescription: safe\n---\nBody',
    'missing_description': '---\nname: safe\n---\nBody',
    'numeric_name': '---\nname: 123\ndescription: safe\n---\nBody',
    'mapping_description': '---\nname: safe\ndescription: {a: b}\n---\nBody',
}.items():
    setattr(SkillParserTests, 'test_reject_' + label, invalid_text(text))


def invalid_value(changes):
    def test(self):
        with self.assertRaises(SkillFormatError):
            validate_skill(parsed(**changes))
    return test


for label, changes in {
    'uppercase': {'name': 'Upper'}, 'underscore': {'name': 'not_valid'},
    'path': {'name': '../safe'}, 'empty_name': {'name': ''},
    'long_name': {'name': 'a' * 65}, 'newline_name': {'name': 'safe\n'},
    'blank_description': {'description': '  \n '},
    'long_description': {'description': '😀' * 1025},
    'long_body': {'body': 'ع' * 50001},
}.items():
    setattr(SkillParserTests, 'test_validate_' + label, invalid_value(changes))
