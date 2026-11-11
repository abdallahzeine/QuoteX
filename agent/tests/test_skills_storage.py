"""Atomic storage, metadata persistence and management export contracts."""
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile
from django.db import DatabaseError
from agent.models import AgentSettings, Skill, SkillFile
from agent.skills import importer, registry
from agent.tests.skills_support import SkillsCase, parsed


class SkillStorageTests(SkillsCase):
    def test_save_bundle_creates_files_author_and_enabled_default(self):
        row = importer.save_bundle(importer.SkillBundle(parsed(), {'refs/a.md': 'عربي'}), user=self.staff)
        row.refresh_from_db()
        self.assertEqual((row.name, row.description, row.body),
                         ('fixture-skill', 'Fixture instructions', 'BODY-ORCHID-731'))
        self.assertEqual(row.created_by, self.staff)
        self.assertTrue(row.enabled)
        self.assertEqual(list(row.files.values_list('path', 'content')), [('refs/a.md', 'عربي')])

    def test_duplicate_fails_without_replacing(self):
        row = self.stored(enabled=False)
        with self.assertRaises(importer.SkillImportError):
            importer.save_bundle(importer.SkillBundle(parsed(body='changed')), user=self.user)
        row.refresh_from_db()
        self.assertEqual(row.body, 'BODY-ORCHID-731')
        self.assertFalse(row.enabled)
        self.assertEqual(row.files.count(), 1)
        self.assertEqual(Skill.objects.count(), 1)

    def test_explicit_replace_removes_old_files(self):
        self.stored()
        row = importer.save_bundle(importer.SkillBundle(parsed(body='replacement'),
                                   {'new.md': 'new text'}), user=self.staff, replace=True)
        self.assertEqual(Skill.objects.count(), 1)
        self.assertEqual(row.body, 'replacement')
        self.assertEqual(list(row.files.values_list('path', flat=True)), ['new.md'])

    def test_invalid_replacement_rolls_back(self):
        self.stored()
        before = self.snapshot()
        with self.assertRaises(importer.SkillImportError):
            importer.save_bundle(importer.SkillBundle(parsed(body='changed'),
                                  {'../outside': 'bad'}), user=self.staff, replace=True)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / 'outside').exists())

    def test_invalid_new_bundle_leaves_no_rows(self):
        with self.assertRaises(importer.SkillImportError):
            importer.save_bundle(importer.SkillBundle(parsed(), {'../outside': 'bad'}), user=self.staff)
        self.assertFalse(Skill.objects.exists())
        self.assertFalse(SkillFile.objects.exists())

    def test_uploaded_script_survives_storage_and_read_as_inert_text(self):
        from agent.tests.skills_support import archive, markdown
        import sys
        script = 'raise RuntimeError("uploaded script executed")'
        with patch('os.system', side_effect=AssertionError('executed')), \
             patch('subprocess.Popen', side_effect=AssertionError('spawned')):
            bundle = importer.read_upload('fixture.zip', archive([
                ('SKILL.md', markdown()), ('skill_inert_upload.py', script)]))
            row = importer.save_bundle(bundle, user=self.staff)
            self.assertEqual(registry.read_file(row.name, 'skill_inert_upload.py'), script)
        self.assertNotIn('skill_inert_upload', sys.modules)

    def test_failed_file_save_rolls_back_new_and_replaced_skill(self):
        # A SQL execution hook covers bulk_create AND individual inserts.
        from django.db import connection
        def fail_files(execute, sql, params, many, context):
            if sql.lstrip().upper().startswith('INSERT') and 'agent_skill_file' in sql.lower():
                raise DatabaseError('fixture file insert failed')
            return execute(sql, params, many, context)
        for replace in (False, True):
            if replace:
                self.stored()
            before = self.snapshot()
            with self.subTest(replace=replace), connection.execute_wrapper(fail_files):
                with self.assertRaises((DatabaseError, importer.SkillImportError)):
                    importer.save_bundle(importer.SkillBundle(parsed(body='changed'), {'new': 'text'}),
                                         user=self.staff, replace=replace)
            self.assertEqual(self.snapshot(), before)

    def test_export_stored_enabled_and_disabled_roundtrip(self):
        for enabled in (True, False):
            row = self.stored(name='enabled' if enabled else 'disabled', enabled=enabled,
                              body='تعليمات 😀')
            self.check_export(row.name, row.body)

    def test_export_builtin_and_stored_override(self):
        folder = self.builtin()
        path = folder / 'SKILL.md'
        path.write_text(path.read_text(encoding='utf-8').replace(
            '---\nBODY', 'license: MIT\n---\nBODY'), encoding='utf-8')
        settings = AgentSettings.load()
        settings.disabled_builtin_skills = ['fixture-skill']
        settings.save()
        self.check_export('fixture-skill', 'BODY-ORCHID-731', metadata={'license': 'MIT'})
        row = self.stored(body='stored override', enabled=False)
        self.check_export(row.name, row.body)

    def test_export_unknown_raises_contract_error(self):
        with self.assertRaises(registry.SkillNotFound):
            importer.export_zip('missing')

    def test_export_rejects_unsafe_stored_file(self):
        row = self.stored()
        SkillFile.objects.create(skill=row, path='../escape', content='unsafe')
        # Existing corrupt DB rows cannot become unsafe downloadable archives.
        with self.assertRaises((importer.SkillImportError, registry.SkillNotFound)):
            importer.export_zip(row.name)

    def check_export(self, name, body, *, metadata=None):
        data = importer.export_zip(name)
        with ZipFile(BytesIO(data)) as output:
            self.assertEqual(set(output.namelist()), {name+'/SKILL.md', name+'/reference.md'})
            self.assertEqual(output.read(name+'/reference.md').decode('utf-8'), 'REFERENCE-AMBER-992')
        bundle = importer.read_upload('export.zip', data)
        self.assertEqual((bundle.skill.name, bundle.skill.body), (name, body))
        if metadata is not None:
            # Extra YAML is preserved for both builtin and stored sources.
            self.assertEqual(bundle.skill.metadata, metadata)
        self.assertEqual(bundle.files['reference.md'], 'REFERENCE-AMBER-992')

    def test_replacement_keeps_pk_author_and_disabled_state_and_replaces_metadata(self):
        row = self.stored(enabled=False)
        replacement = importer.save_bundle(importer.SkillBundle(
            parsed(body='changed', metadata={'revision': 2}), {'new.md': 'new'}),
            user=self.user, replace=True)
        self.assertEqual(replacement.pk, row.pk)
        self.assertEqual(replacement.created_by, self.staff)
        self.assertFalse(replacement.enabled)
        exported = importer.read_upload('out.zip', importer.export_zip(row.name))
        self.assertEqual(exported.skill.metadata, {'revision': 2})
        self.assertEqual(exported.files, {'new.md': 'new'})

    def test_safe_yaml_types_survive_stored_export(self):
        import datetime
        metadata = {'date': datetime.date(2026, 11, 11), 'binary': b'abc',
                    'set': {'a', 'b'}, 'nested': {1: [True, None, 2.5]}}
        row = importer.save_bundle(importer.SkillBundle(parsed(metadata=metadata)), user=self.staff)
        result = importer.read_upload('out.zip', importer.export_zip(row.name))
        self.assertEqual(result.skill.metadata, metadata)

    def test_safe_ordered_pairs_survive_storage_without_type_loss(self):
        from agent.skills.parser import parse_skill_md
        text = ('---\nname: fixture-skill\ndescription: Fixture instructions\n'
                'ordered: !!omap [{first: 1}, {second: 2}]\n'
                'pairs: !!pairs [{a: 1}, {a: 2}, {? [x, y]: z}]\n---\nBody')
        skill = parse_skill_md(text)
        row = importer.save_bundle(importer.SkillBundle(skill), user=self.staff)
        result = importer.read_upload('out.zip', importer.export_zip(row.name))
        self.assertEqual(result.skill.metadata, skill.metadata)
        self.assertIsInstance(result.skill.metadata['ordered'][0], tuple)

    def snapshot(self):
        return (list(Skill.objects.order_by('pk').values()),
                list(SkillFile.objects.order_by('pk').values()))
