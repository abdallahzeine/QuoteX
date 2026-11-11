"""Real HTTP adapters plus real skill services; no service return values are faked."""
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from rest_framework.test import APIClient
from agent.models import AgentSettings, Skill
from agent.skills import registry
from agent.tests.skills_support import SkillsCase, markdown


class SkillHttpTests(SkillsCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.staff)

    def req(self, method, path='', data=None):
        return getattr(self.client, method)('/api/agent/skills/'+path, data, format='json')

    def create(self):
        response = self.req('post', data={'name': 'fixture-skill', 'description': 'Fixture instructions',
            'body': 'BODY-ORCHID-731', 'files': [{'path': 'reference.md', 'content': 'REFERENCE-AMBER-992'}]})
        self.assertEqual(response.status_code, 201)
        return Skill.objects.get(pk=response.json()['id'])

    def upload(self, text=None):
        return self.client.post('/api/agent/skills/import/',
            {'file': SimpleUploadedFile('SKILL.md', (text or markdown()).encode(), content_type='text/plain')},
            format='multipart')

    def test_staff_crud_preserves_author_and_replaces_files(self):
        row = self.create()
        self.assertEqual(row.created_by, self.staff)
        response = self.req('patch', f'{row.pk}/', {'body': 'edited', 'enabled': False,
                      'files': [{'path': 'new.md', 'content': 'new'}]})
        self.assertEqual(response.status_code, 200)
        row.refresh_from_db()
        self.assertEqual((row.body, row.enabled), ('edited', False))
        self.assertEqual(list(row.files.values_list('path', flat=True)), ['new.md'])
        self.assertEqual(self.req('patch', f'{row.pk}/', {'enabled': True}).status_code, 200)
        self.assertEqual(self.req('delete', f'{row.pk}/').status_code, 204)
        self.assertFalse(Skill.objects.exists())
        self.assertFalse(row.files.exists())

    def test_read_user_can_detail_list_export_disabled_but_runtime_cannot_load(self):
        row = self.stored(enabled=False)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.req('get', f'{row.pk}/').status_code, 200)
        listing = self.req('get')
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()[0]['enabled'], False)
        response = self.req('get', f'{row.pk}/export/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/zip')
        self.assertIn('fixture-skill.zip', response['Content-Disposition'])
        with self.assertRaises(registry.SkillNotFound):
            registry.load_body(row.name)

    def test_anonymous_and_nonstaff_boundaries(self):
        row = self.stored()
        for actor in (None, self.user):
            self.client.force_authenticate(actor)
            for method, path, data in [('post', '', {}), ('patch', f'{row.pk}/', {'enabled': False}),
                ('delete', f'{row.pk}/', None), ('patch', 'builtin/fixture-skill/', {'enabled': False}),
                ('post', 'import/', {})]:
                with self.subTest(actor=bool(actor), method=method, path=path):
                    self.assertEqual(self.req(method, path, data).status_code, 403)
            if actor is None:
                for path in ('', f'{row.pk}/', f'{row.pk}/export/'):
                    self.assertEqual(self.req('get', path).status_code, 403)
        row.refresh_from_db()
        self.assertTrue(row.enabled)

    def test_validation_failure_preserves_existing_body_and_files(self):
        row = self.stored()
        for files in ([{'path': '../outside', 'content': 'bad'}],
                      [{'path': 'same', 'content': 'one'}, {'path': 'same', 'content': 'two'}],
                      [{'path': 'text', 'content': 'bad\x00binary'}]):
            response = self.req('patch', f'{row.pk}/', {'body': 'changed', 'files': files})
            self.assertEqual(response.status_code, 400)
            row.refresh_from_db()
            self.assertEqual(row.body, 'BODY-ORCHID-731')
            self.assertEqual(list(row.files.values_list('path', flat=True)), ['reference.md'])

    def test_edit_database_failure_rolls_back_body_and_deleted_files(self):
        row = self.stored()
        with patch('agent.api.serializers_facilities.SkillSerializer.store_files',
                   side_effect=DatabaseError('fixture failure')):
            with self.assertRaises(DatabaseError):
                self.req('patch', f'{row.pk}/', {'body': 'changed', 'files': []})
        row.refresh_from_db()
        self.assertEqual(row.body, 'BODY-ORCHID-731')
        self.assertEqual(row.files.count(), 1)

    def test_import_and_duplicate_import_validation(self):
        self.assertEqual(self.upload().status_code, 201)
        self.assertEqual(self.upload().status_code, 400)
        self.assertEqual(Skill.objects.get().created_by, self.staff)
        self.assertEqual(Skill.objects.count(), 1)

    def test_bad_import_is_400_without_rows(self):
        response = self.upload('invalid SKILL.md')
        self.assertEqual(response.status_code, 400)
        self.assertIn('file', response.json())
        self.assertFalse(Skill.objects.exists())

    def test_missing_upload_already_validated(self):
        self.assertEqual(self.req('post', 'import/', {}).status_code, 400)

    def test_builtin_disable_and_stored_override_management(self):
        self.builtin()
        self.assertEqual(self.req('patch', 'builtin/fixture-skill/', {'enabled': False}).status_code, 200)
        self.assertIn('fixture-skill', AgentSettings.load().disabled_builtin_skills)
        self.assertEqual(registry.skill_index(), '')
        row = self.create()
        self.assertEqual(registry.load_body(row.name), row.body)
        self.assertEqual(self.req('patch', f'{row.pk}/', {'enabled': False}).status_code, 200)
        self.assertEqual(self.req('patch', 'builtin/fixture-skill/', {'enabled': True}).status_code, 200)
        self.assertEqual(registry.skill_index(), '')  # disabled stored override still masks builtin
        self.assertEqual(self.req('delete', f'{row.pk}/').status_code, 204)
        self.assertIn('fixture-skill:', registry.skill_index())

    def test_import_safe_yaml_metadata_exports_after_editor_patch(self):
        from agent.skills.importer import read_upload
        text = markdown().replace('---\nBODY',
            'date: 2026-11-11\nvalues: !!set {a: null, b: null}\n---\nBODY')
        response = self.upload(text)
        self.assertEqual(response.status_code, 201)
        pk = response.json()['id']
        self.assertEqual(self.req('patch', f'{pk}/', {'body': 'edited'}).status_code, 200)
        exported = self.req('get', f'{pk}/export/')
        bundle = read_upload('out.zip', exported.content)
        import datetime
        self.assertEqual(bundle.skill.metadata,
                         {'date': datetime.date(2026, 11, 11), 'values': {'a', 'b'}})
        self.assertEqual(bundle.skill.body, 'edited')

    def test_editor_validates_canonical_skill_bytes_and_reference_paths(self):
        from django.test import override_settings
        row = self.create()
        with override_settings(AGENT={'SKILLS': {'max_file_bytes': 80}}):
            self.assertEqual(self.req('patch', f'{row.pk}/', {'body': 'a' * 81}).status_code, 400)
        for path in ('ref\x00.md', './ref.md', 'refs/SKILL.md', 'ref//x.md'):
            self.assertEqual(self.req('patch', f'{row.pk}/',
                {'files': [{'path': path, 'content': 'text'}]}).status_code, 400)

    def test_unknown_builtin_404(self):
        self.assertEqual(self.req('patch', 'builtin/unknown/', {'enabled': False}).status_code, 404)

    def test_corrupt_stored_metadata_is_400_on_export_and_patch_not_500(self):
        row = self.stored(metadata_yaml='tags: [unclosed')
        for response in (self.req('get', f'{row.pk}/export/'),
                         self.req('patch', f'{row.pk}/', {'body': 'edited'})):
            self.assertEqual(response.status_code, 400)
            self.assertIn('metadata', str(response.json()).lower())
        row.refresh_from_db()
        self.assertEqual(row.body, 'BODY-ORCHID-731')
        # ... and it never stops the run-time load.
        self.assertEqual(registry.load_body(row.name), 'BODY-ORCHID-731')

    def test_post_to_a_skill_detail_is_405_for_staff(self):
        row = self.stored()
        response = self.req('post', f'{row.pk}/', {'name': 'other', 'description': 'x'})
        self.assertEqual(response.status_code, 405)
        self.assertNotIn('POST', response['Allow'])
        self.assertEqual(Skill.objects.count(), 1)

    def test_upload_cap_has_headroom_for_zip_container_but_is_still_bounded(self):
        from django.test import override_settings
        from zipfile import ZIP_STORED
        from agent.tests.skills_support import archive
        text = markdown().rstrip('\n').encode()
        total = len(text) + 900
        stored = archive([('SKILL.md', text), ('refs/a.md', 'a' * 900)], compression=ZIP_STORED)
        oversized = archive([('SKILL.md', text)]) + b'\0' * (400 * 1024)

        def post(data):
            return self.client.post('/api/agent/skills/import/',
                {'file': SimpleUploadedFile('fixture.zip', data)}, format='multipart')
        with override_settings(AGENT={'SKILLS': {'max_total_bytes': total}}):
            self.assertGreater(len(stored), total)
            self.assertEqual(post(stored).status_code, 201)
            response = post(oversized)
            self.assertEqual(response.status_code, 400)
            self.assertIn('file', response.json())

    def test_editor_normalises_the_body_like_import_so_export_reimports_identically(self):
        from agent.skills.importer import read_upload
        payload = {'name': 'fixture-skill', 'description': 'Fixture instructions',
                   'body': '\r\n\r\n  First line\r\n    indented\r\n\r\n  \n'}
        response = self.req('post', data=payload)
        self.assertEqual(response.status_code, 201)
        row = Skill.objects.get()
        self.assertEqual(response.json()['body'], row.body)
        exported = read_upload('out.zip', self.req('get', f'{row.pk}/export/').content)
        self.assertEqual(exported.skill.body, row.body)
        self.assertEqual(row.body, 'First line\n    indented')
        self.assertEqual(self.req('patch', f'{row.pk}/', {'body': '\n edited \n'}).json()['body'], 'edited')

    def test_body_and_description_caps_come_from_agent_conf(self):
        from django.test import override_settings
        base = {'name': 'fixture-skill', 'description': 'Fixture instructions', 'body': 'b' * 10}
        with override_settings(AGENT={'SKILLS': {'max_body_chars': 10, 'max_description_chars': 20}}):
            self.assertEqual(self.req('post', data=base).status_code, 201)
            for key in ('body', 'description'):
                response = self.req('post', data=base | {'name': 'other-' + key, key: 'x' * 21})
                self.assertEqual(response.status_code, 400)
                self.assertIn(key, response.json())
        with override_settings(AGENT={'SKILLS': {'max_body_chars': 60_000, 'max_description_chars': 2_000,
                                                 'max_file_bytes': 300_000}}):
            big = base | {'name': 'big-one', 'body': 'b' * 55_000, 'description': 'd' * 1_500}
            self.assertEqual(self.req('post', data=big).status_code, 201)

    def test_editor_rejects_unsafe_names_and_case_duplicates(self):
        from agent.tests.test_skills_importer import BAD_NAMES, GOOD_NAMES
        row = self.create()
        for label, path in BAD_NAMES.items():
            with self.subTest(label=label):
                response = self.req('patch', f'{row.pk}/', {'files': [{'path': path, 'content': 'x'}]})
                self.assertEqual(response.status_code, 400)
        dup = [{'path': 'Refs/A.md', 'content': '1'}, {'path': 'refs/a.md', 'content': '2'}]
        self.assertEqual(self.req('patch', f'{row.pk}/', {'files': dup}).status_code, 400)
        ok = [{'path': path, 'content': 'x'} for path in GOOD_NAMES]
        self.assertEqual(self.req('patch', f'{row.pk}/', {'files': ok}).status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.files.count(), len(GOOD_NAMES))

    def test_post_to_a_skill_detail_is_refused_for_every_caller(self):
        row = self.stored()
        for actor, expected in ((None, 403), (self.user, 403), (self.staff, 405)):
            self.client.force_authenticate(actor)
            with self.subTest(actor=bool(actor), expected=expected):
                self.assertEqual(self.req('post', f'{row.pk}/', {}).status_code, expected)

    def test_editor_file_count_boundary_is_50(self):
        row = self.create()
        files = lambda n: [{'path': f'f{i}.md', 'content': 'x'} for i in range(n)]
        self.assertEqual(self.req('patch', f'{row.pk}/', {'files': files(50)}).status_code, 200)
        self.assertEqual(self.req('patch', f'{row.pk}/', {'files': files(51)}).status_code, 400)
        self.assertEqual(self.req('post', data={'name': 'too-many', 'description': 'd',
                                                'files': files(51)}).status_code, 400)
        row.refresh_from_db()
        self.assertEqual(row.files.count(), 50)

    def test_editor_total_bytes_boundary_counts_skill_md_and_files(self):
        from django.test import override_settings
        from agent.skills.parser import render_skill_md
        row = self.create()
        skill_md = len(render_skill_md(registry.management_bundle(row.name).skill).encode())
        files = [{'path': 'a.md', 'content': 'a' * 100}, {'path': 'b.md', 'content': 'b' * 100}]
        for total, expected in ((skill_md + 200, 200), (skill_md + 199, 400)):
            with self.subTest(total=total), override_settings(AGENT={'SKILLS': {'max_total_bytes': total}}):
                self.assertEqual(self.req('patch', f'{row.pk}/', {'files': files}).status_code, expected)
        row.refresh_from_db()
        self.assertEqual(row.files.count(), 2)

    def test_editor_per_file_bytes_boundary_is_in_bytes_not_characters(self):
        from django.test import override_settings
        row = self.create()
        with override_settings(AGENT={'SKILLS': {'max_file_bytes': 300}}):
            ok = [{'path': 'a.md', 'content': 'ع' * 150}]
            over = [{'path': 'a.md', 'content': 'ع' * 151}]
            self.assertEqual(self.req('patch', f'{row.pk}/', {'files': ok}).status_code, 200)
            self.assertEqual(self.req('patch', f'{row.pk}/', {'files': over}).status_code, 400)
