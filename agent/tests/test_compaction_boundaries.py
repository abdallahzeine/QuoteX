"""Public compaction decisions: strict threshold and intact canonical tool exchanges."""
from django.test import SimpleTestCase, TestCase, override_settings

from agent.llm.types import ToolResultBlock, ToolUseBlock, content_to_json, Usage
from agent.models import Message
from agent.runtime import compaction
from agent.tests.support import add_message, make_conversation


def row(seq, role='user', blocks=None):
    return Message(seq=seq, role=role, content=content_to_json(blocks or []))


def use(id):
    return ToolUseBlock(id, 'tax_list', {})


def result(id):
    return ToolResultBlock(id, 'record data')


class ThresholdTests(TestCase):
    def setUp(self):
        self.conversation = make_conversation(use_memory=False)

    @override_settings(AGENT={})
    def test_default_threshold_is_strictly_exceeded(self):
        for tokens, expected in ((749, False), (750, False), (751, True)):
            with self.subTest(tokens=tokens):
                self.conversation.messages.all().delete()
                add_message(self.conversation, 'assistant', 'Known usage', usage=Usage(tokens, 1))
                self.assertIs(compaction.needs_compaction(self.conversation,
                                                         context_window=1000), expected)

    @override_settings(AGENT={'COMPACTION_THRESHOLD': .5})
    def test_configuration_and_explicit_threshold_override(self):
        add_message(self.conversation, 'assistant', 'Usage', usage=Usage(600, 1))
        self.assertTrue(compaction.needs_compaction(self.conversation, context_window=1000))
        self.assertFalse(compaction.needs_compaction(self.conversation, context_window=1000,
                                                    threshold=.6))
        self.assertTrue(compaction.needs_compaction(self.conversation, context_window=1000,
                                                   threshold=0))

    def test_estimate_includes_content_added_since_reported_usage(self):
        add_message(self.conversation, 'assistant', 'Usage', usage=Usage(750, 1))
        add_message(self.conversation, 'user', 'abcd')
        self.assertTrue(compaction.needs_compaction(self.conversation, context_window=1000))

    def test_empty_conversation_needs_no_compaction(self):
        self.assertFalse(compaction.needs_compaction(self.conversation, context_window=1000))


class SafeBoundaryTests(SimpleTestCase):
    def test_last_four_messages_are_retained(self):
        self.assertEqual(compaction.safe_boundary([row(i) for i in range(1, 9)]), 4)

    def test_short_or_empty_history_has_no_boundary(self):
        for count in range(5):
            with self.subTest(count=count):
                self.assertIsNone(compaction.safe_boundary([row(i) for i in range(1, count + 1)]))

    def test_uses_actual_seq_and_custom_retention(self):
        self.assertEqual(compaction.safe_boundary([row(i) for i in (11, 14, 18, 22, 29)],
                                                  keep_last=2), 18)

    def test_cutoff_inside_pair_rolls_back_before_tool_use(self):
        rows = [row(1), row(2, 'assistant', [use('a')]), row(3, blocks=[result('a')]),
                *[row(i) for i in range(4, 7)]]
        self.assertEqual(compaction.safe_boundary(rows), 1)

    def test_completed_parallel_batch_can_be_summarised_together(self):
        rows = [row(1, 'assistant', [use('a'), use('b')]),
                row(2, blocks=[result('b'), result('a')]), *[row(i) for i in range(3, 7)]]
        self.assertEqual(compaction.safe_boundary(rows), 2)

    def test_pair_at_start_crossing_cutoff_leaves_no_prefix(self):
        rows = [row(1, 'assistant', [use('a')]), row(2, blocks=[result('a')]),
                *[row(i) for i in range(3, 6)]]
        self.assertIsNone(compaction.safe_boundary(rows))

    def test_split_result_batches_roll_back_over_all_parallel_calls(self):
        rows = [row(1), row(2, 'assistant', [use('a'), use('b')]),
                row(3, blocks=[result('a')]), row(4, blocks=[result('b')]),
                *[row(i) for i in range(5, 8)]]
        self.assertEqual(compaction.safe_boundary(rows), 1)

    def test_open_or_malformed_exchanges_have_no_safe_prefix(self):
        cases = {
            'open': [row(1, 'assistant', [use('a')])],
            'missing_parallel_result': [row(1, 'assistant', [use('a'), use('b')]),
                                        row(2, blocks=[result('a')])],
            'orphan_result': [row(1, blocks=[result('unknown')])],
            'mismatched_result': [row(1, 'assistant', [use('a')]),
                                  row(2, blocks=[result('b')])],
            'duplicate_use_id': [row(1, 'assistant', [use('a'), use('a')]),
                                 row(2, blocks=[result('a')])],
            'duplicate_result': [row(1, 'assistant', [use('a')]),
                                 row(2, blocks=[result('a'), result('a')])],
        }
        for name, prefix in cases.items():
            with self.subTest(case=name):
                rows = prefix + [row(i) for i in range(len(prefix) + 1, len(prefix) + 6)]
                self.assertIsNone(compaction.safe_boundary(rows))

    def test_reused_provider_id_in_separate_completed_exchanges_is_valid(self):
        rows = [row(1, 'assistant', [use('a')]), row(2, blocks=[result('a')]),
                row(3, 'assistant', [use('a')]), row(4, blocks=[result('a')]),
                *[row(i) for i in range(5, 9)]]
        self.assertEqual(compaction.safe_boundary(rows), 4)
