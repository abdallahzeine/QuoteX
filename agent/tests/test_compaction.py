"""SPEC 7.4: summary is an atomic context replacement, never a chat/model step."""
from django.test import override_settings

from agent.llm.base import ProviderError
from agent.llm.types import (Completed, Message, StopReason, TextBlock, TextDelta,
                             ToolResultBlock, ToolUseBlock, Usage)
from agent.models import Run, ToolCall
from agent.runtime import compaction, context
from agent.runtime.model_step import RunCancelled
from agent.tests.compaction_support import CompactionCase, canonical, request_text
from agent.tests.support import add_message


class CompactionTests(CompactionCase):
    def test_below_threshold_has_no_provider_call_or_effects(self):
        self.history()
        rows = self.snapshot()
        self.assertIsNone(self.compact(force=False))
        self.assertEqual(self.fake.requests, [])
        self.assert_unchanged(rows)
        self.run.refresh_from_db()
        self.assertEqual((self.run.steps, self.run.usage), (0, {}))
        self.assertFalse(self.run.events.exists())

    def test_no_old_history_is_noop_even_when_forced(self):
        self.history(4)
        rows = self.snapshot()
        self.assertIsNone(self.compact())
        self.assertEqual(self.fake.requests, [])
        self.assert_unchanged(rows)

    def test_open_pair_cannot_be_forced_into_a_summary(self):
        add_message(self.conversation, 'assistant', [ToolUseBlock('open', 'tax_list', {})])
        self.history(6)
        rows = self.snapshot()
        self.assertIsNone(self.compact())
        self.assertEqual(self.fake.requests, [])
        self.assert_unchanged(rows)

    def test_force_bypasses_threshold_persists_summary_usage_and_event_only(self):
        history = self.history()
        rows = self.snapshot()
        self.run.steps = 3
        self.run.usage = Usage(50, 10).to_json()
        self.run.save()
        self.fake.reply(['Record ', 'INV-917 remains open.'], usage=Usage(200, 30))
        self.assertEqual(self.compact(), 4)
        self.conversation.refresh_from_db()
        self.run.refresh_from_db()
        self.assertEqual((self.conversation.summary, self.conversation.summary_upto_seq),
                         ('Record INV-917 remains open.', 4))
        self.assertEqual(self.snapshot(), rows)
        self.assertEqual(self.run.steps, 3)
        self.assertEqual(self.run.usage, Usage(250, 40).to_json())
        self.assertFalse(ToolCall.objects.filter(run=self.run).exists())
        self.assertEqual(list(self.run.events.values_list('type', 'payload')),
                         [('context.compacted', {'v': 1, 'upto_seq': 4})])
        self.assertEqual(context.message_window(self.conversation),
                         [Message('user', [TextBlock(context.SUMMARY_PREFIX +
                             'Record INV-917 remains open.'), *canonical(history[4:])[0].content]),
                          *canonical(history[5:])])
        self.fake.assert_exhausted()
        self.assertEqual(len(self.fake.requests), 1)
        self.assertEqual(self.fake.closed, 1)

    @override_settings(AGENT={'COMPACTION_THRESHOLD': .01})
    def test_context_window_argument_controls_automatic_compaction(self):
        self.history()
        self.fake.reply('Old history.')
        self.assertEqual(self.compact(force=False, context_window=100), 4)
        self.fake.assert_exhausted()

    def test_summary_request_uses_selected_model_only_covered_messages_and_prior_summary(self):
        history = self.history(10)
        self.conversation.summary = 'PRIOR-FACT-271'
        self.conversation.summary_upto_seq = 2
        self.conversation.model = 'chosen-model'
        self.conversation.save()
        self.fake.reply('Combined summary')
        self.assertEqual(self.compact(), 6)
        [request] = self.fake.requests
        self.assertEqual(request.model, 'chosen-model')
        self.assertEqual(request.tools, ())
        text = request_text(request)
        self.assertIn(compaction.SUMMARY_INSTRUCTIONS, text)
        self.assertEqual(text.count('PRIOR-FACT-271'), 1)
        for index, message in enumerate(history):
            token = message.content[0]['text']
            self.assertEqual(text.count(token), 1 if 2 <= index < 6 else 0)

    def test_empty_model_uses_connection_default(self):
        self.history()
        self.conversation.model = ''
        self.conversation.save()
        self.fake.reply('Summary')
        self.compact()
        self.assertEqual(self.fake.last_request.model, self.conversation.connection.default_model)

    def test_summary_request_preserves_canonical_parallel_tool_exchange(self):
        add_message(self.conversation, 'user', 'Look up the records.')
        add_message(self.conversation, 'assistant', [ToolUseBlock('a', 'tax_list', {}),
                                                   ToolUseBlock('b', 'tax_list', {})])
        add_message(self.conversation, 'user', [ToolResultBlock('a', 'RECORD-917'),
                                              ToolResultBlock('b', 'RECORD-918', True)])
        add_message(self.conversation, 'assistant', 'One lookup failed.')
        self.history(4)
        self.fake.reply('Record 917 exists; record 918 lookup failed.')
        self.assertEqual(self.compact(), 4)
        blocks = [block for message in self.fake.last_request.messages for block in message.content]
        self.assertEqual([block for block in blocks if isinstance(block, ToolUseBlock)],
                         [ToolUseBlock('a', 'tax_list', {}), ToolUseBlock('b', 'tax_list', {})])
        self.assertEqual([block for block in blocks if isinstance(block, ToolResultBlock)],
                         [ToolResultBlock('a', 'RECORD-917'), ToolResultBlock('b', 'RECORD-918', True)])
        self.assertEqual(self.fake.last_request.tools, ())
        self.assertFalse(self.run.tool_calls.exists())

    def test_successive_compactions_only_summarise_new_prefix_and_advance(self):
        self.history()
        self.fake.reply('FIRST-SUMMARY').reply('SECOND-SUMMARY')
        self.assertEqual(self.compact(), 4)
        self.assertIsNone(self.compact())  # four retained rows cannot advance
        self.history(4)
        self.assertEqual(self.compact(), 8)
        self.conversation.refresh_from_db()
        self.assertEqual((self.conversation.summary, self.conversation.summary_upto_seq),
                         ('SECOND-SUMMARY', 8))
        text = request_text(self.fake.last_request)
        self.assertEqual(text.count('FIRST-SUMMARY'), 1)
        # Original rows 1-4 are already represented by FIRST-SUMMARY.
        for index in range(1, 5):
            # Appended fixture rows reuse these tokens: they must not be in the prefix either.
            self.assertNotIn(f'HISTORY-{index}-RECORD', text)
        for index in range(5, 9):
            self.assertIn(f'HISTORY-{index}-RECORD', text)
        self.assertEqual(list(self.run.events.values_list('payload__upto_seq', flat=True)), [4, 8])
        self.assertEqual(self.conversation.messages.count(), 12)
        self.fake.assert_exhausted()


class SummaryFailureTests(CompactionCase):
    def setUp(self):
        super().setUp()
        self.history(10)
        self.conversation.summary = 'LAST-GOOD-SUMMARY'
        self.conversation.summary_upto_seq = 2
        self.conversation.save()
        self.run.usage = Usage(50, 10).to_json()
        self.run.save()
        self.rows = self.snapshot()

    def assert_preserved(self):
        self.assert_unchanged(self.rows, summary='LAST-GOOD-SUMMARY', upto=2)
        self.run.refresh_from_db()
        self.assertEqual((self.run.steps, self.run.usage), (0, Usage(50, 10).to_json()))
        self.assertFalse(self.run.events.exists())
        self.assertFalse(self.run.tool_calls.exists())

    def test_provider_error_propagates_without_retry_or_partial_summary(self):
        self.fake.reply_then_fail(['partial summary'], 'unavailable')
        with self.assertRaises(ProviderError) as caught:
            self.compact()
        self.assertEqual(caught.exception.kind.value, 'unavailable')
        self.assert_preserved()
        self.fake.assert_exhausted()
        self.assertEqual(self.fake.closed, 1)

    def test_error_before_first_chunk_propagates_original_provider_error(self):
        error = ProviderError('auth', 'Summary credentials rejected')
        self.fake.script([error])
        with self.assertRaises(ProviderError) as caught:
            self.compact()
        self.assertIs(caught.exception, error)
        self.assert_preserved()
        self.fake.assert_exhausted()
        self.assertEqual(self.fake.closed, 1)

    def test_unusable_summary_is_rejected_without_losing_history(self):
        cases = [([], StopReason.END), ([TextBlock('  \n')], StopReason.END),
                 ([TextBlock('refusal')], StopReason.REFUSED),
                 ([TextBlock('cut off')], StopReason.MAX_TOKENS),
                 ([ToolUseBlock('x', 'tax_create', {})], StopReason.TOOL_USE),
                 ([TextBlock('text and tool'), ToolUseBlock('x', 'tax_create', {})],
                  StopReason.TOOL_USE)]
        for blocks, stop in cases:
            with self.subTest(stop=stop, blocks=blocks):
                self.fake.script([Completed(Message('assistant', blocks), stop, Usage(10, 1))])
                # Conservative failure contract: tell the caller it failed, keep last good context.
                with self.assertRaises(ProviderError):
                    self.compact()
                self.assert_preserved()
                self.fake.assert_exhausted()

    def test_stream_ending_without_completed_does_not_commit_deltas(self):
        self.fake.script([TextDelta('unfinished')])
        with self.assertRaises(ProviderError):
            self.compact()
        self.assert_preserved()
        self.assertEqual(self.fake.closed, 1)

    def test_cancel_before_call_reads_persisted_flag(self):
        Run.objects.filter(pk=self.run.pk).update(cancel_requested=True)
        with self.assertRaises(RunCancelled):
            self.compact()
        self.assertEqual(self.fake.requests, [])
        self.assert_preserved()

    def test_cancel_during_stream_or_at_completion_closes_without_commit(self):
        for at in (0, 1, 2):
            with self.subTest(event_index=at):
                Run.objects.filter(pk=self.run.pk).update(cancel_requested=False)
                def cancel(index, event):
                    if index == at:
                        Run.objects.filter(pk=self.run.pk).update(cancel_requested=True)
                self.fake.reply(['partial ', 'summary'], before_event=cancel)
                with self.assertRaises(RunCancelled):
                    self.compact()
                self.assert_preserved()
                self.fake.assert_exhausted()
        self.assertEqual(self.fake.closed, 3)
