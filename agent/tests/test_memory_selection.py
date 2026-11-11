"""Title+content budgets count characters, excluding rendered markup overhead.

Oversized pins are indexed; whether selection continues fitting smaller pins after
an overflow is unspecified, so these fixtures do not prescribe that choice.
"""
from datetime import timedelta
from django.test import override_settings
from django.utils import timezone
from agent.memory.selection import PromptMemory, select_for_prompt
from agent.models import MemoryItem
from agent.tests.memory_support import MemoryCase, note


class SelectionTests(MemoryCase):
    def test_exact_unicode_boundary_and_one_character_overflow(self):
        row = note(self.user, title='عمّان', content='🟣 crates', pinned=True)
        size = len(row.title) + len(row.content)
        result = select_for_prompt([row], pinned_chars=size, index_titles=1)
        self.assertEqual(result.pinned, (row,))
        self.assertEqual(result.index_titles, ())
        result = select_for_prompt([row], pinned_chars=size-1, index_titles=1)
        self.assertEqual(result.pinned, ())
        self.assertEqual(result.index_titles, (row.title,))

    def test_sorts_pins_and_other_titles_newest_first_and_excludes_disabled(self):
        old = note(self.user, title='old pin', pinned=True)
        MemoryItem.objects.filter(pk=old.pk).update(updated_at=timezone.now()-timedelta(days=1))
        old.refresh_from_db()
        new = note(self.user, title='new pin', pinned=True)
        index_old = note(self.user, title='old index')
        index_new = note(self.user, title='new index')
        disabled = note(self.user, enabled=False, pinned=True)
        result = select_for_prompt([old, index_old, disabled, index_new, new], index_titles=1)
        self.assertEqual(result.pinned, (new, old))
        self.assertEqual(result.index_titles, (index_new.title,))

    @override_settings(AGENT={'MEMORY': {'prompt_pinned_chars': 10, 'prompt_index_titles': 1}})
    def test_config_defaults_and_explicit_zero_overrides(self):
        row = note(self.user, title='ab', content='12345678', pinned=True)
        other = note(self.user, title='index')
        result = select_for_prompt([row, other])
        self.assertEqual(result.pinned, (row,))
        self.assertEqual(result.index_titles, (other.title,))
        result = select_for_prompt([row, other], pinned_chars=0, index_titles=0)
        self.assertEqual(result, PromptMemory())

    def test_default_4000_and_50_limits(self):
        pins = [note(self.user, title='p'*120, content='c'*1880, pinned=True) for _ in range(3)]
        others = [note(self.user, title=f'index {i}') for i in range(51)]
        result = select_for_prompt(pins + others)
        self.assertEqual(result.pinned, tuple(reversed(pins[1:])))
        self.assertEqual(len(result.index_titles), 50)
        self.assertEqual(result.index_titles, tuple(row.title for row in reversed(others[1:])))

    def test_overflow_pin_is_indexed_and_index_never_contains_full_content(self):
        row = note(self.user, pinned=True)
        result = select_for_prompt([row], pinned_chars=0)
        self.assertEqual(result.index_titles, (row.title,))
        self.assertIn('Other notes (use memory_search): '+row.title, result.render())
        self.assertNotIn(row.content, result.render())

    def test_empty_and_nonempty_render_structure_kind_labels(self):
        self.assertEqual(select_for_prompt([]), PromptMemory())
        self.assertEqual(PromptMemory().render(), '')
        pins = tuple(note(self.user, title=kind, content=f'{kind} full content', kind=kind)
                     for kind in ('fact', 'preference', 'instruction'))
        rendered = PromptMemory(pins, ('index title', 'second title')).render()
        self.assertTrue(rendered.splitlines()[0].strip())
        for row in pins:
            self.assertIn(f'- [{row.kind}] {row.title}: {row.content}', rendered)
        self.assertIn('Other notes (use memory_search): index title; second title', rendered)
