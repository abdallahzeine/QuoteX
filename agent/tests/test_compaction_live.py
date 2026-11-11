"""Opt-in compaction acceptance. No automatic retries; never run in deterministic work.

Named test_compaction_* for phase ownership; gated by the standard three live variables.
It uses real compaction and a real final model call, without ERP/web tools.
"""
from django.test import TestCase, override_settings

from agent.llm.types import Completed, StopReason, text_of
from agent.runtime import compaction, context
from agent.runtime.events import EventWriter
from agent.tests.live import live_connection, live_provider, live_test
from agent.tests.support import add_message, make_conversation, make_run
from agent.tools.registry import Catalogue


@live_test
@override_settings(AGENT={'RETRY_BACKOFF_S': (0, 0)})
class LiveCompactionAcceptanceTests(TestCase):
    def test_unique_record_id_survives_summary_into_final_answer(self):
        conversation = make_conversation(connection=live_connection(), model='', use_memory=False)
        add_message(conversation, 'user', 'Remember: the dispatch record id is QX-731917-ORCHID.')
        add_message(conversation, 'assistant', 'I will retain the dispatch record id.')
        for role, text in [('user', 'We will ask about it later.'), ('assistant', 'Understood.'),
                           ('user', 'No changes are needed.'), ('assistant', 'Understood.'),
                           ('user', 'Keep the task open.'), ('assistant', 'The task is open.')]:
            add_message(conversation, role, text)
        run = make_run(conversation)
        provider = live_provider()
        events = EventWriter(run.pk)
        self.assertEqual(compaction.compact(run, provider, context_window=32_000,
                                            events=events, force=True), 4)
        conversation.refresh_from_db()
        self.assertIn('QX-731917-ORCHID', conversation.summary)
        add_message(conversation, 'user', 'What is the dispatch record id? Give the exact id.')
        request = context.build(run, catalogue=Catalogue(tools=()))
        self.assertTrue(text_of(request.messages[0]).startswith(context.SUMMARY_PREFIX))
        stream = provider.stream(request)
        try:
            completed = [event for event in stream if isinstance(event, Completed)]
        finally:
            stream.close()
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0].stop_reason, StopReason.END)
        self.assertIn('QX-731917-ORCHID', text_of(completed[0].message))
