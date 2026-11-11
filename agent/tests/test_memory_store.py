"""Keyword ranking and visibility. No requirement on repeated-word/punctuation handling.

Equal timestamps must be deterministic; the contract does not choose which ID wins.
"""
from datetime import timedelta
from django.test import override_settings
from django.utils import timezone
from agent.memory.selection import PromptMemory
from agent.memory.store import KeywordMemoryStore, MemoryStore, get_store, visible_items
from agent.models import MemoryItem
from agent.tests.memory_support import MemoryCase, note


class ReplacementStore:
    def search(self, user, query, limit=8):
        return []

    def for_prompt(self, user):
        return PromptMemory(index_titles=('Replacement fixture',))


class StoreTests(MemoryCase):
    def test_visible_enabled_own_and_workspace_even_for_staff(self):
        own = note(self.user)
        shared = note(None, scope='workspace')
        private = note(self.other)
        note(self.user, enabled=False)
        note(None, scope='workspace', enabled=False)
        self.assertEqual(set(visible_items(self.user)), {own, shared})
        staff_own = note(self.staff)
        self.assertEqual(set(visible_items(self.staff)), {staff_own, shared})
        self.assertNotIn(private, visible_items(self.staff))

    def test_weight_each_word_in_both_fields_and_case_insensitive_substrings(self):
        # Scores: 8, 6, 3, 2. Creation order opposes rank.
        both = note(self.user, title='VIOLET crate', content='violet CRATES')
        titles = note(self.user, title='violet crates', content='plain')
        title = note(self.user, title='violet', content='plain')
        contents = note(self.user, title='plain', content='violet crates')
        note(self.user, title='unrelated', content='plain')
        self.assertEqual(KeywordMemoryStore().search(self.user, 'ViOlEt CRATE'),
                         [both, titles, title, contents])

    def test_recency_breaks_score_ties_and_equal_dates_are_stable(self):
        old = note(self.user)
        new = note(self.user)
        MemoryItem.objects.filter(pk=old.pk).update(updated_at=timezone.now()-timedelta(days=1))
        store = KeywordMemoryStore()
        self.assertEqual(store.search(self.user, 'violet'), [new, old])
        MemoryItem.objects.filter(pk__in=[old.pk, new.pk]).update(updated_at=timezone.now())
        first = [row.pk for row in store.search(self.user, 'violet')]
        self.assertEqual(set(first), {old.pk, new.pk})
        self.assertEqual([row.pk for row in store.search(self.user, 'violet')], first)

    def test_limits_empty_no_match_and_unicode(self):
        store = KeywordMemoryStore()
        self.assertEqual(store.search(self.user, 'nothing'), [])
        rows = [note(self.user, title=f'عمّان {i}', content='صناديق بنفسجية') for i in range(10)]
        self.assertEqual(len(store.search(self.user, 'بنفسج')), 8)
        self.assertEqual(len(store.search(self.user, 'بنفسج', limit=2)), 2)
        self.assertEqual(store.search(self.user, '   '), [])
        self.assertEqual(store.search(self.user, 'missing'), [])
        self.assertEqual(set(store.search(self.user, 'عمّان', limit=20)), set(rows))

    def test_search_filters_private_and_disabled_and_prompt_uses_same_visibility(self):
        own = note(self.user, pinned=True)
        shared = note(None, scope='workspace', title='Shared fixture')
        note(self.other, title='Private fixture', pinned=True)
        note(self.user, title='Disabled fixture', pinned=True, enabled=False)
        note(None, scope='workspace', enabled=False)
        store = KeywordMemoryStore()
        self.assertEqual(set(store.search(self.user, 'fixture violet')), {own, shared})
        prompt = store.for_prompt(self.user)
        self.assertEqual(prompt.pinned, (own,))
        self.assertEqual(prompt.index_titles, (shared.title,))

    def test_default_and_configurable_store_implement_interface(self):
        self.assertIsInstance(get_store(), KeywordMemoryStore)
        self.assertIsInstance(get_store(), MemoryStore)
        with override_settings(AGENT={'MEMORY_STORE': 'agent.tests.test_memory_store.ReplacementStore'}):
            replacement = get_store()
            self.assertIsInstance(replacement, ReplacementStore)
            self.assertIsInstance(replacement, MemoryStore)
            self.assertEqual(replacement.for_prompt(self.user).index_titles, ('Replacement fixture',))
