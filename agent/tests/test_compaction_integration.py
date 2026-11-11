"""Real loop/recovery with compaction enabled; no phase stand-ins."""
from django.test import override_settings

from agent.llm.types import ToolUseBlock, Usage
from agent.models import ToolCall
from agent.runtime import context, executor, loop, runs
from agent.tests.compaction_support import CompactionCase, request_text
from agent.tests.support import add_message


@override_settings(AGENT={'RUN_INLINE': True, 'RETRY_BACKOFF_S': (0, 0)})
class CompactionLoopTests(CompactionCase):
    def test_loop_compacts_then_answers_with_summary_and_untouched_tail(self):
        self.history()
        add_message(self.conversation, 'assistant', 'Prior usage', usage=Usage(25_000, 1))
        add_message(self.conversation, 'user', 'Continue the open invoice.')
        self.fake.reply('Invoice INV-917 is open.', usage=Usage(300, 20))
        self.fake.reply('INV-917 remains open.', usage=Usage(400, 10))
        self.assertEqual(loop.advance(self.run.pk), 'completed')
        self.run.refresh_from_db()
        self.conversation.refresh_from_db()
        self.assertEqual(self.run.steps, 1)
        self.assertEqual(self.run.usage, Usage(700, 30).to_json())
        self.assertEqual(self.conversation.summary_upto_seq, 6)
        self.assertEqual(self.conversation.messages.count(), 11)
        self.assertIn(context.SUMMARY_PREFIX + 'Invoice INV-917 is open.',
                      request_text(self.fake.requests[1]))
        self.assertNotIn('HISTORY-1-RECORD', request_text(self.fake.requests[1]))
        self.assertIn('HISTORY-7-RECORD', request_text(self.fake.requests[1]))
        self.assertEqual(list(self.run.events.filter(type='context.compacted').values_list(
            'payload__upto_seq', flat=True)), [6])
        self.assertEqual(self.run.events.filter(type='message.end').count(), 1)
        self.fake.assert_exhausted()

    def test_context_too_long_forces_real_compaction_and_rebuilds_retry_request(self):
        self.history()
        self.fake.fail('context_too_long', 'Window exceeded')
        self.fake.reply('Unique fact: invoice INV-917.')
        self.fake.reply('INV-917')
        self.assertEqual(loop.advance(self.run.pk), 'completed')
        self.run.refresh_from_db()
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.summary_upto_seq, 4)
        self.assertEqual(self.run.steps, 2)  # failed normal call + retry; summary is not a step
        self.assertEqual(self.conversation.messages.count(), 9)
        self.assertEqual(len(self.fake.requests), 3)
        self.assertEqual(self.fake.requests[1].tools, ())
        self.assertIn(context.SUMMARY_PREFIX + 'Unique fact: invoice INV-917.',
                      request_text(self.fake.requests[2]))
        self.assertNotIn('HISTORY-1-RECORD', request_text(self.fake.requests[2]))
        self.fake.assert_exhausted()

    def test_summary_failure_finishes_failed_without_normal_answer_or_history_loss(self):
        self.history()
        add_message(self.conversation, 'assistant', 'Usage', usage=Usage(25_000, 1))
        rows = self.snapshot()
        self.fake.reply_then_fail(['partial'], 'bad_request', 'Summary failed')
        self.assertEqual(loop.advance(self.run.pk), 'failed')
        self.run.refresh_from_db()
        self.assertEqual(self.run.error, 'Summary failed')
        self.assertEqual(self.run.steps, 0)
        self.assert_unchanged(rows)
        self.assertEqual(len(self.fake.requests), 1)
        self.fake.assert_exhausted()

    def test_cancel_during_summary_finishes_cancelled_with_no_chat_partial(self):
        self.history()
        add_message(self.conversation, 'assistant', 'Usage', usage=Usage(25_000, 1))
        rows = self.snapshot()
        def cancel(index, event):
            if index == 1:
                runs.cancel(self.run)
        self.fake.reply(['partial ', 'summary'], before_event=cancel)
        self.assertEqual(loop.advance(self.run.pk), 'cancelled')
        self.assert_unchanged(rows)
        self.assertEqual(self.fake.closed, 1)
        self.assertFalse(self.run.events.filter(type__in=['message.start', 'message.end',
                                                         'text.delta']).exists())

    def test_recovery_resume_preserves_summary_repairs_unknown_write_without_replay(self):
        self.history()
        self.fake.reply('Persisted invoice fact INV-917.')
        self.compact()
        use_row = add_message(self.conversation, 'assistant', [
            ToolUseBlock('write-before-crash', 'tax_create', {'name': 'Crash tax', 'rate': '.15'})])
        audit = ToolCall.objects.create(run=self.run, message_seq=use_row.seq,
            tool_use_id='write-before-crash', name='tax_create', source='erp', risk='write',
            status='running', arguments={'name': 'Crash tax', 'rate': '.15'})
        self.run.status = 'running'
        self.run.save(update_fields=['status'])
        self.assertEqual(executor.recover_interrupted_runs(), 1)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'interrupted')
        self.fake.reply('Verify the earlier write before repeating; INV-917 remains open.')
        with self.captureOnCommitCallbacks(execute=True):
            runs.resume(self.run)
        self.run.refresh_from_db()
        self.conversation.refresh_from_db()
        audit.refresh_from_db()
        self.assertEqual(self.run.status, 'completed')
        self.assertEqual((self.conversation.summary, self.conversation.summary_upto_seq),
                         ('Persisted invoice fact INV-917.', 4))
        self.assertEqual(audit.status, 'failed')
        self.assertIn('outcome unknown', audit.error)
        self.assertEqual(self.run.tool_calls.count(), 1)
        final_request = self.fake.last_request
        self.assertIn(context.SUMMARY_PREFIX + 'Persisted invoice fact INV-917.',
                      request_text(final_request))
        results = [block for message in final_request.messages for block in message.content
                   if getattr(block, 'tool_use_id', None) == 'write-before-crash']
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].is_error)
        self.assertIn('outcome unknown', results[0].content)
        # No new tool.start means the stopped write was repaired, never dispatched again.
        self.assertFalse(self.run.events.filter(type='tool.start').exists())
        self.fake.assert_exhausted()
