"""Opt-in durable recall acceptance. Never run by the phase-5 test author."""
from django.test import TestCase, override_settings
from agent.models import Conversation, MemoryItem, Run, ToolCall, ToolPolicy
from agent.runtime import runs
from agent.tests.live import live_connection, live_test, live_values
from agent.tests.memory_support import isolate_unrelated
from agent.tests.support import make_user
from agent.tools.registry import static_tools


@live_test
@override_settings(AGENT={'RUN_INLINE': True, 'MEMORY_WRITE_MODE': 'auto',
                         'ENCRYPTION_KEY': 'YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE='})
class LiveMemoryTests(TestCase):
    def test_durable_preference_recalled_in_new_conversation(self):
        isolate_unrelated(self)
        for tool in static_tools():
            if tool.name not in ('memory_save', 'memory_search'):
                ToolPolicy.objects.create(tool_name=tool.name, rule='deny')
        owner = make_user()
        connection = live_connection()
        first = Conversation.objects.create(owner=owner, connection=connection,
                    model=live_values()['MODEL_ID'], use_memory=True)
        with self.captureOnCommitCallbacks(execute=True):
            saved = runs.send_message(first, 'Remember this durable delivery preference using memory_save: '
                'I always want violet crates marked ORCHID-731. Use title Delivery preference and kind preference.')
        saved.refresh_from_db()
        self.assertEqual((saved.status, saved.error), ('completed', ''))
        self.assertTrue(ToolCall.objects.filter(run=saved, name='memory_save', status='succeeded').exists())
        self.assertTrue(MemoryItem.objects.filter(owner=owner, content__icontains='ORCHID-731',
                        source='agent', source_conversation=first).exists())
        later = Conversation.objects.create(owner=owner, connection=connection,
                    model=live_values()['MODEL_ID'], use_memory=True)
        with self.captureOnCommitCallbacks(execute=True):
            recalled = runs.send_message(later, 'What delivery packaging and marking do I prefer? '
                'Use memory_search if needed. Answer from saved memory.')
        recalled = Run.objects.get(pk=recalled.pk)
        self.assertEqual((recalled.status, recalled.error), ('completed', ''))
        final = later.messages.filter(role='assistant').order_by('-seq').first()
        answer = ' '.join(b.get('text', '') for b in final.content).lower()
        self.assertIn('violet', answer)
        self.assertIn('orchid-731', answer)
