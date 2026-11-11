"""Owner-resolved ranking/overflow decisions and store-boundary safety checks."""
import json

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from agent.memory.selection import select_for_prompt
from agent.memory.store import KeywordMemoryStore
from agent.models import MemoryItem
from agent.tests.memory_support import MemoryCase, note
from agent.tests.test_memory_tools import SnapshotStore


class MemoryRegressionTests(MemoryCase):
    def test_repeated_lowercase_words_do_not_reweight_search(self):
        first = note(self.user, title='violet', content='plain')
        second = note(self.user, title='crate', content='plain')
        store = KeywordMemoryStore()
        self.assertEqual(store.search(self.user, 'violet crate'), [second, first])
        self.assertEqual(store.search(self.user, 'VIOLET violet crate'), [second, first])

    def test_equal_timestamp_uses_descending_primary_key_everywhere(self):
        first = note(self.user, title='violet first', pinned=True)
        second = note(self.user, title='violet second', pinned=True)
        MemoryItem.objects.update(updated_at=timezone.now())
        store = KeywordMemoryStore()
        self.assertEqual(store.search(self.user, 'violet'), [second, first])
        self.assertEqual(store.for_prompt(self.user).pinned, (second, first))
        self.assertEqual(select_for_prompt(MemoryItem.objects.all(), pinned_chars=0).index_titles,
                         (second.title, first.title))

    def test_oversized_newer_pin_does_not_block_smaller_older_pin(self):
        small = note(self.user, title='a', content='b', pinned=True)
        large = note(self.user, title='large', content='oversized', pinned=True)
        other = note(self.user, title='newest index')
        for items in ([small, other, large], MemoryItem.objects.all()):
            selected = select_for_prompt(items, pinned_chars=2, index_titles=2)
            self.assertEqual(selected.pinned, (small,))
            self.assertEqual(selected.index_titles, (other.title, large.title))

    def test_prompt_index_is_bounded_and_does_not_fetch_bodies(self):
        for i in range(3):
            note(self.user, title=f'index {i}', content='body must not be loaded')
        with CaptureQueriesContext(connection) as queries:
            selected = KeywordMemoryStore().for_prompt(self.user)
        self.assertEqual(len(selected.index_titles), 3)
        title_query = queries[-1]['sql']
        self.assertIn('LIMIT 50', title_query)
        self.assertNotIn('"content"', title_query)

    @override_settings(AGENT={'MEMORY_STORE': 'agent.tests.test_memory_tools.SnapshotStore'})
    def test_stale_store_cannot_emit_private_disabled_or_outdated_content(self):
        own = note(self.user)
        private = note(self.other, title='private title', content='private body')
        disabled = note(self.user, enabled=False, title='disabled title')
        SnapshotStore.rows = (private, disabled, own, own)
        self.addCleanup(setattr, SnapshotStore, 'rows', ())
        MemoryItem.objects.filter(pk=own.pk).update(content='fresh gold crates')
        result = self.call('memory_search', {'query': 'crate'})
        self.assertFalse(result.is_error)
        rendered = json.dumps(result.content)
        self.assertIn('fresh gold crates', rendered)
        for hidden in (private.title, private.content, disabled.title, own.content):
            self.assertNotIn(hidden, rendered)
        self.assertEqual([ref.id for ref in result.refs], [own.pk])
        for row, expected in ((own, 1), (private, 0), (disabled, 0)):
            row.refresh_from_db()
            self.assertEqual(row.use_count, expected)
