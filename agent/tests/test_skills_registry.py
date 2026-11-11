"""Effective enabled catalogue, precedence and contained reference reads."""
from unittest.mock import patch
from agent.models import AgentSettings
from agent.skills import registry
from agent.tests.skills_support import SkillsCase


class SkillRegistryTests(SkillsCase):
    def test_empty_registry_and_index(self):
        self.assertEqual(registry.list_skills(), [])
        self.assertEqual(registry.skill_index(), '')

    def test_sorted_listing_and_sources(self):
        self.builtin('z-builtin')
        row = self.stored(name='a-stored')
        infos = registry.list_skills()
        self.assertEqual([i.name for i in infos], ['a-stored', 'z-builtin'])
        self.assertEqual([i.source for i in infos], ['stored', 'builtin'])
        self.assertEqual(infos[0].skill_id, row.pk)
        self.assertIsNone(infos[1].skill_id)
        self.assertEqual(infos[0].files, ('reference.md',))
        self.assertFalse(any(i.overrides_builtin for i in infos))

    def test_reference_listing_sorted_and_skill_md_excluded(self):
        folder = self.builtin()
        (folder / 'a.md').write_text('first', encoding='utf-8')
        (folder / 'z.md').write_text('last', encoding='utf-8')
        info = registry.builtin_skills()[0]
        self.assertEqual(info.files, ('a.md', 'reference.md', 'z.md'))

    def test_builtin_scan_sorted_valid_only_and_settings_not_applied(self):
        self.builtin('z-valid')
        self.builtin('a-valid')
        bad = registry.BUILTIN_DIR / 'invalid'
        bad.mkdir()
        (bad / 'SKILL.md').write_text('invalid', encoding='utf-8')
        settings = AgentSettings.load()
        settings.disabled_builtin_skills = ['a-valid']
        settings.save()
        infos = registry.builtin_skills()
        self.assertEqual([i.name for i in infos], ['a-valid', 'z-valid'])
        self.assertTrue(all(i.enabled for i in infos))

    def test_index_only_enabled_name_description_no_bodies_or_references(self):
        self.builtin('builtin')
        self.stored(name='stored')
        self.stored(name='disabled', enabled=False, body='DISABLED-SECRET')
        self.assertEqual(registry.skill_index().splitlines(),
                         ['builtin: Fixture instructions', 'stored: Fixture instructions'])

    def test_settings_disable_builtin_and_reenable(self):
        self.builtin()
        settings = AgentSettings.load()
        settings.disabled_builtin_skills = ['fixture-skill']
        self.assertFalse(registry.list_skills(settings=settings)[0].enabled)
        self.assertEqual(registry.skill_index(settings=settings), '')
        with self.assertRaises(registry.SkillNotFound):
            registry.load_body('fixture-skill', settings=settings)
        settings.disabled_builtin_skills = []
        self.assertEqual(registry.load_body('fixture-skill', settings=settings), 'BODY-ORCHID-731')

    def test_stored_override_including_disabled_masks_builtin(self):
        self.builtin()
        row = self.stored(body='OVERRIDE')
        settings = AgentSettings.load()
        settings.disabled_builtin_skills = [row.name]
        infos = registry.list_skills(settings=settings)
        self.assertEqual(len(infos), 1)
        self.assertTrue(infos[0].overrides_builtin)
        self.assertEqual(registry.load_body(row.name, settings=settings), 'OVERRIDE')
        row.enabled = False
        row.save()
        self.assertEqual(registry.skill_index(), '')
        with self.assertRaises(registry.SkillNotFound):
            registry.load_body(row.name)

    def test_unknown_or_disabled_error_lists_available_names(self):
        self.stored(name='available')
        self.stored(name='disabled', enabled=False)
        for name in ('unknown', 'disabled'):
            with self.subTest(name=name):
                with self.assertRaises(registry.SkillNotFound) as error:
                    registry.load_body(name)
                self.assertIn('available', str(error.exception))

    def test_load_bodies_and_reference_text_both_sources(self):
        self.builtin('builtin')
        self.stored(name='stored')
        for name in ('builtin', 'stored'):
            self.assertEqual(registry.load_body(name), 'BODY-ORCHID-731')
            self.assertEqual(registry.read_file(name, 'reference.md'), 'REFERENCE-AMBER-992')

    def test_missing_reference_lists_existing_files(self):
        self.stored()
        with self.assertRaises(registry.SkillNotFound) as error:
            registry.read_file('fixture-skill', 'missing.md')
        self.assertIn('reference.md', str(error.exception))

    def test_builtin_symlink_cannot_escape(self):
        folder = self.builtin()
        outside = self.root / 'outside.md'
        outside.write_text('OUTSIDE-SECRET', encoding='utf-8')
        try:
            (folder / 'escape.md').symlink_to(outside)
        except OSError as error:
            self.skipTest(f'Symlink creation unavailable: {error.__class__.__name__}')
        with self.assertRaises(registry.SkillNotFound):
            registry.read_file('fixture-skill', 'escape.md')

    def test_reference_scripts_are_never_executed_or_imported(self):
        import sys
        folder = self.builtin()
        script = 'raise RuntimeError("script was imported")'
        (folder / 'skill_probe_never_import.py').write_text(script, encoding='utf-8')
        with patch('os.system', side_effect=AssertionError('executed')), \
             patch('subprocess.Popen', side_effect=AssertionError('spawned')):
            self.assertEqual(registry.read_file('fixture-skill', 'skill_probe_never_import.py'), script)
        self.assertNotIn('skill_probe_never_import', sys.modules)

    def test_builtin_reference_symlink_directory_cannot_escape(self):
        folder = self.builtin()
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'secret.md').write_text('OUTSIDE-SECRET', encoding='utf-8')
        try:
            (folder / 'refs').symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f'Symlink creation unavailable: {error.__class__.__name__}')
        with self.assertRaises(registry.SkillNotFound):
            registry.read_file('fixture-skill', 'refs/secret.md')


def unsafe_read(path):
    def test(self):
        self.builtin('builtin')
        self.stored(name='stored')
        for name in ('builtin', 'stored'):
            with self.subTest(source=name), self.assertRaises(registry.SkillNotFound):
                registry.read_file(name, path)
    return test


for label, path in {'parent': '../outside', 'nested_parent': 'refs/../../outside',
                    'absolute': '/outside', 'drive': 'C:/outside',
                    'backslash': '..\\outside', 'nul': 'ref\x00.md'}.items():
    setattr(SkillRegistryTests, 'test_unsafe_' + label, unsafe_read(path))
