"""Management-only tests are expected green before phase 5; runtime bridges are red."""
from django.utils import timezone
from rest_framework.test import APIClient
from agent.memory.store import KeywordMemoryStore
from agent.models import AgentSettings, MemoryItem
from agent.runtime.context import system_parts
from agent.tests.memory_support import MemoryCase, isolate_unrelated, note
from agent.tests.support import make_conversation
from agent.tests.test_memory_tools import SECRET

BASE = '/api/agent/memory/'


class MemoryApiTests(MemoryCase):
    def setUp(self):
        super().setUp()
        isolate_unrelated(self)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_crud_filters_pin_disable_and_bulk_delete_own(self):
        response = self.client.post(BASE, {'title': 'عمّان crates', 'content': 'violet',
                                         'kind': 'preference'}, format='json')
        self.assertEqual(response.status_code, 201)
        pk = response.data['id']
        shared = note(None, scope='workspace')
        private = note(self.other)
        agent = note(self.user, source='agent', kind='instruction')
        for query, expected in (({'search': 'عمّان'}, {pk}), ({'source': 'agent'}, {agent.pk}),
                                ({'kind': 'instruction'}, {agent.pk}),
                                ({'scope': 'workspace'}, {shared.pk})):
            self.assertEqual({row['id'] for row in self.client.get(BASE, query).data['results']}, expected)
        response = self.client.patch(f'{BASE}{pk}/', {'pinned': True, 'enabled': False}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.data['pinned'], response.data['enabled']), (True, False))
        self.assertIn(pk, {r['id'] for r in self.client.get(BASE).data['results']})
        self.assertEqual(self.client.delete(BASE).status_code, 400)
        self.assertEqual(self.client.delete(BASE+'?scope=user').status_code, 204)
        self.assertEqual(set(MemoryItem.objects.values_list('id', flat=True)), {shared.pk, private.pk})

    def test_staff_shared_crud_and_private_isolation(self):
        private = note(self.user)
        self.client.force_authenticate(self.staff)
        response = self.client.post(BASE, {'scope': 'workspace', 'title': 'Shared',
                                         'content': 'fixture', 'kind': 'fact'}, format='json')
        self.assertEqual(response.status_code, 201)
        pk = response.data['id']
        self.assertIsNone(MemoryItem.objects.get(pk=pk).owner)
        self.assertEqual(self.client.patch(f'{BASE}{pk}/', {'title': 'Edited'}, format='json').status_code, 200)
        self.assertNotIn(private.pk, {r['id'] for r in self.client.get(BASE).data['results']})
        self.assertEqual(self.client.patch(f'{BASE}{private.pk}/', {'pinned': True}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(f'{BASE}{private.pk}/').status_code, 404)
        self.assertEqual(self.client.delete(f'{BASE}{pk}/').status_code, 204)

    def test_validation_and_immutable_identity_provenance(self):
        row = note(self.user, source='agent', source_conversation=self.conversation)
        for data in ({'scope': 'workspace'}, {'owner': self.other.pk}, {'source': 'user'},
                     {'source_conversation': None}, {'title': 'x'*121}, {'content': 'x'*2001},
                     {'kind': 'unknown'}, {'title': ''}, {'unexpected': True}):
            with self.subTest(data=data):
                before = MemoryItem.objects.values().get(pk=row.pk)
                self.assertEqual(self.client.patch(f'{BASE}{row.pk}/', data, format='json').status_code, 400)
                self.assertEqual(MemoryItem.objects.values().get(pk=row.pk), before)
        self.assertEqual(self.client.post(BASE, {'scope': 'workspace', 'title': 'shared'}, format='json').status_code, 403)

    def test_secret_refusal_in_both_fields_and_merged_state(self):
        row = note(self.user)
        for field in ('title', 'content'):
            self.assertEqual(self.client.post(BASE, {'title': 'safe', field: SECRET}, format='json').status_code, 400)
            before = MemoryItem.objects.values().get(pk=row.pk)
            self.assertEqual(self.client.patch(f'{BASE}{row.pk}/', {field: SECRET}, format='json').status_code, 400)
            self.assertEqual(MemoryItem.objects.values().get(pk=row.pk), before)
        MemoryItem.objects.filter(pk=row.pk).update(content=SECRET)
        before = MemoryItem.objects.values().get(pk=row.pk)
        self.assertEqual(self.client.patch(f'{BASE}{row.pk}/', {'pinned': True}, format='json').status_code, 400)
        self.assertEqual(MemoryItem.objects.values().get(pk=row.pk), before)

    def test_disabled_manageable_but_absent_from_runtime_and_api_edits_refresh_context(self):
        row = note(self.user, pinned=True)
        def prompt():
            return '\n'.join(p.text for p in system_parts(make_conversation(self.user),
                             settings=AgentSettings.load(), now=timezone.now()))
        self.assertIn(row.content, prompt())
        self.assertEqual(self.client.patch(f'{BASE}{row.pk}/', {'content': 'Gold crate fixture'}, format='json').status_code, 200)
        self.assertIn('Gold crate fixture', prompt())
        self.assertNotIn(row.content, prompt())
        self.assertEqual(self.client.patch(f'{BASE}{row.pk}/', {'enabled': False}, format='json').status_code, 200)
        self.assertNotIn('Gold crate fixture', prompt())
        self.assertEqual(KeywordMemoryStore().search(self.user, 'crate'), [])
        self.assertIn(row.pk, {r['id'] for r in self.client.get(BASE).data['results']})
        self.assertEqual(self.client.delete(f'{BASE}{row.pk}/').status_code, 204)
