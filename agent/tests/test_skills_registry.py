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
        with self.assertLogs('agent', level='ERROR') as logs:  # the broken one is reported
            infos = registry.builtin_skills()
        self.assertIn('invalid', logs.output[0])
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


class SkillIndexBudgetTests(SkillsCase):
    def many(self, count, description='Describes when to use this skill.'):
        from agent.models import Skill
        Skill.objects.bulk_create([Skill(name=f'skill-{i:03d}', description=description,
                                         created_by=self.staff) for i in range(count)])

    def test_index_is_capped_by_count_and_says_how_many_were_left_out(self):
        self.many(130)
        lines = registry.skill_index().splitlines()
        self.assertEqual(lines[:100], [f'skill-{i:03d}: Describes when to use this skill.'
                                       for i in range(100)])
        self.assertEqual(len(lines), 101)
        self.assertIn('30 more', lines[100])
        self.assertIn('skill_load', lines[100])

    def test_index_is_capped_by_characters(self):
        from django.test import override_settings
        self.many(50, description='d' * 200)
        with override_settings(AGENT={'SKILLS': {'max_index_chars': 1000}}):
            text = registry.skill_index()
        listed = [line for line in text.splitlines() if line.startswith('skill-')]
        self.assertTrue(0 < len(listed) < 10)
        self.assertLessEqual(sum(len(line) + 1 for line in listed), 1000)
        self.assertIn(f'{50 - len(listed)} more', text.splitlines()[-1])

    def test_limits_come_from_agent_conf_and_exact_fit_has_no_note(self):
        from django.test import override_settings
        self.many(3)
        with override_settings(AGENT={'SKILLS': {'max_index_skills': 3}}):
            self.assertNotIn('more', registry.skill_index())
        with override_settings(AGENT={'SKILLS': {'max_index_skills': 2}}):
            lines = registry.skill_index().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertIn('1 more', lines[2])

    def test_disabled_and_masked_skills_do_not_use_the_budget(self):
        self.many(5)
        self.builtin('skill-000')  # masked by the stored row of the same name
        self.stored(name='skill-hidden', enabled=False)
        self.assertEqual(len(registry.skill_index().splitlines()), 5)

    def test_index_does_not_load_reference_files(self):
        self.many(20)
        settings = AgentSettings.load()
        with self.assertNumQueries(1):
            registry.skill_index(settings=settings)

    def test_listing_for_management_is_not_capped(self):
        self.many(130)
        self.assertEqual(len(registry.list_skills()), 130)


class BrokenBuiltinTests(SkillsCase):
    def broken(self, folder_name, text):
        folder = registry.BUILTIN_DIR / folder_name
        folder.mkdir()
        (folder / 'SKILL.md').write_text(text, encoding='utf-8')

    def test_a_broken_builtin_is_logged_with_its_folder_and_the_others_still_load(self):
        self.builtin('good-one')
        self.broken('no-front-matter', 'just text')
        self.broken('wrong-name', '---\nname: other\ndescription: d\n---\nbody')
        with self.assertLogs('agent', level='ERROR') as logs:
            names = [info.name for info in registry.builtin_skills()]
        self.assertEqual(names, ['good-one'])
        text = '\n'.join(logs.output)
        self.assertIn('no-front-matter', text)
        self.assertIn('wrong-name', text)
        self.assertNotIn('good-one', text)
        self.assertEqual(len(logs.records), 2)
        self.assertTrue(all(record.name == 'agent' for record in logs.records))

    def test_an_unreadable_builtin_reference_is_logged(self):
        folder = self.builtin('good-one')
        (folder / 'binary.md').write_bytes(b'\xff\xfe\x00')
        with self.assertLogs('agent', level='ERROR') as logs:
            self.assertEqual(registry.builtin_skills(), [])
        self.assertIn('good-one', logs.output[0])

    def test_healthy_builtins_log_nothing(self):
        self.builtin('good-one')
        with self.assertNoLogs('agent', level='WARNING'):
            self.assertEqual(len(registry.builtin_skills()), 1)


class BuiltinReferenceContainmentTests(SkillsCase):
    """read_file's own containment check, with a built-in that loads fine (the listing and
    the bundle validation cannot be what refuses the escape)."""

    def test_a_reference_that_becomes_an_escaping_symlink_is_refused_by_read_file(self):
        folder = self.builtin()
        self.assertEqual(registry.load_skill('fixture-skill').files, ('reference.md',))
        outside = self.root / 'outside.md'
        outside.write_text('OUTSIDE-SECRET', encoding='utf-8')
        try:
            (folder / 'escape.md').symlink_to(outside)
        except OSError as error:
            self.skipTest(f'Symlink creation unavailable: {error.__class__.__name__}')
        with patch.object(registry, '_builtin_bundle',
                          side_effect=AssertionError('read_file must not rely on bundle validation')):
            with self.assertRaises(registry.SkillNotFound) as error:
                registry.read_file('fixture-skill', 'escape.md')
            self.assertEqual(registry.read_file('fixture-skill', 'reference.md'), 'REFERENCE-AMBER-992')
        self.assertNotIn('OUTSIDE-SECRET', str(error.exception))

    def test_a_directory_symlink_to_outside_cannot_be_read_through(self):
        folder = self.builtin()
        registry.load_skill('fixture-skill')
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'secret.md').write_text('OUTSIDE-SECRET', encoding='utf-8')
        try:
            (folder / 'refs').symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f'Symlink creation unavailable: {error.__class__.__name__}')
        with self.assertRaises(registry.SkillNotFound):
            registry.read_file('fixture-skill', 'refs/secret.md')

    def test_containment_is_checked_even_when_the_listing_names_the_path(self):
        folder = self.builtin()
        outside = self.root / 'outside.md'
        outside.write_text('OUTSIDE-SECRET', encoding='utf-8')
        try:
            (folder / 'escape.md').symlink_to(outside)
        except OSError as error:
            self.skipTest(f'Symlink creation unavailable: {error.__class__.__name__}')
        with patch.object(registry, '_builtin_file_paths', return_value=['escape.md', 'reference.md']):
            with self.assertRaises(registry.SkillNotFound):
                registry.read_file('fixture-skill', 'escape.md')

    def test_skill_md_is_not_a_reference_and_points_to_skill_load(self):
        self.builtin('builtin')
        self.stored(name='stored')
        for name in ('builtin', 'stored'):
            for path in ('SKILL.md', 'skill.md', 'refs/SKILL.md'):
                with self.subTest(name=name, path=path), self.assertRaises(registry.SkillNotFound) as error:
                    registry.read_file(name, path)
                self.assertIn('skill_load', str(error.exception))
                self.assertIn('reference.md', str(error.exception))
                self.assertNotIn('BODY-ORCHID-731', str(error.exception))
