"""Real memory handlers through validated call_tool; failures must preserve all state."""
import json
from django.test import override_settings
from jsonschema import ValidationError
from agent.models import MemoryItem
from agent.security.redact import contains_secret
from agent.tests.memory_support import MemoryCase, note
from agent.tools.memory_tools import SECRET_REFUSED

SECRET = 'sk-fixtureOnlyNeverARealCredential123456'
SAVE = {'title': 'Crate preference', 'content': 'Use violet crates.', 'kind': 'preference'}


class SnapshotStore:
    """Replaceable store returning a cached snapshot, as concurrent readers could see.

    This tests persisted increments without relying on SQLite thread/lock scheduling.
    It is deliberately used only for the store-interface/usage test below.
    """
    rows = ()

    def search(self, user, query, limit=8):
        return list(self.rows[:limit])

    def for_prompt(self, user):
        from agent.memory.selection import PromptMemory
        return PromptMemory()


class MemoryToolsTests(MemoryCase):
    def snapshot(self, row):
        return MemoryItem.objects.values().get(pk=row.pk)

    def assert_success(self, result, row):
        self.assertFalse(result.is_error, result.content)
        self.assertTrue(result.summary.strip())
        self.assertIn(('memory', row.pk, row.title, '/agent/settings/'),
                      [(ref.kind, ref.id, ref.label, ref.url) for ref in result.refs])

    def test_save_defaults_provenance_result_and_partial_update(self):
        result = self.call('memory_save', SAVE)
        row = MemoryItem.objects.get()
        self.assert_success(result, row)
        self.assertEqual((row.owner, row.scope, row.source, row.source_conversation_id),
                         (self.user, 'user', 'agent', self.conversation.pk))
        self.assertEqual((row.title, row.content, row.kind, row.pinned),
                         (SAVE['title'], SAVE['content'], SAVE['kind'], False))
        result = self.call('memory_update', {'memory_id': row.pk, 'pinned': True})
        row.refresh_from_db()
        self.assert_success(result, row)
        self.assertEqual((row.title, row.content, row.kind, row.pinned),
                         (SAVE['title'], SAVE['content'], SAVE['kind'], True))
        result = self.call('memory_update', {'memory_id': row.pk, 'title': 'Standing instruction',
                                           'kind': 'instruction'})
        row.refresh_from_db()
        self.assert_success(result, row)
        self.assertEqual((row.title, row.content, row.kind, row.pinned),
                         ('Standing instruction', SAVE['content'], 'instruction', True))

    def test_update_manual_note_sets_agent_provenance_and_delete_persists(self):
        row = note(self.user)
        result = self.call('memory_update', {'memory_id': row.pk, 'content': 'Use gold crates.'})
        row.refresh_from_db()
        self.assert_success(result, row)
        self.assertEqual((row.source, row.source_conversation_id), ('agent', self.conversation.pk))
        result = self.call('memory_delete', {'memory_id': row.pk})
        self.assert_success(result, row)
        self.assertFalse(MemoryItem.objects.filter(pk=row.pk).exists())

    def test_staff_workspace_write_and_private_isolation(self):
        result = self.call('memory_save', SAVE | {'scope': 'workspace'}, user=self.staff)
        shared = MemoryItem.objects.get(scope='workspace')
        self.assertIsNone(shared.owner)
        self.assert_success(result, shared)
        private = note(self.other)
        for actor, row in ((self.user, shared), (self.staff, private), (self.user, private)):
            for name, args in (('memory_update', {'content': 'changed'}), ('memory_delete', {})):
                with self.subTest(actor=actor.pk, name=name, row=row.pk):
                    before = self.snapshot(row)
                    result = self.call(name, {'memory_id': row.pk} | args, user=actor)
                    self.assertTrue(result.is_error)
                    self.assertEqual(self.snapshot(row), before)
        self.assertFalse(self.call('memory_update', {'memory_id': shared.pk, 'pinned': True},
                                   user=self.staff).is_error)
        self.assertFalse(self.call('memory_delete', {'memory_id': shared.pk}, user=self.staff).is_error)

    def test_nonstaff_cannot_create_workspace_and_missing_ids_are_errors(self):
        self.assertTrue(self.call('memory_save', SAVE | {'scope': 'workspace'}).is_error)
        self.assertFalse(MemoryItem.objects.exists())
        for name, args in (('memory_update', {'title': 'missing'}), ('memory_delete', {})):
            self.assertTrue(self.call(name, {'memory_id': 999999} | args).is_error)

    def test_secret_refusal_in_title_content_and_merged_update_has_no_mutation(self):
        self.assertTrue(contains_secret(SECRET))
        for field in ('title', 'content'):
            with self.subTest(operation='save', field=field):
                result = self.call('memory_save', SAVE | {field: SECRET})
                self.assertTrue(result.is_error)
                self.assertIn(SECRET_REFUSED, json.dumps(result.content))
                self.assertFalse(MemoryItem.objects.exists())
        row = note(self.user)
        for field in ('title', 'content'):
            before = self.snapshot(row)
            result = self.call('memory_update', {'memory_id': row.pk, field: SECRET})
            self.assertTrue(result.is_error)
            self.assertIn(SECRET_REFUSED, json.dumps(result.content))
            self.assertEqual(self.snapshot(row), before)
        # Legacy unsafe data must also be refused when an unrelated field changes.
        for field in ('title', 'content'):
            MemoryItem.objects.filter(pk=row.pk).update(**({'title': 'safe', 'content': 'safe'} | {field: SECRET}))
            before = self.snapshot(row)
            result = self.call('memory_update', {'memory_id': row.pk, 'pinned': True})
            self.assertTrue(result.is_error)
            self.assertIn(SECRET_REFUSED, json.dumps(result.content))
            self.assertEqual(self.snapshot(row), before)

    def test_schema_rejects_bad_sizes_types_ids_and_immutable_fields(self):
        cases = [('memory_save', SAVE | {field: value}) for field, value in
                 [('title', ''), ('title', 't'*121), ('content', ''), ('content', 'c'*2001),
                  ('kind', 'unknown'), ('scope', 'other'), ('pinned', 1), ('title', None)]]
        cases += [('memory_update', args) for args in
                  ({'memory_id': 1}, {'memory_id': 0, 'title': 'x'},
                   {'memory_id': '1', 'pinned': True}, {'memory_id': 1, 'scope': 'workspace'},
                   {'memory_id': 1, 'owner': self.other.pk}, {'memory_id': 1, 'source': 'user'})]
        cases += [('memory_search', {'query': ''}), ('memory_search', {'query': 'x', 'limit': 21}),
                  ('memory_search', {'query': 'x'*201}), ('memory_delete', {'memory_id': -1})]
        for name, args in cases:
            with self.subTest(name=name, args=args), self.assertRaises(ValidationError):
                self.call(name, args)
        self.assertFalse(MemoryItem.objects.exists())

    def test_maximum_valid_sizes_are_saved(self):
        result = self.call('memory_save', SAVE | {'title': 'ع'*120, 'content': '🟣'*2000})
        self.assertFalse(result.is_error)
        row = MemoryItem.objects.get()
        self.assertEqual((len(row.title), len(row.content)), (120, 2000))

    def test_search_returns_full_records_refs_and_updates_only_returned_usage(self):
        first = note(self.user, title='violet', pinned=True, use_count=7)
        second = note(self.user, title='violet', use_count=4)
        hidden = note(self.other, title='violet')
        disabled = note(self.user, title='violet', enabled=False)
        unrelated = note(self.user, title='plain', content='plain')
        before = {row.pk: self.snapshot(row) for row in (first, hidden, disabled, unrelated)}
        for expected in (5, 6):
            result = self.call('memory_search', {'query': 'violet', 'limit': 1})
            self.assert_success(result, second)
            text = json.dumps(result.content, ensure_ascii=False)
            for value in (second.title, second.content, second.scope, second.kind):
                self.assertIn(value, text)
            self.assertIn('pinned', text)
            self.assertIn(str(second.pk), text)
            second.refresh_from_db()
            self.assertEqual(second.use_count, expected)
            self.assertIsNotNone(second.last_used_at)
        for pk, state in before.items():
            self.assertEqual(MemoryItem.objects.values().get(pk=pk), state)

    @override_settings(AGENT={'MEMORY_STORE': 'agent.tests.test_memory_tools.SnapshotStore'})
    def test_search_increments_persisted_count_despite_stale_store_snapshot(self):
        row = note(self.user, use_count=7)
        SnapshotStore.rows = (row,)
        self.addCleanup(setattr, SnapshotStore, 'rows', ())
        for expected in (8, 9):
            # A fresh stale instance each time prevents accidental in-memory mutation
            # by the previous handler from making a lost update look correct.
            SnapshotStore.rows = (MemoryItem(pk=row.pk, owner=self.user, title=row.title,
                                           content=row.content, use_count=7),)
            result = self.call('memory_search', {'query': 'violet'})
            self.assertFalse(result.is_error, result.content)
            row.refresh_from_db()
            self.assertEqual(row.use_count, expected)
